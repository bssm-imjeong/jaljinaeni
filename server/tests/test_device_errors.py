from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from app.admin.model import DeviceError
from app.core.config import settings
from app.letters.model import Letter

TOKEN = {"X-Admin-Token": "test-admin-token"}


def _send_error(client, data, device_id="mailbox-a"):
    with client.websocket_connect(f"/ws/device/{device_id}") as websocket:
        websocket.send_json({"event": "error", "data": data})
        # 앞 이벤트 처리가 끝난 뒤 연결을 닫도록 하나 더 보낸다.
        websocket.send_json({"event": "heartbeat", "data": {}})


def _errors(db):
    db.expire_all()
    return list(db.scalars(select(DeviceError).order_by(DeviceError.id)))


def _add_letter(db, to_device="mailbox-a"):
    letter = Letter(
        from_device="mailbox-b" if to_device == "mailbox-a" else "mailbox-a",
        to_device=to_device,
        type="text",
        sender_name="도윤",
        content="안녕",
        created_at=datetime.now(timezone.utc),
    )
    db.add(letter)
    db.commit()
    return letter


def test_gave_up_error_is_saved(client, db):
    letter = _add_letter(db)

    _send_error(
        client,
        {"code": "render_failed", "letter_id": letter.id, "attempts": 3, "gave_up": True, "detail": "FontNotFoundError: x"},
    )

    [saved] = _errors(db)
    assert saved.device_id == "mailbox-a"
    assert saved.letter_id == letter.id
    assert saved.code == "render_failed"
    assert saved.attempts == 3
    assert saved.detail == "FontNotFoundError: x"


def test_error_before_giving_up_is_only_logged(client, db):
    _send_error(client, {"code": "paper_out", "letter_id": 1, "attempts": 1})

    assert _errors(db) == []


def test_unknown_or_other_device_letter_is_not_linked(client, db):
    other = _add_letter(db, to_device="mailbox-b")

    _send_error(client, {"code": "print_failed", "letter_id": other.id, "gave_up": True})
    _send_error(client, {"code": "print_failed", "letter_id": 9999, "gave_up": True})
    _send_error(client, {"gave_up": True, "detail": "x" * 5000})

    errors = _errors(db)
    assert [error.letter_id for error in errors] == [None, None, None]
    assert errors[2].code == "unknown"
    assert len(errors[2].detail) == 1000


def test_admin_list_requires_token(client):
    assert client.get("/api/admin/device-errors").status_code == 401
    assert client.get("/api/admin/device-errors", headers={"X-Admin-Token": "wrong"}).status_code == 401


def test_admin_list_is_blocked_without_configured_token(client, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_TOKEN", "")

    # 토큰을 보냈는데 서버에 토큰이 없으면 503, 아무것도 안 보내면 401
    assert client.get("/api/admin/device-errors", headers={"X-Admin-Token": "anything"}).status_code == 503
    assert client.get("/api/admin/device-errors").status_code == 401


def test_admin_list_returns_newest_first(client):
    _send_error(client, {"code": "paper_out", "gave_up": True})
    _send_error(client, {"code": "render_failed", "gave_up": True, "attempts": 3})

    response = client.get("/api/admin/device-errors", headers=TOKEN)

    assert response.status_code == 200
    errors = response.json()["errors"]
    assert [error["code"] for error in errors] == ["render_failed", "paper_out"]
    assert errors[0]["device_id"] == "mailbox-a"
    assert errors[0]["created_at"].endswith("Z")


@pytest.mark.parametrize("limit", [0, 201])
def test_admin_list_limit_range(client, limit):
    assert client.get(f"/api/admin/device-errors?limit={limit}", headers=TOKEN).status_code == 422
