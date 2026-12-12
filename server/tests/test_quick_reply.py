from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.devices.model import Device
from app.letters.model import Letter


def _add_printed_letter(db, content):
    now = datetime.now(timezone.utc)
    letter = Letter(
        from_device="mailbox-b",
        to_device="mailbox-a",
        type="text",
        sender_name="도윤",
        content=content,
        created_at=now - timedelta(minutes=10),
        printed_at=now - timedelta(minutes=5),
    )
    db.add(letter)
    db.commit()
    return letter


def _quick_letters(db):
    db.expire_all()
    return list(db.scalars(select(Letter).where(Letter.type == "quick").order_by(Letter.id)))


def _send_quick_reply(client, reply, device_id="mailbox-a", **extra):
    with client.websocket_connect(f"/ws/device/{device_id}") as websocket:
        websocket.send_json({"event": "quick_reply", "data": {"reply": reply, **extra}})
        # 앞 이벤트 처리가 끝난 뒤 연결을 닫도록 하나 더 보낸다.
        websocket.send_json({"event": "heartbeat", "data": {}})


def test_quick_reply_saves_quick_letter_to_pair(client, db):
    _send_quick_reply(client, "love")

    [letter] = _quick_letters(db)
    assert letter.from_device == "mailbox-a"
    assert letter.to_device == "mailbox-b"
    assert letter.sender_name == "할머니 우체통"
    assert letter.content == "사랑해"
    assert letter.printed_at is None


def test_quick_reply_texts(client, db):
    for reply in ("thanks", "love", "miss"):
        _send_quick_reply(client, reply)

    assert [letter.content for letter in _quick_letters(db)] == ["고마워", "사랑해", "보고싶어"]


def test_quick_reply_is_sent_to_connected_pair(client):
    with client.websocket_connect("/ws/device/mailbox-b") as pair_websocket:
        _send_quick_reply(client, "thanks")
        message = pair_websocket.receive_json()

    assert message["event"] == "new_letter"
    assert message["data"]["type"] == "quick"
    assert message["data"]["sender_name"] == "할머니 우체통"
    assert message["data"]["content"] == "고마워"


def test_quick_reply_waits_for_offline_pair_hello(client, db):
    _send_quick_reply(client, "miss")

    with client.websocket_connect("/ws/device/mailbox-b") as pair_websocket:
        pair_websocket.send_json({"event": "hello", "data": {}})
        assert pair_websocket.receive_json()["event"] == "device_info"
        message = pair_websocket.receive_json()

    assert message["data"]["content"] == "보고싶어"


def test_quick_reply_marks_received_letters_read(client, db):
    letter = _add_printed_letter(db, "할머니 잘 지내세요?")

    _send_quick_reply(client, "love")

    db.expire_all()
    assert db.get(Letter, letter.id).read_at is not None


def test_quick_reply_ignores_unknown_reply(client, db):
    letter = _add_printed_letter(db, "할머니 잘 지내세요?")

    _send_quick_reply(client, "banana")

    assert _quick_letters(db) == []
    db.expire_all()
    assert db.get(Letter, letter.id).read_at is None


def test_quick_reply_ignores_non_string_reply(client, db):
    _send_quick_reply(client, ["love"])

    assert _quick_letters(db) == []


def test_quick_reply_without_pair_is_kept_as_sent(client, db, login):
    # 짝이 없어도 답장은 저장되고, 그 우체통에 등록한 사람의 편지함에 내 우체통에서 나간 편지로 뜬다.
    db.get(Device, "mailbox-a").pair_id = None
    db.commit()

    _send_quick_reply(client, "love")

    [letter] = _quick_letters(db)
    assert letter.from_device == "mailbox-a"
    assert letter.to_device is None

    login()
    [item] = client.get("/api/devices/mailbox-a/letters").json()["letters"]
    assert item["id"] == letter.id
    assert item["direction"] == "sent"
    assert item["content"] == "사랑해"


def test_quick_reply_shows_as_received_on_pair_side(client, login):
    # 상대 우체통(a)의 버튼 답장은 내 우체통(b)에 등록한 사람에게 받은 편지다.
    _send_quick_reply(client, "thanks")

    login(devices=("mailbox-b",))
    [item] = client.get("/api/devices/mailbox-b/letters").json()["letters"]
    assert item["direction"] == "received"
    assert item["content"] == "고마워"


def _resident_id(db, device_id, name):
    from app.devices.model import Resident

    return db.scalar(select(Resident.id).where(Resident.device_id == device_id, Resident.name == name))


def test_quick_reply_with_resident_uses_resident_name(client, db):
    # 우체통 화면 "누가 보내세요?"에서 할아버지를 골랐다.
    _send_quick_reply(client, "love", resident_id=_resident_id(db, "mailbox-a", "할아버지"))

    [letter] = _quick_letters(db)
    assert letter.sender_name == "할아버지"
    assert letter.content == "사랑해"


def test_quick_reply_ignores_resident_of_other_device(client, db):
    from app.devices.model import Resident

    other = Resident(device_id="mailbox-b", name="외할머니")
    db.add(other)
    db.commit()

    _send_quick_reply(client, "thanks", resident_id=other.id)
    _send_quick_reply(client, "miss", resident_id="할머니")

    # 이상한 어르신 값만 버리고 답장은 우체통 이름으로 보낸다.
    assert [letter.sender_name for letter in _quick_letters(db)] == ["할머니 우체통", "할머니 우체통"]


def test_hello_sends_device_info_with_residents(client):
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "hello", "data": {}})
        message = websocket.receive_json()

    assert message["event"] == "device_info"
    assert message["data"]["name"] == "할머니 우체통"
    assert [resident["name"] for resident in message["data"]["residents"]] == ["할머니", "할아버지"]
    assert all(isinstance(resident["id"], int) for resident in message["data"]["residents"])


def test_device_info_lists_printed_unread_letters(client, db):
    from datetime import datetime, timezone

    from app.letters.model import Letter

    def add(content, printed, read):
        now = datetime.now(timezone.utc)
        db.add(Letter(from_device="mailbox-b", to_device="mailbox-a", type="text", sender_name="도윤",
                      content=content, printed_at=now if printed else None, read_at=now if read else None))
        db.commit()

    add("인쇄됨 안 읽음", printed=True, read=False)
    add("읽음", printed=True, read=True)
    add("아직 인쇄 전", printed=False, read=False)

    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "hello", "data": {}})
        message = websocket.receive_json()

    unread = message["data"]["unread_letters"]
    assert [letter["content"] for letter in unread] == ["인쇄됨 안 읽음"]
    assert unread[0]["created_at"].endswith("Z")
