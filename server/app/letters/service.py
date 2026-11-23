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
