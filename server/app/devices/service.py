from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import utc_now
from app.devices.model import Device, DeviceMember, Resident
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


def join_device(db: Session, join_code: str, user_id: int) -> Device | None:
    """등록 코드가 맞으면 사용자를 그 우체통 가족으로 넣는다. 코드가 틀리면 None.

    이미 등록한 가족이면 아무것도 바꾸지 않는다 (QR을 다시 찍어도 오류가 나지 않게).
    """
    device = db.scalar(select(Device).where(Device.join_code == join_code))
    if device is None:
        return None
    if db.get(DeviceMember, (device.id, user_id)) is None:
        db.add(DeviceMember(device_id=device.id, user_id=user_id))
        db.commit()
    return device


def list_residents(db: Session, device_id: str) -> list[Resident]:
    """이 우체통의 어르신을 화면 순서대로"""
    statement = (
        select(Resident)
        .where(Resident.device_id == device_id)
        .order_by(Resident.sort_order, Resident.id)
    )
    return list(db.scalars(statement))


def device_info_data(db: Session, device_id: str) -> dict[str, object]:
    """device_info 이벤트 data (docs/API.md). 우체통 화면은 로그인이 없어서 REST 대신 이걸로 받는다."""
    device = db.get(Device, device_id)
    return {
        "name": device.name if device is not None else "",
        "residents": [
            {"id": resident.id, "name": resident.name} for resident in list_residents(db, device_id)
        ],
    }
