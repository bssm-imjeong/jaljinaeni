from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import utc_now
from app.devices.model import Device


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
