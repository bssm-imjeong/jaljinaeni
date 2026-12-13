"""맥이 자기 주소를 알리면 옛 주소를 쓰는 우체통에 printer_command를 보낸다"""

import pytest

from app.devices.connection_manager import printer_status
from app.print_host import service

MAC = {"Authorization": "Bearer test-print-host-token"}
ADMIN = {"X-Admin-Token": "test-admin-token"}
BODY = {"host": "10.150.0.181", "queue": "YXQ_HM_24_28_2"}


@pytest.fixture(autouse=True)
def clear_state():
    service.clear()
    printer_status.clear()
    yield
    service.clear()
    printer_status.clear()


def test_requires_token(client):
    assert client.put("/api/print-host", json=BODY).status_code == 401
    assert client.put("/api/print-host", json=BODY, headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_disabled_without_token_hash(client, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "PRINT_HOST_TOKEN_HASH", "")
    assert client.put("/api/print-host", json=BODY, headers=MAC).status_code == 503


@pytest.mark.parametrize("body", [{**BODY, "host": "a;rm -rf /"}, {**BODY, "queue": "q --evil"}, {"host": "10.0.0.1"}])
def test_bad_host_is_rejected(client, body):
    assert client.put("/api/print-host", json=body, headers=MAC).status_code == 422


def test_connected_device_with_old_host_gets_printer_command(client):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        printer_status["mailbox-a"] = {"mode": "cups", "host": "192.168.123.105", "queue": "YXQ_HM_24_28_2", "ok": True}
        response = client.put("/api/print-host", json=BODY, headers=MAC)
        message = websocket.receive_json()

    assert response.json() == {"updated_devices": ["mailbox-a"]}
    assert message == {"event": "printer_command", "data": {"mode": "cups", **BODY}}
    assert client.get("/api/admin/print-host", headers=ADMIN).json()["host"] == "10.150.0.181"


def test_device_already_on_same_host_is_left_alone(client):
    with client.websocket_connect("/ws/device/mailbox-a"):
        printer_status["mailbox-a"] = {"mode": "cups", **BODY, "ok": True}
        response = client.put("/api/print-host", json=BODY, headers=MAC)

    assert response.json() == {"updated_devices": []}


def test_same_command_is_not_repeated_while_device_is_still_failing(client):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        printer_status["mailbox-a"] = {"mode": "cups", "host": "192.168.123.105", "queue": "Q", "ok": True}
        client.put("/api/print-host", json=BODY, headers=MAC)
        websocket.receive_json()
        # 우체통이 아직 옛 주소라고 다시 알려도 5분 안에는 또 보내지 않는다
        second = client.put("/api/print-host", json=BODY, headers=MAC)

    assert second.json() == {"updated_devices": []}


def test_late_device_is_synced_on_printer_status(client):
    client.put("/api/print-host", json=BODY, headers=MAC)
    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        websocket.send_json(
            {"event": "printer_status", "data": {"mode": "cups", "host": "192.168.123.105", "queue": "Q", "ok": True}}
        )
        message = websocket.receive_json()

    assert message == {"event": "printer_command", "data": {"mode": "cups", **BODY}}
