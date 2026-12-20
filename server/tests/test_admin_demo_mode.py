"""관리자 화면에서 시연 모드 켜고 끄기"""

import os
from pathlib import Path

import pytest

from app.core.config import settings
from app.devices import demo_mode

ADMIN = {"X-Admin-Token": "test-admin-token"}
URL = "/api/admin/demo-mode"


def _destination(client):
    return client.get("/api/devices/mailbox-a").json()["letter_destination"]["id"]


def test_switch_changes_where_letters_go_without_restart(client, login):
    login()
    assert client.get(URL, headers=ADMIN).json() == {"enabled": False}
    assert _destination(client) == "mailbox-b"

    assert client.put(URL, json={"enabled": True}, headers=ADMIN).json() == {"enabled": True}
    assert client.get(URL, headers=ADMIN).json() == {"enabled": True}
    assert _destination(client) == "mailbox-a"
    sent = client.post("/api/devices/mailbox-a/letters", json={"content": "안녕하세요"})
    assert sent.json()["to_device"] == "mailbox-a"

    client.put(URL, json={"enabled": False}, headers=ADMIN)
    assert _destination(client) == "mailbox-b"


def test_switch_overrides_env(client, monkeypatch):
    monkeypatch.setattr(settings, "PRINT_AT_SCANNED_MAILBOX", True)
    assert client.get(URL, headers=ADMIN).json() == {"enabled": True}

    client.put(URL, json={"enabled": False}, headers=ADMIN)

    assert demo_mode.is_enabled() is False


def test_only_admin_can_switch(client, login):
    login()

    assert client.get(URL).status_code == 401
    assert client.put(URL, json={"enabled": True}).status_code == 401
    assert demo_mode.is_enabled() is False


@pytest.mark.parametrize("content", ["{broken", "[]", '{"enabled": "yes"}'])
def test_broken_file_falls_back_to_env(content):
    Path(os.environ["DEMO_MODE_FILE"]).write_text(content, encoding="utf-8")

    assert demo_mode.is_enabled() is False
