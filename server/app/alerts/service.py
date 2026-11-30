"""안부 알림 판단 (docs/DB.md 알림 규칙, docs/SPEC.md F6)

알림은 우체통에 붙고, 그 우체통에 등록한 가족이 GET /api/devices/{id}로 본다.

- unread: 우체통으로 간 편지가 인쇄된 뒤 ALERT_UNREAD_MINUTES 동안 안 읽히면 그 우체통에 알림을 만든다.
  그 편지가 읽음이 되면 해결한다. 한 편지로는 알림을 한 번만 만든다.
- offline: 우체통이 ALERT_OFFLINE_MINUTES 넘게 연결되지 않으면 그 우체통에 알림을 만든다.
  다시 연결되면 해결한다. 한 번도 연결된 적 없는 우체통(last_seen 없음)은 알리지 않는다.

check_alerts는 스케줄러(app/alerts/scheduler.py)가 주기적으로 부른다.
"""

import logging
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.alerts.model import Alert
from app.core.config import settings
from app.core.database import utc_now
from app.devices.model import Device
from app.letters.model import Letter

logger = logging.getLogger(__name__)


def check_alerts(db: Session) -> None:
    now = utc_now()
    _create_unread_alerts(db, now)
    _resolve_unread_alerts(db, now)
    _create_offline_alerts(db, now)
    _resolve_offline_alerts(db, now)
    db.commit()


def _create_unread_alerts(db: Session, now: datetime) -> None:
    printed_before = now - timedelta(minutes=settings.ALERT_UNREAD_MINUTES)
    # 이미 알림을 만든 편지는 해결됐든 아니든 다시 만들지 않는다.
    alerted_letter_ids = select(Alert.letter_id).where(Alert.type == "unread", Alert.letter_id.is_not(None))
    statement = select(Letter).where(
        Letter.to_device.is_not(None),
        Letter.printed_at.is_not(None),
        Letter.printed_at <= printed_before,
        Letter.read_at.is_(None),
        Letter.id.not_in(alerted_letter_ids),
    )
    for letter in db.scalars(statement):
        db.add(Alert(device_id=letter.to_device, letter_id=letter.id, type="unread", sent_at=now))
        logger.info("unread alert for letter %s (device %s)", letter.id, letter.to_device)


def _resolve_unread_alerts(db: Session, now: datetime) -> None:
    statement = (
        select(Alert)
        .join(Letter, Alert.letter_id == Letter.id)
        .where(Alert.type == "unread", Alert.resolved_at.is_(None), Letter.read_at.is_not(None))
    )
    for alert in db.scalars(statement):
        alert.resolved_at = now
        logger.info("resolved unread alert %s", alert.id)


def _offline_before(now: datetime) -> datetime:
    return now - timedelta(minutes=settings.ALERT_OFFLINE_MINUTES)


def _create_offline_alerts(db: Session, now: datetime) -> None:
    offline_devices = db.scalars(
        select(Device).where(
            Device.last_seen.is_not(None),
            Device.last_seen <= _offline_before(now),
        )
    )
    for device in offline_devices:
        # 이미 열린 알림이 있으면 또 만들지 않는다.
        open_alert = db.scalar(
            select(Alert.id).where(
                Alert.device_id == device.id,
                Alert.type == "offline",
                Alert.resolved_at.is_(None),
            )
        )
        if open_alert is None:
            db.add(Alert(device_id=device.id, type="offline", sent_at=now))
            logger.info("offline alert for device %s", device.id)


def _resolve_offline_alerts(db: Session, now: datetime) -> None:
    open_alerts = db.scalars(select(Alert).where(Alert.type == "offline", Alert.resolved_at.is_(None)))
    for alert in open_alerts:
        device = db.get(Device, alert.device_id)
        if device is None or (device.last_seen is not None and device.last_seen > _offline_before(now)):
            alert.resolved_at = now
            logger.info("resolved offline alert %s", alert.id)


def list_open_alerts(db: Session, device_id: str) -> list[Alert]:
    """GET /api/devices/{id}에 보여줄, 아직 해결되지 않은 알림 (오래된 순)"""
    statement = (
        select(Alert)
        .where(Alert.device_id == device_id, Alert.resolved_at.is_(None))
        .order_by(Alert.sent_at, Alert.id)
    )
    return list(db.scalars(statement))


def alert_message(db: Session, alert: Alert, now: datetime | None = None) -> str:
    """웹 상태 화면에 그대로 보여줄 문구"""
    now = now or utc_now()
    if alert.type == "unread":
        letter = db.get(Letter, alert.letter_id) if alert.letter_id else None
        if letter is not None and letter.printed_at is not None:
            days = (now - letter.printed_at).days
            if days >= 1:
                return f"보낸 편지를 {days}일째 읽지 않았어요"
        return "보낸 편지를 아직 읽지 않았어요"

    device = db.get(Device, alert.device_id)
    device_name = device.name if device else "우체통"
    return f"{device_name}이 {settings.ALERT_OFFLINE_MINUTES}분 넘게 연결되지 않았어요"
