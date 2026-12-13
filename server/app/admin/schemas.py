from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DeviceErrorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: str
    letter_id: int | None
    code: str
    detail: str | None
    attempts: int | None
    created_at: datetime


class DeviceErrorListResponse(BaseModel):
    errors: list[DeviceErrorResponse]


class SoundCommandRequest(BaseModel):
    """스피커 소리 테스트 명령. youtube는 url, play는 name, volume은 volume이 필요하다."""

    action: Literal["youtube", "play", "stop", "volume", "status"]
    url: str | None = Field(default=None, max_length=500)
    name: str | None = Field(default=None, max_length=200)
    volume: int | None = Field(default=None, ge=0, le=100)


class SoundCommandResponse(BaseModel):
    sent: bool


class SoundStatusResponse(BaseModel):
    connected: bool
    # 우체통이 마지막으로 보낸 상태 (files, playing, current, volume, error, busy). 아직 없으면 null
    status: dict[str, Any] | None


class AdminTokenChangeRequest(BaseModel):
    """새 관리자 토큰. 추측하기 어렵게 16자 이상, 앞뒤 공백 없이."""

    new_token: str = Field(min_length=16, max_length=200, pattern=r"^\S(.*\S)?$")
