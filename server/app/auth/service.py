from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.google import GoogleProfile
from app.core.database import utc_now
from app.devices.model import Device, DeviceMember
from app.users.model import User


def login_with_google(db: Session, profile: GoogleProfile) -> User:
    """구글 계정으로 사용자를 찾고, 없으면 만든다. 이름과 사진은 로그인할 때마다 구글 값으로 맞춘다."""
    user = db.scalar(select(User).where(User.google_sub == profile.sub))
    if user is None:
        user = User(google_sub=profile.sub)
        db.add(user)
    user.email = profile.email
    user.name = profile.name
    user.picture_url = profile.picture_url
    user.last_login_at = utc_now()
    db.commit()
    db.refresh(user)
    return user


def list_user_devices(db: Session, user_id: int) -> list[Device]:
    """이 사용자가 등록한 우체통 (등록한 순서)"""
    statement = (
        select(Device)
        .join(DeviceMember, DeviceMember.device_id == Device.id)
        .where(DeviceMember.user_id == user_id)
        .order_by(DeviceMember.joined_at, Device.id)
    )
    return list(db.scalars(statement))


def is_device_member(db: Session, device_id: str, user_id: int) -> bool:
    return db.get(DeviceMember, (device_id, user_id)) is not None
