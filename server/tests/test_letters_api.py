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


def _send_letters(client, count):
    """mailbox-b, mailbox-a 가 번갈아 편지를 보낸다. 보낸 편지 ID 목록을 돌려준다."""
    letter_ids = []
    for index in range(count):
        device_id = "mailbox-b" if index % 2 == 0 else "mailbox-a"
        response = _send(client, device_id, content=f"편지{index + 1}")
        letter_ids.append(response.json()["id"])
    return letter_ids


def test_list_letters_newest_first_with_direction(client):
    letter_ids = _send_letters(client, 3)

    response = client.get("/api/devices/mailbox-a/letters")

    assert response.status_code == 200
    letters = response.json()["letters"]
    assert [letter["id"] for letter in letters] == list(reversed(letter_ids))
    assert [letter["direction"] for letter in letters] == ["received", "sent", "received"]


def test_list_letters_limit_and_before(client):
    letter_ids = _send_letters(client, 5)

    first_page = client.get("/api/devices/mailbox-b/letters", params={"limit": 2}).json()["letters"]
    next_page = client.get(
        "/api/devices/mailbox-b/letters", params={"limit": 2, "before": first_page[-1]["id"]}
    ).json()["letters"]

    assert [letter["id"] for letter in first_page] == [letter_ids[4], letter_ids[3]]
    assert [letter["id"] for letter in next_page] == [letter_ids[2], letter_ids[1]]


def test_list_letters_empty_for_device_without_letters(client, db):
    _add_unpaired_device(db)

    response = client.get("/api/devices/mailbox-c/letters")

    assert response.status_code == 200
    assert response.json() == {"letters": []}


def test_list_letters_unknown_device_returns_404(client):
    response = client.get("/api/devices/mailbox-z/letters")

    assert response.status_code == 404


def test_list_letters_rejects_out_of_range_query(client):
    assert client.get("/api/devices/mailbox-a/letters", params={"limit": 0}).status_code == 422
    assert client.get("/api/devices/mailbox-a/letters", params={"limit": 101}).status_code == 422
    assert client.get("/api/devices/mailbox-a/letters", params={"before": 0}).status_code == 422


def test_get_letter_returns_status(client, db):
    letter_id = _send(client, "mailbox-b").json()["id"]

    response = client.get(f"/api/letters/{letter_id}")
    assert response.status_code == 200
    assert response.json()["status"] == "sent"

    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "printed", "data": {"letter_id": letter_id}})
        websocket.send_json({"event": "heartbeat", "data": {}})

    assert client.get(f"/api/letters/{letter_id}").json()["status"] == "printed"


def test_get_letter_unknown_returns_404(client):
    response = client.get("/api/letters/9999")

    assert response.status_code == 404
