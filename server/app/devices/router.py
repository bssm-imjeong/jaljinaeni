from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.alerts import service as alert_service
from app.auth.dependencies import get_current_user, require_device_member
from app.core.database import get_db
from app.devices import service
from app.devices.schemas import (
    DeviceAlertResponse,
    DeviceJoinRequest,
    DeviceJoinResponse,
    DeviceResponse,
    PairDeviceResponse,
    ResidentResponse,
)
from app.users.model import User

router = APIRouter(prefix="/api", tags=["devices"])


@router.post(
    "/devices/join",
    response_model=DeviceJoinResponse,
    summary="우체통 등록",
    responses={401: {"description": "로그인 안 함"}, 404: {"description": "등록 코드가 틀림"}},
)
def join_device(
    request: DeviceJoinRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeviceJoinResponse:
    """우체통 QR의 등록 코드로 그 우체통의 가족이 된다. 이미 등록했으면 그대로 성공한다."""
    device = service.join_device(db, request.code, user.id)
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="등록 코드가 맞지 않아요.")
    return DeviceJoinResponse(id=device.id, name=device.name)


@router.get(
    "/devices/{device_id}",
    response_model=DeviceResponse,
    summary="우체통 정보와 상태",
    responses={
        401: {"description": "로그인 안 함"},
        403: {"description": "이 우체통에 등록한 가족이 아님"},
        404: {"description": "우체통이 없음"},
    },
)
def get_device(
    device_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DeviceResponse:
    """우체통과 짝 우체통의 연결 상태, 아직 해결되지 않은 안부 알림을 돌려준다.

    웹의 편지 쓰기 화면과 상태 화면이 쓴다.
    """
    device = require_device_member(db, device_id, user)

    pair = service.get_device(db, device.pair_id) if device.pair_id else None
    pair_response = None
    if pair is not None:
        pair_response = PairDeviceResponse(
            id=pair.id,
            name=pair.name,
            online=service.is_online(pair),
            last_seen=pair.last_seen,
            last_activity_at=service.get_last_activity_at(db, pair.id),
        )

    return DeviceResponse(
        id=device.id,
        name=device.name,
        residents=[ResidentResponse.model_validate(r) for r in service.list_residents(db, device.id)],
        pair=pair_response,
        online=service.is_online(device),
        last_seen=device.last_seen,
        alerts=[
            DeviceAlertResponse(
                id=alert.id,
                type=alert.type,
                letter_id=alert.letter_id,
                message=alert_service.alert_message(db, alert),
                sent_at=alert.sent_at,
            )
            for alert in alert_service.list_open_alerts(db, device.id)
        ],
    )
