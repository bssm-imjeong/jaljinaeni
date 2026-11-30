from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PairDeviceResponse(BaseModel):
    """짝 우체통 정보 (docs/API.md GET /api/devices/{device_id} 의 pair)"""

    id: str
    name: str
    online: bool
    last_seen: datetime | None
    # 짝 우체통에서 마지막으로 읽음이나 버튼 답장이 있었던 시각
    last_activity_at: datetime | None


class DeviceAlertResponse(BaseModel):
    """안부 알림 (docs/DB.md alerts). 해결되지 않은 알림만 내려간다."""

    id: int
    type: Literal["unread", "offline"]
    letter_id: int | None
    message: str
    sent_at: datetime


class DeviceResponse(BaseModel):
    """우체통 상태 응답 (GET /api/devices/{device_id})"""

    id: str
    name: str
    pair: PairDeviceResponse | None
    online: bool
    last_seen: datetime | None
    alerts: list[DeviceAlertResponse]


class DeviceJoinRequest(BaseModel):
    """POST /api/devices/join: 우체통 QR에 들어 있는 등록 코드"""

    model_config = ConfigDict(str_strip_whitespace=True)

    code: str = Field(min_length=1, max_length=64)


class DeviceJoinResponse(BaseModel):
    """등록한 우체통"""

    id: str
    name: str
