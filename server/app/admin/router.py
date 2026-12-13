import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.admin import service
from app.admin.schemas import (
    DeviceErrorListResponse,
    DeviceErrorResponse,
    PrinterCommandRequest,
    PrinterCommandResponse,
    PrinterStatusResponse,
    SoundCommandRequest,
    SoundCommandResponse,
    SoundStatusResponse,
)
from app.core.config import settings
from app.core.database import get_db
from app.devices.connection_manager import connection_manager, printer_status, sound_status

router = APIRouter(prefix="/api/admin", tags=["admin"])


def require_admin_token(x_admin_token: str | None = Header(default=None)) -> None:
    """관리자 API는 X-Admin-Token 헤더가 .env의 ADMIN_TOKEN과 같아야 쓸 수 있다."""
    if not settings.ADMIN_TOKEN:
        # 토큰을 정하지 않았으면 아무도 못 보게 막는다.
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="관리자 토큰이 설정되지 않았어요.")
    if x_admin_token is None or not secrets.compare_digest(x_admin_token, settings.ADMIN_TOKEN):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="관리자 토큰이 맞지 않아요.")


@router.get(
    "/device-errors",
    response_model=DeviceErrorListResponse,
    summary="우체통 오류 목록 (관리자)",
    dependencies=[Depends(require_admin_token)],
    responses={401: {"description": "토큰이 없거나 틀림"}, 503: {"description": "ADMIN_TOKEN 미설정"}},
)
def list_device_errors(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> DeviceErrorListResponse:
    """우체통이 3번 다시 해도 안 돼서 포기한 오류를 최신순으로 돌려준다."""
    errors = service.list_device_errors(db, limit)
    return DeviceErrorListResponse(errors=[DeviceErrorResponse.model_validate(error) for error in errors])


@router.post(
    "/devices/{device_id}/sound",
    response_model=SoundCommandResponse,
    summary="스피커 소리 테스트 명령 보내기 (관리자)",
    dependencies=[Depends(require_admin_token)],
    responses={409: {"description": "우체통이 연결돼 있지 않음"}},
)
async def send_sound_command(device_id: str, request: SoundCommandRequest) -> SoundCommandResponse:
    """우체통에 sound_command 이벤트를 보낸다. 결과는 우체통이 sound_status로 알려 준다."""
    sent = await connection_manager.send_event(device_id, "sound_command", request.model_dump(exclude_none=True))
    if not sent:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="우체통이 서버에 연결돼 있지 않아요.")
    return SoundCommandResponse(sent=True)


@router.get(
    "/devices/{device_id}/sound",
    response_model=SoundStatusResponse,
    summary="스피커 소리 테스트 상태 (관리자)",
    dependencies=[Depends(require_admin_token)],
)
def get_sound_status(device_id: str) -> SoundStatusResponse:
    return SoundStatusResponse(
        connected=connection_manager.is_connected(device_id),
        status=sound_status.get(device_id),
    )


@router.post(
    "/devices/{device_id}/printer",
    response_model=PrinterCommandResponse,
    summary="프린터 설정 바꾸기 (관리자)",
    dependencies=[Depends(require_admin_token)],
    responses={409: {"description": "우체통이 연결돼 있지 않음"}, 422: {"description": "host·queue 형식이 틀림"}},
)
async def send_printer_command(device_id: str, request: PrinterCommandRequest) -> PrinterCommandResponse:
    """우체통에 printer_command 이벤트를 보낸다. 서버는 저장하지 않는다. 결과는 우체통이 printer_status로 알려 준다."""
    sent = await connection_manager.send_event(device_id, "printer_command", request.model_dump(exclude_none=True))
    if not sent:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="우체통이 서버에 연결돼 있지 않아요.")
    return PrinterCommandResponse(sent=True)


@router.get(
    "/devices/{device_id}/printer",
    response_model=PrinterStatusResponse,
    summary="프린터 설정 상태 (관리자)",
    dependencies=[Depends(require_admin_token)],
)
def get_printer_status(device_id: str) -> PrinterStatusResponse:
    return PrinterStatusResponse(
        connected=connection_manager.is_connected(device_id),
        status=printer_status.get(device_id),
    )
