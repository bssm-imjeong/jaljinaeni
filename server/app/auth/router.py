from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.auth import google, service
from app.auth.dependencies import get_current_user
from app.auth.schemas import GoogleLoginRequest, MeResponse, MyDeviceResponse, UserResponse
from app.auth.session import SessionNotConfiguredError, clear_session_cookie, set_session_cookie
from app.core.database import get_db
from app.users.model import User
from app.voices import service as voice_service

router = APIRouter(prefix="/api/auth", tags=["auth"])


def to_me_response(db: Session, user: User) -> MeResponse:
    return MeResponse(
        user=UserResponse(
            id=user.id, email=user.email, name=user.name, nickname=user.nickname, picture_url=user.picture_url
        ),
        devices=[
            MyDeviceResponse(id=device.id, name=device.name)
            for device in service.list_user_devices(db, user.id)
        ],
    )


@router.post(
    "/google",
    response_model=MeResponse,
    summary="구글 로그인",
    responses={401: {"description": "구글 토큰이 틀림"}, 503: {"description": "GOOGLE_CLIENT_ID 또는 SESSION_SECRET 미설정"}},
)
def login_with_google(
    request: GoogleLoginRequest,
    response: Response,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> MeResponse:
    """구글 ID 토큰을 검증하고 세션 쿠키를 발급한다. 처음 로그인한 계정이면 사용자를 만든다."""
    try:
        profile = google.verify_google_credential(request.credential)
    except google.GoogleNotConfiguredError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="구글 로그인이 설정되지 않았어요.")
    except google.InvalidGoogleTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="구글 로그인을 확인하지 못했어요.")

    user = service.login_with_google(db, profile)
    # 처음 가입했거나 이름이 바뀌었으면 편지 도착 안내음을 만든다 (app/voices/service.py)
    if voice_service.mark_queued(user):
        db.commit()
        background_tasks.add_task(voice_service.generate_sender_voice, user.id)
    try:
        set_session_cookie(response, user.id)
    except SessionNotConfiguredError:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="로그인 설정이 되지 않았어요.")
    return to_me_response(db, user)


@router.get(
    "/me",
    response_model=MeResponse,
    summary="내 정보와 등록한 우체통",
    responses={401: {"description": "로그인 안 함"}},
)
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> MeResponse:
    return to_me_response(db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="로그아웃")
def logout(response: Response) -> None:
    """세션 쿠키를 지운다. 로그인하지 않았어도 204를 돌려준다."""
    clear_session_cookie(response)
