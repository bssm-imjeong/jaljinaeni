from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DeviceAlertResponse(BaseModel):
    """안부 알림 (docs/DB.md alerts). 해결되지 않은 알림만 내려간다."""

    id: int
    type: Literal["unread", "offline"]
    letter_id: int | None
    message: str
    sent_at: datetime


class PairDeviceResponse(BaseModel):
    """짝(상대) 우체통 정보 (docs/API.md GET /api/devices/{device_id} 의 pair)"""

    id: str
    name: str
    online: bool
    last_seen: datetime | None
    # 짝 우체통에서 마지막으로 읽음이나 버튼 답장이 있었던 시각
    last_activity_at: datetime | None
    # 상대 우체통에 붙은 알림 (내가 보낸 편지를 안 읽음, 상대 우체통 연결 끊김)
    alerts: list[DeviceAlertResponse]


class LetterDestinationResponse(BaseModel):
    """웹에서 쓴 편지가 인쇄될 우체통"""

    id: str
    name: str
    online: bool


class ResidentResponse(BaseModel):
    """우체통을 같이 쓰는 어르신"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class DeviceResponse(BaseModel):
    """우체통 정보 응답 (GET /api/devices/{device_id})"""

    id: str
    name: str
    # 화면 순서대로. 아직 등록하지 않은 우체통은 빈 목록이다
    residents: list[ResidentResponse]
    pair: PairDeviceResponse | None
    # 편지가 인쇄될 우체통. 보통은 짝, 시연 모드면 이 우체통이다. 없으면 편지를 보낼 수 없다
    letter_destination: LetterDestinationResponse | None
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
