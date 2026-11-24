from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import utc_now
from app.devices.model import Device
from app.letters.model import Letter


def get_device(db: Session, device_id: str) -> Device | None:
    return db.get(Device, device_id)


def touch_last_seen(db: Session, device_id: str) -> None:
    device = db.get(Device, device_id)
    if device is None:
        return
    device.last_seen = utc_now()
    db.commit()


def is_online(device: Device) -> bool:
    if device.last_seen is None:
        return False
    return utc_now() - device.last_seen <= timedelta(seconds=settings.DEVICE_ONLINE_SECONDS)


def get_last_activity_at(db: Session, device_id: str) -> datetime | None:
    """이 우체통에서 마지막으로 읽음이나 버튼 답장이 있었던 시각 (docs/API.md last_activity_at).

    읽음은 이 우체통이 받은 편지의 read_at, 버튼 답장은 이 우체통이 보낸 quick 편지의 created_at이다.
    둘 다 없으면 None이다.
    """
    last_read_at = db.scalar(select(func.max(Letter.read_at)).where(Letter.to_device == device_id))
    last_quick_reply_at = db.scalar(
        select(func.max(Letter.created_at)).where(Letter.from_device == device_id, Letter.type == "quick")
    )
    times = [time for time in (last_read_at, last_quick_reply_at) if time is not None]
    return max(times) if times else None
