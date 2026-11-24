from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.devices import service
from app.devices.schemas import DeviceResponse, PairDeviceResponse

router = APIRouter(prefix="/api", tags=["devices"])


@router.get(
    "/devices/{device_id}",
    response_model=DeviceResponse,
    summary="우체통 상태",
    responses={404: {"description": "우체통이 없음"}},
)
def get_device(device_id: str, db: Session = Depends(get_db)) -> DeviceResponse:
    """우체통과 짝 우체통의 연결 상태를 돌려준다. 웹의 편지 쓰기 화면과 상태 화면이 쓴다."""
    device = service.get_device(db, device_id)
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="우체통을 찾을 수 없어요.")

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
        pair=pair_response,
        online=service.is_online(device),
        last_seen=device.last_seen,
        # 안부 알림(F6)은 아직 만들지 않았다. 웹이 같은 모양을 쓸 수 있게 빈 목록을 준다.
        alerts=[],
    )
