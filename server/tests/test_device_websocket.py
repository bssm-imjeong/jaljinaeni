import pytest
from starlette.websockets import WebSocketDisconnect

from app.devices.connection_manager import connection_manager
from app.devices.model import Device


def _last_seen(db, device_id):
    db.expire_all()
    return db.get(Device, device_id).last_seen


def test_unknown_device_is_rejected(client):
    with pytest.raises(WebSocketDisconnect) as error:
        with client.websocket_connect("/ws/device/nobody") as websocket:
            websocket.receive_json()
    assert error.value.code == 1008


def test_hello_registers_connection_and_updates_last_seen(client, db):
    assert _last_seen(db, "mailbox-a") is None
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "hello", "data": {"version": "0.1.0", "printer_ok": True}})
        websocket.send_json({"event": "heartbeat", "data": {}})  # 처리 순서를 맞추기 위한 두 번째 메시지
        websocket.send_json({"event": "heartbeat", "data": {}})
        assert connection_manager.is_connected("mailbox-a")
    assert _last_seen(db, "mailbox-a") is not None
    assert not connection_manager.is_connected("mailbox-a")


def test_heartbeat_moves_last_seen_forward(client, db):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "hello", "data": {}})
        websocket.send_json({"event": "heartbeat", "data": {}})
    first = _last_seen(db, "mailbox-a")
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "heartbeat", "data": {}})
    assert _last_seen(db, "mailbox-a") > first


def test_malformed_and_unknown_events_do_not_close_connection(client, db):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json(["not", "an", "event"])
        websocket.send_json({"event": "dance", "data": {}})
        websocket.send_json({"event": "heartbeat", "data": "oops"})
        websocket.send_json({"event": "heartbeat", "data": {}})
    assert _last_seen(db, "mailbox-a") is not None


def test_new_connection_with_same_id_closes_previous_one(client):
    with client.websocket_connect("/ws/device/mailbox-a") as first:
        first.send_json({"event": "hello", "data": {}})
        assert first.receive_json()["event"] == "device_info"
        with client.websocket_connect("/ws/device/mailbox-a") as second:
            second.send_json({"event": "hello", "data": {}})
            with pytest.raises(WebSocketDisconnect) as error:
                first.receive_json()
            assert error.value.code == 4000
            assert connection_manager.is_connected("mailbox-a")
