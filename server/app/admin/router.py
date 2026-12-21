import logging
from uuid import uuid4

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.admin import service, token_store
from app.admin.schemas import (
    AdminMeResponse,
    AdminTokenChangeRequest,
    DemoMode,
    DeviceErrorListResponse,
    DeviceErrorResponse,
    LetterStatsResponse,
    PrinterProblemListResponse,
    PrinterProblemResponse,
    PrintLayoutCommandRequest,
    PrinterCommandRequest,
    PrinterCommandResponse,
    PrinterStatusResponse,
    SelfTestStartResponse,
    SelfTestStatusResponse,
    SoundCommandRequest,
    SoundCommandResponse,
    SoundStatusResponse,
)
from app.auth.session import SESSION_COOKIE_NAME, read_session_user_id
from app.core.config import settings
from app.core.database import get_db
from app.users.model import User
from app.devices import demo_mode, printer_health
from app.print_host import service as print_host_service
from app.devices.connection_manager import connection_manager, printer_status, self_test_status, sound_status

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _google_admin_email(session_token: str | None, db: Session) -> str | None:
    """구글로 로그인한 사용자 이메일이 ADMIN_EMAILS에 있으면 그 이메일, 아니면 None."""
    allowed = settings.admin_emails
    if not allowed:
        return None
    user_id = read_session_user_id(session_token)
    user = db.get(User, user_id) if user_id is not None else None
    if user is None or user.email.strip().lower() not in allowed:
        return None
    return user.email


def require_admin(
    x_admin_token: str | None = Header(default=None),
    session_token: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    db: Session = Depends(get_db),
) -> AdminMeResponse:
    """관리자 API는 ADMIN_EMAILS 구글 계정으로 로그인했거나, X-Admin-Token이 맞아야 쓸 수 있다.

    토큰은 구글 로그인이 안 될 때 쓰는 비상용이다. 토큰을 보냈으면 토큰을 먼저 본다.
    """
    if not x_admin_token:
        email = _google_admin_email(session_token, db)
        if email is not None:
            return AdminMeResponse(via="google", email=email)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="관리자로 로그인해 주세요.")
    require_admin_token(x_admin_token)
    return AdminMeResponse(via="token", email=None)


def require_admin_token(x_admin_token: str | None) -> None:
    """X-Admin-Token이 지금 관리자 토큰과 같아야 한다.

    관리자 화면에서 바꾼 토큰(ADMIN_TOKEN_FILE)이 있으면 그것을, 없으면 .env의 ADMIN_TOKEN을 쓴다.
    """
    try:
        configured = token_store.is_configured()
    except (OSError, ValueError):
        logger.exception("관리자 토큰 파일을 읽지 못했어요.")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="관리자 토큰 파일을 읽지 못했어요.")
    if not configured:
        # 토큰을 정하지 않았으면 아무도 못 보게 막는다.
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="관리자 토큰이 설정되지 않았어요.")
    if not token_store.verify(x_admin_token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="관리자 토큰이 맞지 않아요.")


@router.get(
    "/me",
    response_model=AdminMeResponse,
    summary="관리자로 들어와 있는지 (관리자)",
    responses={401: {"description": "구글 관리자 로그인도, 맞는 토큰도 없음"}, 503: {"description": "토큰을 보냈는데 서버에 토큰이 없음"}},
)
def get_admin_me(admin: AdminMeResponse = Depends(require_admin)) -> AdminMeResponse:
    return admin


@router.put(
    "/token",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="관리자 토큰 바꾸기 (관리자)",
    dependencies=[Depends(require_admin)],
    responses={401: {"description": "관리자 아님"}, 503: {"description": "관리자 토큰 미설정"}},
)
def change_admin_token(request: AdminTokenChangeRequest) -> Response:
    """관리자(지금 토큰 또는 구글 관리자 로그인)를 확인한 뒤 새 토큰으로 바꾼다. 이전 토큰은 바로 못 쓴다.

    토큰을 잊었으면 구글 관리자 로그인으로 새로 정하면 된다.
    """
    try:
        token_store.change(request.new_token)
    except OSError:
        logger.exception("관리자 토큰을 저장하지 못했어요.")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="새 토큰을 저장하지 못했어요.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/demo-mode",
    response_model=DemoMode,
    summary="시연 모드 상태 (관리자)",
    dependencies=[Depends(require_admin)],
    responses={401: {"description": "관리자 아님"}},
)
def get_demo_mode() -> DemoMode:
    return DemoMode(enabled=demo_mode.is_enabled())


@router.put(
    "/demo-mode",
    response_model=DemoMode,
    summary="시연 모드 켜고 끄기 (관리자)",
    dependencies=[Depends(require_admin)],
    responses={401: {"description": "관리자 아님"}},
)
def change_demo_mode(request: DemoMode) -> DemoMode:
    """다음 편지부터 바로 적용된다. 서버를 다시 켜도 남는다."""
    try:
        demo_mode.set_enabled(request.enabled)
    except OSError:
        logger.exception("시연 모드를 저장하지 못했어요.")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="시연 모드를 저장하지 못했어요.")
    return DemoMode(enabled=demo_mode.is_enabled())


@router.get(
    "/device-errors",
    response_model=DeviceErrorListResponse,
    summary="우체통 오류 목록 (관리자)",
    dependencies=[Depends(require_admin)],
    responses={401: {"description": "토큰이 없거나 틀림"}, 503: {"description": "ADMIN_TOKEN 미설정"}},
)
def list_device_errors(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> DeviceErrorListResponse:
    """우체통이 3번 다시 해도 안 돼서 포기한 오류를 최신순으로 돌려준다."""
    errors = service.list_device_errors(db, limit)
    return DeviceErrorListResponse(errors=[DeviceErrorResponse.model_validate(error) for error in errors])


@router.get(
    "/letter-stats",
    response_model=LetterStatsResponse,
    summary="편지를 쓴 계정 수 (관리자)",
    dependencies=[Depends(require_admin)],
    responses={401: {"description": "관리자 아님"}},
)
def get_letter_stats(db: Session = Depends(get_db)) -> LetterStatsResponse:
    """웹에서 편지를 한 번이라도 보낸 계정 수. 버튼 답장은 세지 않는다."""
    writers, letters = service.count_letter_writers(db)
    return LetterStatsResponse(writers=writers, letters=letters)


@router.post(
    "/devices/{device_id}/sound",
    response_model=SoundCommandResponse,
    summary="스피커 소리 테스트 명령 보내기 (관리자)",
    dependencies=[Depends(require_admin)],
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
    dependencies=[Depends(require_admin)],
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
    dependencies=[Depends(require_admin)],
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
    dependencies=[Depends(require_admin)],
)
def get_printer_status(device_id: str) -> PrinterStatusResponse:
    return PrinterStatusResponse(
        connected=connection_manager.is_connected(device_id),
        status=printer_status.get(device_id),
    )


@router.post(
    "/devices/{device_id}/print-layout",
    response_model=PrinterCommandResponse,
    summary="인쇄 크기 바꾸기 (관리자)",
    dependencies=[Depends(require_admin)],
    responses={409: {"description": "우체통이 연결돼 있지 않음"}, 422: {"description": "layout이 receipt·a4가 아님"}},
)
async def send_print_layout_command(device_id: str, request: PrintLayoutCommandRequest) -> PrinterCommandResponse:
    """우체통에 print_layout_command 이벤트를 보낸다. 결과는 우체통이 printer_status(layout)로 알려 준다."""
    sent = await connection_manager.send_event(
        device_id, "print_layout_command", request.model_dump(exclude_none=True)
    )
    if not sent:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="우체통이 서버에 연결돼 있지 않아요.")
    return PrinterCommandResponse(sent=True)


@router.post(
    "/devices/{device_id}/self-test",
    response_model=SelfTestStartResponse,
    summary="우체통 테스트 시작 (관리자)",
    dependencies=[Depends(require_admin)],
    responses={409: {"description": "우체통이 연결돼 있지 않음"}},
)
async def start_self_test(device_id: str) -> SelfTestStartResponse:
    """우체통에 self_test_command를 보낸다. 우체통이 화면·프린터·소리 등을 시험하고 self_test_status로 알려 준다."""
    test_id = uuid4().hex
    sent = await connection_manager.send_event(device_id, "self_test_command", {"test_id": test_id})
    if not sent:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="우체통이 서버에 연결돼 있지 않아요.")
    return SelfTestStartResponse(test_id=test_id)


@router.get(
    "/devices/{device_id}/self-test",
    response_model=SelfTestStatusResponse,
    summary="우체통 테스트 결과 (관리자)",
    dependencies=[Depends(require_admin)],
)
def get_self_test_status(device_id: str) -> SelfTestStatusResponse:
    return SelfTestStatusResponse(
        connected=connection_manager.is_connected(device_id),
        status=self_test_status.get(device_id),
    )


@router.get(
    "/printer-problems",
    response_model=PrinterProblemListResponse,
    summary="지금 안 되는 우체통 프린터 (관리자)",
    dependencies=[Depends(require_admin)],
)
def list_printer_problems() -> PrinterProblemListResponse:
    """맥 공유 프린터에 안 닿거나 설정이 실패한 우체통. 오래된 순서."""
    return PrinterProblemListResponse(
        problems=[
            PrinterProblemResponse(
                device_id=problem.device_id, since=problem.since, host=problem.host, error=problem.error
            )
            for problem in printer_health.list_problems()
        ]
    )


@router.get(
    "/print-host",
    summary="맥이 마지막으로 알려 준 프린터 주소 (관리자)",
    dependencies=[Depends(require_admin)],
)
def get_print_host() -> dict[str, object]:
    """`{"host", "queue", "reported_at"}` 또는 아직 없으면 `{"host": null}`"""
    reported = print_host_service.current()
    if reported is None:
        return {"host": None, "queue": None, "reported_at": None}
    return {"host": reported.host, "queue": reported.queue, "reported_at": reported.reported_at}
