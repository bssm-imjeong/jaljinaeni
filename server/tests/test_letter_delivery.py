import asyncio
from datetime import datetime, timedelta, timezone

from app.letters import delivery
from app.letters.model import Letter


def _add_letter(db, content, minutes_ago=0, to_device="mailbox-a", printed=False):
    letter = Letter(
        from_device="mailbox-b" if to_device == "mailbox-a" else "mailbox-a",
        to_device=to_device,
        type="text",
        sender_name="도윤",
        content=content,
        created_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
        printed_at=datetime.now(timezone.utc) if printed else None,
    )
    db.add(letter)
    db.commit()
    return letter


def _printed_at(db, letter_id):
    db.expire_all()
    return db.get(Letter, letter_id).printed_at


def test_hello_resends_unprinted_letters_oldest_first(client, db):
    newer = _add_letter(db, "두 번째", minutes_ago=1)
    older = _add_letter(db, "첫 번째", minutes_ago=5)
    _add_letter(db, "이미 인쇄됨", minutes_ago=10, printed=True)
    _add_letter(db, "다른 우체통", minutes_ago=10, to_device="mailbox-b")

    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "hello", "data": {"version": "0.1.0", "printer_ok": True}})
        assert websocket.receive_json()["event"] == "device_info"
        first = websocket.receive_json()
        second = websocket.receive_json()

    assert [first["event"], second["event"]] == ["new_letter", "new_letter"]
    assert [first["data"]["id"], second["data"]["id"]] == [older.id, newer.id]
    assert first["data"]["content"] == "첫 번째"
    assert first["data"]["created_at"].endswith("Z")
    assert set(first["data"]) == {
        "id",
        "type",
        "sender_name",
        "recipient_title",
        "sender_title",
        "content",
        "created_at",
    }


def test_printed_sets_printed_at_and_stops_resend(client, db):
    letter = _add_letter(db, "안녕하세요")

    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "hello", "data": {}})
        assert websocket.receive_json()["event"] == "device_info"
        assert websocket.receive_json()["data"]["id"] == letter.id
        websocket.send_json({"event": "printed", "data": {"letter_id": letter.id}})
        websocket.send_json({"event": "heartbeat", "data": {}})

    assert _printed_at(db, letter.id) is not None
    assert delivery.find_unprinted_letters(db, "mailbox-a") == []


def test_printed_ignores_letters_of_other_devices_and_bad_ids(client, db):
    other = _add_letter(db, "B 앞으로", to_device="mailbox-b")

    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "printed", "data": {"letter_id": other.id}})
        websocket.send_json({"event": "printed", "data": {"letter_id": "abc"}})
        websocket.send_json({"event": "printed", "data": {"letter_id": 9999}})
        websocket.send_json({"event": "heartbeat", "data": {}})

    assert _printed_at(db, other.id) is None


def test_printed_twice_keeps_first_time(client, db):
    letter = _add_letter(db, "한 번만")
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "printed", "data": {"letter_id": letter.id}})
        websocket.send_json({"event": "heartbeat", "data": {}})
    first = _printed_at(db, letter.id)
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "printed", "data": {"letter_id": letter.id}})
        websocket.send_json({"event": "heartbeat", "data": {}})
    assert _printed_at(db, letter.id) == first


def test_deliver_letter_sends_immediately_when_connected(client, db):
    letter = _add_letter(db, "바로 가요")
    # 연결 직후 hello 전에 보내 본다 (POST /api/letters 가 저장 뒤 부르는 경우).
    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "heartbeat", "data": {}})
        websocket.send_json({"event": "heartbeat", "data": {}})
        sent = client.portal.call(delivery.deliver_letter, letter)
        message = websocket.receive_json()
    assert sent is True
    assert message == {"event": "new_letter", "data": delivery.to_new_letter_data(letter)}


def test_deliver_letter_returns_false_when_offline(db):
    letter = _add_letter(db, "나중에 가요")
    assert asyncio.run(delivery.deliver_letter(letter)) is False
