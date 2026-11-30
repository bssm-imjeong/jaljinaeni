"""구글 ID 토큰 검증. 웹의 [Google로 계속하기]가 준 credential(JWT)을 구글 공개키로 확인한다."""

from dataclasses import dataclass

from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from app.core.config import settings


class GoogleNotConfiguredError(Exception):
    """GOOGLE_CLIENT_ID가 비어 있다."""


class InvalidGoogleTokenError(Exception):
    """서명, 발급 대상(aud), 기간 중 하나가 맞지 않는 토큰이다."""


@dataclass(frozen=True)
class GoogleProfile:
    sub: str
    email: str
    name: str
    picture_url: str | None


def verify_google_credential(credential: str) -> GoogleProfile:
    if not settings.GOOGLE_CLIENT_ID:
        raise GoogleNotConfiguredError
    try:
        claims = id_token.verify_oauth2_token(
            credential, google_requests.Request(), settings.GOOGLE_CLIENT_ID
        )
    except ValueError as error:
        raise InvalidGoogleTokenError from error

    if not claims.get("email_verified"):
        raise InvalidGoogleTokenError
    email = claims["email"]
    return GoogleProfile(
        sub=claims["sub"],
        email=email,
        # 이름을 공개하지 않은 계정은 이메일 앞부분을 이름으로 쓴다.
        name=(claims.get("name") or email.split("@")[0])[:50],
        picture_url=claims.get("picture"),
    )
