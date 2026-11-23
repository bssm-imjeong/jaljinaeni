from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.letters import delivery, service
from app.letters.model import Letter
from app.letters.schemas import LetterCreate, LetterListItem, LetterListResponse, LetterResponse

router = APIRouter(prefix="/api", tags=["letters"])


@router.post(
    "/devices/{device_id}/letters",
    response_model=LetterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="편지 보내기",
    responses={
        404: {"description": "우체통이 없음"},
        409: {"description": "짝 우체통이 없음"},
    },
)
def send_letter(
    device_id: str,
    letter_in: LetterCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> LetterResponse:
    """device_id 우체통에서 짝 우체통으로 편지를 보낸다."""
    try:
        letter = service.send_letter(db, device_id, letter_in)
    except service.DeviceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="우체통을 찾을 수 없어요.")
    except service.PairNotFoundError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="짝 우체통이 연결되지 않았어요.")

    # 응답을 보낸 뒤 받는 우체통에 new_letter를 보낸다.
    # 연결이 없으면 그냥 두고, 우체통이 다시 연결해 hello를 보낼 때 재전송된다 (delivery.py).
    background_tasks.add_task(delivery.deliver_letter, letter)
    return LetterResponse.model_validate(letter)


@router.get(
    "/devices/{device_id}/letters",
    response_model=LetterListResponse,
    summary="편지함 조회",
    responses={404: {"description": "우체통이 없음"}},
)
def list_letters(
    device_id: str,
    limit: int = Query(default=50, ge=1, le=100, description="최대 몇 통을 가져올지"),
    before: int | None = Query(default=None, ge=1, description="이 편지 ID보다 오래된 편지만"),
    db: Session = Depends(get_db),
) -> LetterListResponse:
    """device_id 우체통이 보내거나 받은 편지를 최신순으로 돌려준다."""
    try:
        letters = service.list_letters(db, device_id, limit, before)
    except service.DeviceNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="우체통을 찾을 수 없어요.")
    return LetterListResponse(letters=[to_list_item(letter, device_id) for letter in letters])


def to_list_item(letter: Letter, device_id: str) -> LetterListItem:
    """편지에 조회한 우체통 기준 direction(sent / received)을 붙인다."""
    letter_data = LetterResponse.model_validate(letter).model_dump()
    direction = "sent" if letter.from_device == device_id else "received"
    return LetterListItem(**letter_data, direction=direction)


@router.get(
    "/letters/{letter_id}",
    response_model=LetterResponse,
    summary="편지 상세",
    responses={404: {"description": "편지가 없음"}},
)
def get_letter(letter_id: int, db: Session = Depends(get_db)) -> LetterResponse:
    """편지 한 통과 상태(sent / printed / read)를 돌려준다."""
    try:
        letter = service.get_letter(db, letter_id)
    except service.LetterNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="편지를 찾을 수 없어요.")
    return LetterResponse.model_validate(letter)
