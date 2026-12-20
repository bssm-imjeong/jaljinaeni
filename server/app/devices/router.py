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
    LetterDestinationResponse,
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
    """내 우체통과 짝(상대) 우체통의 연결 상태, 아직 해결되지 않은 알림을 돌려준다.

    웹의 편지 쓰기, 편지함, 상대, 내 우체통 화면이 쓴다.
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
            alerts=open_alert_responses(db, pair.id),
        )

    destination_id = service.letter_destination_id(device)
    destination = service.get_device(db, destination_id) if destination_id else None
    destination_response = None
    if destination is not None:
        destination_response = LetterDestinationResponse(
            id=destination.id,
            name=destination.name,
            online=service.is_online(destination),
        )

    return DeviceResponse(
        id=device.id,
        name=device.name,
        residents=[ResidentResponse.model_validate(r) for r in service.list_residents(db, device.id)],
        pair=pair_response,
        letter_destination=destination_response,
        online=service.is_online(device),
        last_seen=device.last_seen,
        alerts=open_alert_responses(db, device.id),
    )


def open_alert_responses(db: Session, device_id: str) -> list[DeviceAlertResponse]:
    """우체통에 붙은, 아직 해결되지 않은 알림을 화면 문구와 함께 돌려준다."""
    return [
        DeviceAlertResponse(
            id=alert.id,
            type=alert.type,
            letter_id=alert.letter_id,
            message=alert_service.alert_message(db, alert),
            sent_at=alert.sent_at,
        )
        for alert in alert_service.list_open_alerts(db, device_id)
    ]
