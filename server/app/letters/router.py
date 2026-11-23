from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.letters import delivery, service
from app.letters.schemas import LetterCreate, LetterResponse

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
