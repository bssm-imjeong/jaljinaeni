"""API 권한 검사 (docs/API.md): 로그인 안 함 401, 그 우체통 가족이 아님 403"""

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.session import SESSION_COOKIE_NAME, read_session_user_id
from app.core.database import get_db
from app.devices.model import Device
from app.users.model import User


def get_current_user(
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> User:
    user_id = read_session_user_id(session_token)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="로그인이 필요해요.")
    return user


def require_device_member(db: Session, device_id: str, user: User) -> Device:
    """우체통이 있고 이 사용자가 등록한 가족이면 우체통을 돌려준다. 없으면 404, 가족이 아니면 403."""
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="우체통을 찾을 수 없어요.")
    if not service.is_device_member(db, device_id, user.id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="이 우체통에 등록한 가족만 볼 수 있어요.")
    return device
