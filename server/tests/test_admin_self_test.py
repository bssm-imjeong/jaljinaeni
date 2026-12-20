"""관리자 우체통 테스트: self_test_command 보내기, self_test_status 읽기"""

import pytest

from app.devices.connection_manager import self_test_status

ADMIN = {"X-Admin-Token": "test-admin-token"}
URL = "/api/admin/devices/mailbox-a/self-test"


@pytest.fixture(autouse=True)
def clear_status():
    self_test_status.clear()
    yield
    self_test_status.clear()


def test_requires_admin(client):
    assert client.post(URL).status_code == 401
    assert client.get(URL).status_code == 401


def test_offline_device_returns_409(client):
    assert client.post(URL, headers=ADMIN).status_code == 409
    assert client.get(URL, headers=ADMIN).json() == {"connected": False, "status": None}


def test_command_goes_to_device_and_result_comes_back(client):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        test_id = client.post(URL, headers=ADMIN).json()["test_id"]
        assert websocket.receive_json() == {"event": "self_test_command", "data": {"test_id": test_id}}

        result = {
            "test_id": test_id,
            "running": False,
            "steps": [{"name": "printer", "state": "failed", "detail": "printer_offline"}],
        }
        websocket.send_json({"event": "self_test_status", "data": result})
        # 다음 메시지가 처리됐다는 건 앞의 상태도 처리됐다는 뜻이다
        websocket.send_json({"event": "hello", "data": {}})
        websocket.receive_json()

        assert client.get(URL, headers=ADMIN).json() == {"connected": True, "status": result}
