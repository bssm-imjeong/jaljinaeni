"""공공장소 우체통 받기 QR (docs/API.md, docs/SPEC.md F11)

- GET  /api/pickup/{code}  찍은 사람에게 우체통 이름과 기다리는 편지 수를 보여준다. 코드를 쓰지 않는다.
- POST /api/pickup/{code}  그 우체통에 등록한 사람이면 코드를 쓰고 편지를 우체통으로 보낸다 (인쇄 시작).
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.service import is_device_member
from app.core.database import get_db
from app.devices.connection_manager import connection_manager
from app.devices.model import Device
from app.letters import delivery
from app.pickup import service
from app.pickup.schemas import PickupConfirmResponse, PickupInfoResponse
from app.users.model import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/pickup", tags=["pickup"])

CODE_EXPIRED_MESSAGE = "QR이 만료됐어요. 우체통에서 [편지 받기]를 다시 눌러 주세요"
NOT_MEMBER_MESSAGE = "이 우체통에 등록한 사람만 받을 수 있어요"
DEVICE_OFFLINE_MESSAGE = "우체통이 꺼져 있어요"
NO_WAITING_LETTERS_MESSAGE = "기다리는 편지가 없어요"


def _live_code(code: str) -> service.PickupCode:
    pickup_code = service.get_code(code)
    if pickup_code is None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=CODE_EXPIRED_MESSAGE)
    return pickup_code


@router.get("/{code}", response_model=PickupInfoResponse)
def get_pickup(code: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> PickupInfoResponse:
    pickup_code = _live_code(code)
    device = db.get(Device, pickup_code.device_id)
    return PickupInfoResponse(
        device_id=pickup_code.device_id,
        device_name=device.name if device is not None else pickup_code.device_id,
        waiting_count=delivery.count_unprinted_letters(db, pickup_code.device_id),
        expires_at=pickup_code.expires_at,
        is_member=is_device_member(db, pickup_code.device_id, user.id),
    )


@router.post("/{code}", response_model=PickupConfirmResponse)
async def confirm_pickup(
    code: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> PickupConfirmResponse:
    """등록한 사람이 [인쇄하기]를 눌렀다.

    확인이 실패하면(등록 안 한 사람, 우체통 꺼짐, 기다리는 편지 없음) 코드를 쓰지 않는다.
    등록한 가족이 이어서 같은 QR을 쓸 수 있게 하기 위해서다.
    """
    pickup_code = _live_code(code)
    device_id = pickup_code.device_id
    if not is_device_member(db, device_id, user.id):
        logger.info("user %s is not a member of pickup device %s", user.id, device_id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=NOT_MEMBER_MESSAGE)
    if not connection_manager.is_connected(device_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=DEVICE_OFFLINE_MESSAGE)
    if delivery.count_unprinted_letters(db, device_id) == 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=NO_WAITING_LETTERS_MESSAGE)
    if service.use_code(code) is None:
        # 확인하는 사이에 만료됐거나 다른 사람이 먼저 썼다.
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=CODE_EXPIRED_MESSAGE)

    await connection_manager.send_event(device_id, "pickup_ok", {"user_name": user.display_name})
    printing = await delivery.release_letters(db, device_id)
    logger.info("user %s picked up %d letters on device %s", user.id, printing, device_id)
    return PickupConfirmResponse(printing=printing)
