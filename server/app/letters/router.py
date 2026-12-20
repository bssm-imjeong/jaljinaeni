from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth import service as auth_service
from app.auth.dependencies import get_current_user, require_device_member
from app.core.config import settings
from app.core.database import get_db
from app.letters import delivery, service
from app.letters.model import Letter
from app.letters.schemas import LetterCreate, LetterListItem, LetterListResponse, LetterResponse
from app.users.model import User

router = APIRouter(prefix="/api", tags=["letters"])

# 로그인과 우체통 가족 확인 (docs/API.md 권한)
MEMBER_ONLY_RESPONSES = {
    401: {"description": "로그인 안 함"},
    403: {"description": "이 우체통에 등록한 가족이 아님"},
}


@router.post(
    "/devices/{device_id}/letters",
    response_model=LetterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="편지 보내기",
    responses={
        **MEMBER_ONLY_RESPONSES,
        404: {"description": "우체통이 없음"},
        409: {"description": "내 우체통에 연결된 상대 우체통이 없음"},
        422: {"description": "내용이 잘못됐거나, 받는 사람(relationship_id)이 내 관계가 아님"},
    },
)
def send_letter(
    device_id: str,
    letter_in: LetterCreate,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LetterResponse:
    """내 우체통(device_id)의 짝, 곧 상대 우체통으로 편지를 보낸다. 보낸 사람 이름은 닉네임이다."""
    my_device = require_device_member(db, device_id, user)
    try:
        letter = service.send_letter(db, my_device, user, letter_in)
    except service.NoPairDeviceError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="연결된 상대 우체통이 없어요.")
    except service.RelationshipNotFoundError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="받는 사람을 찾을 수 없어요.")

    # 응답을 보낸 뒤 우체통에 new_letter를 보낸다.
    # 연결이 없으면 그냥 두고, 우체통이 다시 연결해 hello를 보낼 때 재전송된다 (delivery.py).
    background_tasks.add_task(delivery.deliver_letter, letter)
    return LetterResponse.model_validate(letter)


@router.get(
    "/devices/{device_id}/letters",
    response_model=LetterListResponse,
    summary="편지함 조회",
    responses={**MEMBER_ONLY_RESPONSES, 404: {"description": "우체통이 없음"}},
)
def list_letters(
    device_id: str,
    limit: int = Query(default=50, ge=1, le=100, description="최대 몇 통을 가져올지"),
    before: int | None = Query(default=None, ge=1, description="이 편지 ID보다 오래된 편지만"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LetterListResponse:
    """내 우체통(device_id)에서 나간 편지와 내 우체통으로 온 편지를 최신순으로 돌려준다."""
    require_device_member(db, device_id, user)
    letters = service.list_letters(db, device_id, limit, before)
    return LetterListResponse(letters=[to_list_item(letter, device_id) for letter in letters])


def to_list_item(letter: Letter, device_id: str) -> LetterListItem:
    """내 우체통 기준 direction을 붙인다. 내 우체통에서 나간 편지는 sent, 내 우체통으로 온 편지는 received."""
    letter_data = LetterResponse.model_validate(letter).model_dump()
    direction = "sent" if letter.from_device == device_id else "received"
    # 시연 모드에서는 편지를 쓴 사람과 버튼을 누른 우체통이 같은 우체통이라, 버튼 답장을 받은 편지로 보여준다.
    if settings.PRINT_AT_SCANNED_MAILBOX and letter.type == "quick":
        direction = "received"
    return LetterListItem(**letter_data, direction=direction)


@router.get(
    "/letters/{letter_id}",
    response_model=LetterResponse,
    summary="편지 상세",
    responses={**MEMBER_ONLY_RESPONSES, 404: {"description": "편지가 없음"}},
)
def get_letter(
    letter_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LetterResponse:
    """편지 한 통과 상태(sent / printed / read)를 돌려준다. 편지가 오간 우체통의 가족만 볼 수 있다."""
    try:
        letter = service.get_letter(db, letter_id)
    except service.LetterNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="편지를 찾을 수 없어요.")

    letter_devices = {letter.from_device, letter.to_device} - {None}
    if not any(auth_service.is_device_member(db, device_id, user.id) for device_id in letter_devices):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="이 편지를 볼 수 없어요.")
    return LetterResponse.model_validate(letter)
