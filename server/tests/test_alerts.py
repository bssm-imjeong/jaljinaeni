from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.alerts import service as alert_service
from app.alerts.model import Alert
from app.core.config import settings
from app.devices.model import Device
from app.letters import delivery
from app.letters.model import Letter

UNREAD_LIMIT = timedelta(minutes=settings.ALERT_UNREAD_MINUTES)
OFFLINE_LIMIT = timedelta(minutes=settings.ALERT_OFFLINE_MINUTES)


def _now():
    return datetime.now(timezone.utc)


def _add_printed_letter(db, printed_ago, from_device="mailbox-b", to_device="mailbox-a", read=False):
    printed_at = _now() - printed_ago
    letter = Letter(
        from_device=from_device,
        to_device=to_device,
        type="text",
        sender_name="도윤",
        content="할머니 잘 지내세요?",
        created_at=printed_at - timedelta(minutes=1),
        printed_at=printed_at,
        read_at=_now() if read else None,
    )
    db.add(letter)
    db.commit()
    return letter


def _set_last_seen(db, device_id, ago):
    db.get(Device, device_id).last_seen = _now() - ago
    db.commit()


def _alerts(db):
    db.expire_all()
    return list(db.scalars(select(Alert).order_by(Alert.id)))


def _api_alerts(client, device_id="mailbox-a"):
    return client.get(f"/api/devices/{device_id}").json()["alerts"]


# unread


def test_unread_alert_goes_to_receiving_mailbox(client, db, login):
    # 가족은 어르신 우체통(mailbox-a)에 등록해서 그 우체통의 알림을 본다.
    login(devices=("mailbox-a", "mailbox-b"))
    letter = _add_printed_letter(db, UNREAD_LIMIT + timedelta(days=1))

    alert_service.check_alerts(db)

    [alert] = _api_alerts(client, "mailbox-a")
    assert alert["type"] == "unread"
    assert alert["letter_id"] == letter.id
    assert alert["message"] == "보낸 편지를 3일째 읽지 않았어요"
    assert _api_alerts(client, "mailbox-b") == []


def test_no_unread_alert_before_limit_or_when_read_or_unprinted(db):
    _add_printed_letter(db, UNREAD_LIMIT - timedelta(minutes=5))
    _add_printed_letter(db, UNREAD_LIMIT + timedelta(days=1), read=True)
    unprinted = Letter(
        from_device="mailbox-b",
        to_device="mailbox-a",
        type="text",
        sender_name="도윤",
        content="아직 인쇄 안 됨",
        created_at=_now() - UNREAD_LIMIT * 2,
    )
    db.add(unprinted)
    db.commit()

    alert_service.check_alerts(db)

    assert _alerts(db) == []


def test_unread_alert_is_created_once(db):
    _add_printed_letter(db, UNREAD_LIMIT + timedelta(hours=1))

    alert_service.check_alerts(db)
    alert_service.check_alerts(db)

    assert len(_alerts(db)) == 1


def test_unread_alert_resolves_when_letter_read(client, db, login):
    login()
    _add_printed_letter(db, UNREAD_LIMIT + timedelta(hours=1))
    alert_service.check_alerts(db)
    assert len(_api_alerts(client)) == 1

    delivery.mark_received_letters_read(db, "mailbox-a")
    alert_service.check_alerts(db)

    assert _api_alerts(client) == []
    [alert] = _alerts(db)
    assert alert.resolved_at is not None


def test_unread_message_without_full_day(db):
    # 시연처럼 기준을 분 단위로 줄였을 때는 일수를 말하지 않는다.
    letter = _add_printed_letter(db, timedelta(minutes=5))
    alert = Alert(device_id="mailbox-b", letter_id=letter.id, type="unread", sent_at=_now())

    assert alert_service.alert_message(db, alert) == "보낸 편지를 아직 읽지 않았어요"


# offline


def test_offline_alert_goes_to_that_mailbox(client, db, login):
    login(devices=("mailbox-a", "mailbox-b"))
    _set_last_seen(db, "mailbox-a", OFFLINE_LIMIT + timedelta(minutes=1))

    alert_service.check_alerts(db)

    [alert] = _api_alerts(client, "mailbox-a")
    assert alert["type"] == "offline"
    assert alert["letter_id"] is None
    assert alert["message"] == f"할머니 우체통이 {settings.ALERT_OFFLINE_MINUTES}분 넘게 연결되지 않았어요"
    assert _api_alerts(client, "mailbox-b") == []


def test_no_offline_alert_when_recent_or_never_connected(db):
    _set_last_seen(db, "mailbox-a", timedelta(minutes=1))
    # mailbox-b는 한 번도 연결된 적 없음 (last_seen 없음)

    alert_service.check_alerts(db)

    assert _alerts(db) == []


def test_offline_alert_is_created_once(db):
    _set_last_seen(db, "mailbox-a", OFFLINE_LIMIT + timedelta(minutes=1))

    alert_service.check_alerts(db)
    alert_service.check_alerts(db)

    assert len(_alerts(db)) == 1


def test_offline_alert_resolves_after_heartbeat(client, db, login):
    login()
    _set_last_seen(db, "mailbox-a", OFFLINE_LIMIT + timedelta(minutes=1))
    alert_service.check_alerts(db)

    with client.websocket_connect("/ws/device/mailbox-a") as websocket:
        websocket.send_json({"event": "heartbeat", "data": {}})
        websocket.send_json({"event": "heartbeat", "data": {}})
    alert_service.check_alerts(db)

    assert _api_alerts(client, "mailbox-a") == []


def test_offline_again_creates_new_alert(db):
    _set_last_seen(db, "mailbox-a", OFFLINE_LIMIT + timedelta(minutes=1))
    alert_service.check_alerts(db)
    _set_last_seen(db, "mailbox-a", timedelta(seconds=10))
    alert_service.check_alerts(db)
    _set_last_seen(db, "mailbox-a", OFFLINE_LIMIT + timedelta(minutes=1))
    alert_service.check_alerts(db)

    alerts = _alerts(db)
    assert len(alerts) == 2
    assert alerts[0].resolved_at is not None
    assert alerts[1].resolved_at is None
