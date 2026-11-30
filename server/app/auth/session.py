"""세션 쿠키: 로그인한 사용자 ID를 서버 키로 서명해서 httpOnly 쿠키에 담는다.

쿠키 안에는 사용자 ID만 있다. 서명이 맞지 않거나 기간이 지난 쿠키는 로그인 안 한 것으로 본다.
"""

from itsdangerous import BadSignature, URLSafeTimedSerializer
from fastapi import Response

from app.core.config import settings

SESSION_COOKIE_NAME = "jal_session"
_SALT = "jaljinaeni-session"


class SessionNotConfiguredError(Exception):
    """SESSION_SECRET이 비어 있다."""


def _serializer() -> URLSafeTimedSerializer:
    if not settings.SESSION_SECRET:
        raise SessionNotConfiguredError
    return URLSafeTimedSerializer(settings.SESSION_SECRET, salt=_SALT)


def _max_age_seconds() -> int:
    return settings.SESSION_MAX_AGE_DAYS * 24 * 60 * 60


def make_session_token(user_id: int) -> str:
    return _serializer().dumps({"user_id": user_id})


def set_session_cookie(response: Response, user_id: int) -> None:
    response.set_cookie(
        SESSION_COOKIE_NAME,
        make_session_token(user_id),
        max_age=_max_age_seconds(),
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite="lax",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE,
        samesite="lax",
    )


def read_session_user_id(token: str | None) -> int | None:
    """쿠키 값에서 사용자 ID를 꺼낸다. 없거나 틀리거나 기간이 지났으면 None."""
    if not token or not settings.SESSION_SECRET:
        return None
    try:
        data = _serializer().loads(token, max_age=_max_age_seconds())
    except BadSignature:
        # 기간이 지난 쿠키(SignatureExpired)도 BadSignature의 한 종류다.
        return None
    user_id = data.get("user_id") if isinstance(data, dict) else None
    return user_id if isinstance(user_id, int) else None
