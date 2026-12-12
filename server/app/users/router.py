from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.router import to_me_response
from app.auth.schemas import MeResponse
from app.core.database import get_db
from app.users import service
from app.users.model import User
from app.users.schemas import NicknameUpdate
from app.voices import service as voice_service

router = APIRouter(prefix="/api/users", tags=["users"])


@router.patch(
    "/me",
    response_model=MeResponse,
    summary="내 닉네임 정하기",
    responses={401: {"description": "로그인 안 함"}, 422: {"description": "닉네임이 비었거나 너무 김"}},
)
def update_me(
    request: NicknameUpdate,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MeResponse:
    """닉네임을 정하거나 바꾼다. 이후 보내는 편지에 이 이름이 찍힌다. 이미 보낸 편지는 그대로다."""
    service.update_nickname(db, user, request.nickname)
    # 바뀐 이름으로 편지 도착 안내음을 새로 만든다 (app/voices/service.py)
    if voice_service.mark_queued(user):
        db.commit()
        background_tasks.add_task(voice_service.generate_sender_voice, user.id)
    return to_me_response(db, user)
