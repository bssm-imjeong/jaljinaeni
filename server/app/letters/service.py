from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.devices.model import Device
from app.letters.model import Letter
from app.letters.schemas import LetterCreate


class DeviceNotFoundError(Exception):
    """보내는 우체통이 DB에 없다."""


class PairNotFoundError(Exception):
    """보내는 우체통에 짝 우체통이 없다."""


def send_letter(db: Session, from_device_id: str, letter_in: LetterCreate) -> Letter:
    """웹에서 쓴 편지를 저장한다. 받는 우체통은 보내는 우체통의 짝(pair_id)이다."""
    from_device = db.get(Device, from_device_id)
    if from_device is None:
        raise DeviceNotFoundError
    if from_device.pair_id is None:
        raise PairNotFoundError

    letter = Letter(
        from_device=from_device.id,
        to_device=from_device.pair_id,
        type="text",
        sender_name=letter_in.sender_name,
        content=letter_in.content,
    )
    db.add(letter)
    db.commit()
    # commit 뒤에 DB가 정한 id, created_at을 객체에 다시 읽어 온다.
    db.refresh(letter)
    return letter


class LetterNotFoundError(Exception):
    """편지가 DB에 없다."""


def list_letters(db: Session, device_id: str, limit: int, before: int | None) -> list[Letter]:
    """이 우체통이 보내거나 받은 편지를 최신순으로 돌려준다.

    before가 있으면 그 편지 ID보다 오래된(ID가 작은) 편지만 돌려준다.
    웹에서 "더 보기"를 누를 때 마지막으로 받은 편지 ID를 넣으면 다음 묶음이 온다.
    """
    if db.get(Device, device_id) is None:
        raise DeviceNotFoundError

    statement = select(Letter).where(or_(Letter.from_device == device_id, Letter.to_device == device_id))
    if before is not None:
        statement = statement.where(Letter.id < before)
    # ID는 저장한 순서대로 커지므로 ID 역순이 곧 최신순이다. before 기준과도 맞는다.
    statement = statement.order_by(Letter.id.desc()).limit(limit)
    return list(db.scalars(statement))


def get_letter(db: Session, letter_id: int) -> Letter:
    letter = db.get(Letter, letter_id)
    if letter is None:
        raise LetterNotFoundError
    return letter
