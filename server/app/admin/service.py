import logging
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.admin.model import DeviceError
from app.letters.model import Letter

logger = logging.getLogger(__name__)

# 오류 설명은 이 길이까지만 저장한다.
DETAIL_MAX_LENGTH = 1000
CODE_MAX_LENGTH = 30


def record_device_error(db: Session, device_id: str, data: dict[str, Any]) -> DeviceError:
    """우체통의 error 이벤트(gave_up=true)를 저장한다. 값이 이상해도 오류 기록은 남긴다."""
    code = data.get("code")
    code = code[:CODE_MAX_LENGTH] if isinstance(code, str) and code else "unknown"

    letter_id = data.get("letter_id")
    # 이 우체통이 받은 편지일 때만 연결한다. 없는 편지 ID면 외래 키 오류가 나므로 비운다.
    if not isinstance(letter_id, int) or isinstance(letter_id, bool):
        letter_id = None
    elif (letter := db.get(Letter, letter_id)) is None or letter.to_device != device_id:
        letter_id = None

    detail = data.get("detail")
    detail = detail[:DETAIL_MAX_LENGTH] if isinstance(detail, str) and detail else None

    attempts = data.get("attempts")
    attempts = attempts if isinstance(attempts, int) and not isinstance(attempts, bool) else None

    device_error = DeviceError(device_id=device_id, letter_id=letter_id, code=code, detail=detail, attempts=attempts)
    db.add(device_error)
    db.commit()
    db.refresh(device_error)
    return device_error


def list_device_errors(db: Session, limit: int) -> list[DeviceError]:
    statement = select(DeviceError).order_by(DeviceError.created_at.desc(), DeviceError.id.desc()).limit(limit)
    return list(db.scalars(statement))


def count_letter_writers(db: Session) -> tuple[int, int]:
    """웹에서 편지를 한 번이라도 보낸 계정 수와 그 편지 수. 버튼 답장(보낸 계정 없음)은 세지 않는다."""
    statement = select(func.count(func.distinct(Letter.from_user_id)), func.count(Letter.id)).where(
        Letter.from_user_id.is_not(None)
    )
    writers, letters = db.execute(statement).one()
    return writers, letters
