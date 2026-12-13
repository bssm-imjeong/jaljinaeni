from datetime import datetime

from pydantic import BaseModel


class PickupInfoResponse(BaseModel):
    """받기 QR을 찍은 폰에 보여줄 정보 (docs/API.md GET /api/pickup/{code})"""

    device_id: str
    device_name: str
    waiting_count: int
    expires_at: datetime
    # 이 사람이 그 우체통에 등록한 사람인지. false면 [인쇄하기]를 눌러도 403이다.
    is_member: bool


class PickupConfirmResponse(BaseModel):
    # 우체통으로 보낸 편지 수
    printing: int
