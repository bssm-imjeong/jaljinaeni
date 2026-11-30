from pydantic import BaseModel, Field


class GoogleLoginRequest(BaseModel):
    """POST /api/auth/google: 구글 로그인 버튼이 준 ID 토큰"""

    credential: str = Field(min_length=1)


class UserResponse(BaseModel):
    id: int
    email: str
    name: str
    picture_url: str | None


class MyDeviceResponse(BaseModel):
    """내가 등록한 우체통"""

    id: str
    name: str


class MeResponse(BaseModel):
    """GET /api/auth/me, POST /api/auth/google 응답"""

    user: UserResponse
    devices: list[MyDeviceResponse]
