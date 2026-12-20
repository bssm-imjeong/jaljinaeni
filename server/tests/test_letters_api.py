from app.core.config import settings
from app.devices.model import Device
from app.letters import service as letter_service
from app.letters.model import Letter


def _add_device(db, device_id="mailbox-c"):
    db.add(Device(id=device_id, name="새 우체통"))
    db.commit()


def _send(client, device_id="mailbox-a", content="할머니 잘 지내세요?"):
    return client.post(f"/api/devices/{device_id}/letters", json={"content": content})


def test_send_letter_goes_to_pair_device(client, db, login):
    # 내 우체통(mailbox-a) QR로 등록하고 보내면 짝인 상대 우체통(mailbox-b)으로 간다.
    user = login(name="도윤")

    response = _send(client)

    assert response.status_code == 201
    body = response.json()
    assert body["from_device"] == "mailbox-a"
    assert body["to_device"] == "mailbox-b"
    assert body["from_user"] == {"id": user.id, "name": "도윤"}
    assert body["sender_name"] == "도윤"
    assert body["type"] == "text"
    assert body["status"] == "sent"
    assert body["created_at"].endswith("Z")
    saved = db.get(Letter, body["id"])
    assert saved.content == "할머니 잘 지내세요?"
    assert saved.from_user_id == user.id
    assert saved.printed_at is None


def test_send_letter_ignores_sender_name_in_body(client, login):
    login(name="도윤")

    response = client.post(
        "/api/devices/mailbox-a/letters",
        json={"sender_name": "다른 사람", "content": "  안녕  "},
    )

    assert response.status_code == 201
    assert response.json()["sender_name"] == "도윤"
    assert response.json()["content"] == "안녕"


def test_send_letter_without_pair_returns_409(client, db, login):
    db.get(Device, "mailbox-a").pair_id = None
    db.commit()
    login()

    response = _send(client)

    assert response.status_code == 409
    assert db.query(Letter).count() == 0


def test_send_letter_delivers_new_letter_to_pair_when_connected(client, login):
    login()
    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        websocket.send_json({"event": "heartbeat", "data": {}})
        response = _send(client)
        message = websocket.receive_json()

    assert response.status_code == 201
    assert message["event"] == "new_letter"
    assert message["data"]["id"] == response.json()["id"]
    assert message["data"]["sender_name"] == "도윤"
    assert message["data"]["content"] == "할머니 잘 지내세요?"


def test_send_letter_requires_login(client):
    assert _send(client).status_code == 401


def test_send_letter_to_device_not_joined_returns_403(client, db, login):
    _add_device(db)
    login(devices=("mailbox-a",))

    response = _send(client, "mailbox-c")

    assert response.status_code == 403
    assert db.query(Letter).count() == 0


def test_send_letter_unknown_device_returns_404(client, login):
    login()

    assert _send(client, "mailbox-z").status_code == 404


def test_send_letter_rejects_invalid_body(client, login):
    login()

    response = _send(client, content="x" * 201)

    assert response.status_code == 422
    assert {error["loc"][-1] for error in response.json()["detail"]} == {"content"}
    assert _send(client, content="   ").status_code == 422


def _send_letters(db, count):
    """내 우체통(a)에서 상대(b)로 간 편지와 상대 우체통(b)의 버튼 답장을 번갈아 만든다. 편지 ID 목록을 돌려준다."""
    letter_ids = []
    for index in range(count):
        if index % 2 == 0:
            letter = Letter(
                from_device="mailbox-a", to_device="mailbox-b", type="text", sender_name="도윤", content=f"편지{index + 1}"
            )
            db.add(letter)
            db.commit()
        else:
            letter = letter_service.create_quick_reply(db, "mailbox-b", "love")
        letter_ids.append(letter.id)
    return letter_ids


def test_list_letters_newest_first_with_my_mailbox_direction(client, db, login):
    login()
    letter_ids = _send_letters(db, 3)

    response = client.get("/api/devices/mailbox-a/letters")

    assert response.status_code == 200
    letters = response.json()["letters"]
    assert [letter["id"] for letter in letters] == list(reversed(letter_ids))
    # 내 우체통에서 나간 편지는 sent, 상대 우체통에서 온 답장은 received
    assert [letter["direction"] for letter in letters] == ["sent", "received", "sent"]


def test_list_letters_shows_letters_sent_to_me(client, db, login):
    # 상대(b)가 웹에서 보낸 편지는 내 우체통(a)으로 와서 내 편지함에 받은 편지로 뜬다.
    login(devices=("mailbox-b",), name="민지")
    _send(client, "mailbox-b", "보고 싶어")

    login(name="도윤")
    [item] = client.get("/api/devices/mailbox-a/letters").json()["letters"]

    assert item["direction"] == "received"
    assert item["sender_name"] == "민지"
    assert item["content"] == "보고 싶어"


def test_list_letters_limit_and_before(client, db, login):
    login()
    letter_ids = _send_letters(db, 5)

    first_page = client.get("/api/devices/mailbox-a/letters", params={"limit": 2}).json()["letters"]
    next_page = client.get(
        "/api/devices/mailbox-a/letters", params={"limit": 2, "before": first_page[-1]["id"]}
    ).json()["letters"]

    assert [letter["id"] for letter in first_page] == [letter_ids[4], letter_ids[3]]
    assert [letter["id"] for letter in next_page] == [letter_ids[2], letter_ids[1]]


def test_list_letters_empty_for_device_without_letters(client, db, login):
    _add_device(db)
    login(devices=("mailbox-c",))

    response = client.get("/api/devices/mailbox-c/letters")

    assert response.status_code == 200
    assert response.json() == {"letters": []}


def test_list_letters_permissions(client, db, login):
    assert client.get("/api/devices/mailbox-a/letters").status_code == 401

    login(devices=())
    assert client.get("/api/devices/mailbox-a/letters").status_code == 403
    assert client.get("/api/devices/mailbox-z/letters").status_code == 404


def test_list_letters_rejects_out_of_range_query(client, login):
    login()
    assert client.get("/api/devices/mailbox-a/letters", params={"limit": 0}).status_code == 422
    assert client.get("/api/devices/mailbox-a/letters", params={"limit": 101}).status_code == 422
    assert client.get("/api/devices/mailbox-a/letters", params={"before": 0}).status_code == 422


def test_get_letter_returns_status(client, login):
    login()
    letter_id = _send(client).json()["id"]

    response = client.get(f"/api/letters/{letter_id}")
    assert response.status_code == 200
    assert response.json()["status"] == "sent"

    with client.websocket_connect("/ws/device/mailbox-b") as websocket:
        websocket.send_json({"event": "printed", "data": {"letter_id": letter_id}})
        websocket.send_json({"event": "heartbeat", "data": {}})

    assert client.get(f"/api/letters/{letter_id}").json()["status"] == "printed"


def test_get_letter_only_for_family_of_that_device(client, db, login):
    login(name="도윤")
    letter_id = _send(client).json()["id"]

    login(devices=(), name="모르는사람")
    assert client.get(f"/api/letters/{letter_id}").status_code == 403

    client.cookies.clear()
    assert client.get(f"/api/letters/{letter_id}").status_code == 401


def test_get_letter_unknown_returns_404(client, login):
    login()

    assert client.get("/api/letters/9999").status_code == 404


def test_demo_mode_prints_at_scanned_mailbox(client, login, monkeypatch):
    # 시연 모드: QR을 찍은 우체통(mailbox-a)에서 바로 인쇄된다.
    monkeypatch.setattr(settings, "PRINT_AT_SCANNED_MAILBOX", True)
    login()

    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "heartbeat", "data": {}})
        response = _send(client)
        message = websocket.receive_json()

    assert response.status_code == 201
    assert response.json()["to_device"] == "mailbox-a"
    assert message["event"] == "new_letter"
    assert message["data"]["id"] == response.json()["id"]
    assert client.get("/api/devices/mailbox-a").json()["letter_destination"]["id"] == "mailbox-a"


def test_demo_mode_shows_own_letter_as_sent_and_button_reply_as_received(client, db, login, monkeypatch):
    monkeypatch.setattr(settings, "PRINT_AT_SCANNED_MAILBOX", True)
    login()
    _send(client)
    letter_service.create_quick_reply(db, "mailbox-a", "love")

    letters = client.get("/api/devices/mailbox-a/letters").json()["letters"]

    assert [(letter["type"], letter["direction"]) for letter in letters] == [("quick", "received"), ("text", "sent")]


def test_demo_mode_works_without_pair(client, db, login, monkeypatch):
    monkeypatch.setattr(settings, "PRINT_AT_SCANNED_MAILBOX", True)
    db.get(Device, "mailbox-a").pair_id = None
    db.commit()
    login()

    assert _send(client).status_code == 201


def test_letter_destination_is_pair_by_default(client, login):
    login()

    assert client.get("/api/devices/mailbox-a").json()["letter_destination"]["id"] == "mailbox-b"
