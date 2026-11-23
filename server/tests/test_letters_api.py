from app.devices.model import Device
from app.letters.model import Letter


def _add_unpaired_device(db, device_id="mailbox-c"):
    db.add(Device(id=device_id, name="짝 없는 우체통"))
    db.commit()


def _send(client, device_id, sender_name="도윤", content="할머니 잘 지내세요?"):
    return client.post(
        f"/api/devices/{device_id}/letters",
        json={"sender_name": sender_name, "content": content},
    )


def test_send_letter_saves_to_pair(client, db):
    response = _send(client, "mailbox-b")

    assert response.status_code == 201
    body = response.json()
    assert body["from_device"] == "mailbox-b"
    assert body["to_device"] == "mailbox-a"
    assert body["type"] == "text"
    assert body["status"] == "sent"
    assert body["created_at"].endswith("Z")
    saved = db.get(Letter, body["id"])
    assert saved.content == "할머니 잘 지내세요?"
    assert saved.printed_at is None


def test_send_letter_strips_whitespace(client):
    response = _send(client, "mailbox-b", sender_name="  도윤  ", content="  안녕  ")

    assert response.status_code == 201
    assert response.json()["sender_name"] == "도윤"
    assert response.json()["content"] == "안녕"


def test_send_letter_delivers_new_letter_when_connected(client):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "heartbeat", "data": {}})
        response = _send(client, "mailbox-b")
        message = websocket.receive_json()

    assert response.status_code == 201
    assert message["event"] == "new_letter"
    assert message["data"]["id"] == response.json()["id"]
    assert message["data"]["content"] == "할머니 잘 지내세요?"


def test_send_letter_unknown_device_returns_404(client):
    response = _send(client, "mailbox-z")

    assert response.status_code == 404


def test_send_letter_without_pair_returns_409(client, db):
    _add_unpaired_device(db)

    response = _send(client, "mailbox-c")

    assert response.status_code == 409


def test_send_letter_rejects_invalid_body(client):
    response = _send(client, "mailbox-b", sender_name="   ", content="x" * 201)

    assert response.status_code == 422
    invalid_fields = {error["loc"][-1] for error in response.json()["detail"]}
    assert invalid_fields == {"sender_name", "content"}
