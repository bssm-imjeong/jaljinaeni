from datetime import datetime, timedelta, timezone

from app.letters import delivery
from app.letters.model import Letter


def _add_letter(db, content, to_device="mailbox-a", printed=True, read=False):
    now = datetime.now(timezone.utc)
    letter = Letter(
        from_device="mailbox-b" if to_device == "mailbox-a" else "mailbox-a",
        to_device=to_device,
        type="text",
        sender_name="도윤",
        content=content,
        created_at=now - timedelta(minutes=10),
        printed_at=now - timedelta(minutes=5) if printed else None,
        read_at=now - timedelta(minutes=1) if read else None,
    )
    db.add(letter)
    db.commit()
    return letter


def _read_at(db, letter_id):
    db.expire_all()
    return db.get(Letter, letter_id).read_at


def _send_read(client, source="sensor", device_id="mailbox-a"):
    with client.websocket_connect(f"/ws/device/{device_id}") as websocket:
        websocket.send_json({"event": "read", "data": {"source": source}})
        # 앞 이벤트 처리가 끝난 뒤 연결을 닫도록 하나 더 보낸다.
        websocket.send_json({"event": "heartbeat", "data": {}})


def test_read_marks_all_printed_unread_letters(client, db):
    first = _add_letter(db, "첫 번째")
    second = _add_letter(db, "두 번째")

    _send_read(client, source="sensor")

    assert _read_at(db, first.id) is not None
    assert _read_at(db, second.id) is not None


def test_read_skips_unprinted_and_other_device_letters(client, db):
    unprinted = _add_letter(db, "아직 인쇄 안 됨", printed=False)
    other_device = _add_letter(db, "B 앞으로", to_device="mailbox-b")

    _send_read(client, source="button")

    assert _read_at(db, unprinted.id) is None
    assert _read_at(db, other_device.id) is None


def test_read_keeps_first_read_time(client, db):
    already_read = _add_letter(db, "이미 읽음", read=True)
    first_read_at = _read_at(db, already_read.id)

    _send_read(client)

    assert _read_at(db, already_read.id) == first_read_at


def test_read_with_unknown_source_still_marks_read(client, db):
    letter = _add_letter(db, "센서 값이 이상해도")

    _send_read(client, source="banana")

    assert _read_at(db, letter.id) is not None


def test_read_status_shows_in_letter_api(client, db, login):
    login()
    letter = _add_letter(db, "웹에서 확인")
    assert client.get(f"/api/letters/{letter.id}").json()["status"] == "printed"

    _send_read(client)

    assert client.get(f"/api/letters/{letter.id}").json()["status"] == "read"


def test_mark_received_letters_read_returns_empty_when_nothing_to_read(db):
    _add_letter(db, "아직 인쇄 안 됨", printed=False)

    assert delivery.mark_received_letters_read(db, "mailbox-a") == []
