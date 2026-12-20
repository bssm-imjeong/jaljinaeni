from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import utc_now
from app.devices import demo_mode
from app.devices.model import Device, DeviceMember, Resident
from app.letters.model import Letter


def get_device(db: Session, device_id: str) -> Device | None:
    return db.get(Device, device_id)


def letter_destination_id(my_device: Device) -> str | None:
    """웹에서 쓴 편지가 인쇄될 우체통. 보통은 짝이고, 시연 모드면 QR을 찍은 그 우체통이다 (docs/SPEC.md F1)."""
    if demo_mode.is_enabled():
        return my_device.id
    return my_device.pair_id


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
        # 인쇄됐지만 아직 안 읽은 편지. 우체통 에이전트를 다시 켜도 답장 버튼이 동작하게 한다 (SPEC F4)
        "unread_letters": [
            {
                "id": letter.id,
                "type": letter.type,
                "sender_name": letter.sender_name,
                "content": letter.content,
                "created_at": letter.created_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
            }
            for letter in list_printed_unread_letters(db, device_id)
        ],
    }


# 우체통 화면이 기억하는 안 읽은 편지 수와 같다 (device/agent/controller.py REMEMBERED_UNREAD_LETTERS)
UNREAD_LETTERS_IN_DEVICE_INFO = 10


def list_printed_unread_letters(db: Session, device_id: str) -> list[Letter]:
    """이 우체통으로 와서 인쇄됐지만 아직 안 읽은 편지. 오래된 순서, 최근 UNREAD_LETTERS_IN_DEVICE_INFO개."""
    statement = (
        select(Letter)
        .where(Letter.to_device == device_id, Letter.printed_at.is_not(None), Letter.read_at.is_(None))
        .order_by(Letter.created_at.desc(), Letter.id.desc())
        .limit(UNREAD_LETTERS_IN_DEVICE_INFO)
    )
    return list(reversed(list(db.scalars(statement))))
