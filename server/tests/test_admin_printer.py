"""관리자 프린터 설정: printer_command 보내기, printer_status 읽기"""

import pytest

from app.devices.connection_manager import printer_status

ADMIN = {"X-Admin-Token": "test-admin-token"}
CUPS = {"mode": "cups", "host": "192.168.0.12", "queue": "YXQ_HM_24_28_2"}


@pytest.fixture(autouse=True)
def clear_printer_status():
    printer_status.clear()
    yield
    printer_status.clear()


def test_printer_command_requires_admin_token(client):
    assert client.post("/api/admin/devices/mailbox-a/printer", json=CUPS).status_code == 401
    assert client.get("/api/admin/devices/mailbox-a/printer").status_code == 401


@pytest.mark.parametrize(
    "body",
    [
        {**CUPS, "host": "a;rm -rf /"},
        {**CUPS, "host": "$(reboot)"},
        {**CUPS, "queue": "q --evil"},
        {"mode": "cups", "host": "192.168.0.12"},
        {"mode": "cups", "queue": "YXQ_HM_24_28_2"},
        {"mode": "network"},
    ],
)
def test_bad_printer_command_is_rejected(client, body):
    response = client.post("/api/admin/devices/mailbox-a/printer", json=body, headers=ADMIN)

    assert response.status_code == 422


def test_printer_command_to_offline_device_returns_409(client):
    response = client.post("/api/admin/devices/mailbox-a/printer", json=CUPS, headers=ADMIN)

    assert response.status_code == 409


def test_connected_device_receives_printer_command(client):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        response = client.post("/api/admin/devices/mailbox-a/printer", json=CUPS, headers=ADMIN)
        message = websocket.receive_json()

    assert response.json() == {"sent": True}
    assert message == {"event": "printer_command", "data": CUPS}


def test_file_mode_drops_host_and_queue(client):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        client.post("/api/admin/devices/mailbox-a/printer", json={**CUPS, "mode": "file"}, headers=ADMIN)
        message = websocket.receive_json()

    assert message == {"event": "printer_command", "data": {"mode": "file"}}


def test_printer_status_is_stored_for_admin(client):
    status = {"mode": "cups", "host": "192.168.0.12", "queue": "YXQ_HM_24_28_2", "ok": True, "reachable": False}
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "printer_status", "data": status})
        # 다음 메시지가 처리됐다는 건 앞의 printer_status도 처리됐다는 뜻이다
        websocket.send_json({"event": "hello", "data": {}})
        websocket.receive_json()
        response = client.get("/api/admin/devices/mailbox-a/printer", headers=ADMIN)

    assert response.json() == {"connected": True, "status": status}


def test_print_layout_command_requires_admin_token(client):
    assert client.post("/api/admin/devices/mailbox-a/print-layout", json={"layout": "a4"}).status_code == 401


@pytest.mark.parametrize("body", [{"layout": "poster"}, {}, {"layout": None}])
def test_bad_print_layout_is_rejected(client, body):
    response = client.post("/api/admin/devices/mailbox-a/print-layout", json=body, headers=ADMIN)

    assert response.status_code == 422


def test_print_layout_to_offline_device_returns_409(client):
    response = client.post("/api/admin/devices/mailbox-a/print-layout", json={"layout": "a4"}, headers=ADMIN)

    assert response.status_code == 409


def test_connected_device_receives_print_layout_command(client):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        response = client.post("/api/admin/devices/mailbox-a/print-layout", json={"layout": "a4"}, headers=ADMIN)
        message = websocket.receive_json()

    assert response.json() == {"sent": True}
    assert message == {"event": "print_layout_command", "data": {"layout": "a4"}}


def test_print_layout_command_carries_paper(client):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        client.post(
            "/api/admin/devices/mailbox-a/print-layout", json={"layout": "a4", "paper": "roll"}, headers=ADMIN
        )
        message = websocket.receive_json()

    assert message == {"event": "print_layout_command", "data": {"layout": "a4", "paper": "roll"}}


@pytest.mark.parametrize("paper", ["narrow57", "narrow37"])
def test_print_layout_command_accepts_narrow_rolls(client, paper):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        client.post(
            "/api/admin/devices/mailbox-a/print-layout", json={"layout": "receipt", "paper": paper}, headers=ADMIN
        )
        message = websocket.receive_json()

    assert message["data"] == {"layout": "receipt", "paper": paper}


def test_bad_paper_is_rejected(client):
    response = client.post(
        "/api/admin/devices/mailbox-a/print-layout", json={"layout": "a4", "paper": "letter"}, headers=ADMIN
    )

    assert response.status_code == 422
