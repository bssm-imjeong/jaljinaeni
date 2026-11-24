from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class PairDeviceResponse(BaseModel):
    """짝 우체통 정보 (docs/API.md GET /api/devices/{device_id} 의 pair)"""

    id: str
    name: str
    online: bool
    last_seen: datetime | None
    # 짝 우체통에서 마지막으로 읽음이나 버튼 답장이 있었던 시각
    last_activity_at: datetime | None


class DeviceAlertResponse(BaseModel):
    """안부 알림 (docs/DB.md alerts). 알림 기능(F6)은 아직 없어서 지금은 항상 빈 목록이다."""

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
