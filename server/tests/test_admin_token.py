import json
import os
from pathlib import Path

from app.core.config import settings

OLD = {"X-Admin-Token": "test-admin-token"}
NEW_TOKEN = "new-admin-token-0123456789"


def change(client, headers, new_token):
    return client.put("/api/admin/token", headers=headers, json={"new_token": new_token})


def test_change_token_then_old_token_stops_working(client):
    assert change(client, OLD, NEW_TOKEN).status_code == 204

    assert client.get("/api/admin/device-errors", headers=OLD).status_code == 401
    assert client.get("/api/admin/device-errors", headers={"X-Admin-Token": NEW_TOKEN}).status_code == 200


def test_file_stores_only_hash(client):
    assert change(client, OLD, NEW_TOKEN).status_code == 204

    stored = Path(os.environ["ADMIN_TOKEN_FILE"]).read_text(encoding="utf-8")
    assert NEW_TOKEN not in stored
    assert len(json.loads(stored)["sha256"]) == 64


def test_change_needs_current_token(client):
    assert change(client, {"X-Admin-Token": "wrong"}, NEW_TOKEN).status_code == 401
    assert change(client, {}, NEW_TOKEN).status_code == 401
    assert not Path(os.environ["ADMIN_TOKEN_FILE"]).exists()


def test_change_rejects_short_or_padded_token(client):
    assert change(client, OLD, "short").status_code == 422
    assert change(client, OLD, " " + NEW_TOKEN).status_code == 422
    assert change(client, OLD, NEW_TOKEN + " ").status_code == 422
    assert client.get("/api/admin/device-errors", headers=OLD).status_code == 200


def test_changed_token_works_even_if_env_token_empty(client, monkeypatch):
    assert change(client, OLD, NEW_TOKEN).status_code == 204
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "")

    assert client.get("/api/admin/device-errors", headers={"X-Admin-Token": NEW_TOKEN}).status_code == 200


def test_broken_token_file_blocks_admin(client):
    Path(os.environ["ADMIN_TOKEN_FILE"]).write_text("{broken", encoding="utf-8")

    assert client.get("/api/admin/device-errors", headers=OLD).status_code == 503
