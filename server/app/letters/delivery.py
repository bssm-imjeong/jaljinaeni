"""편지를 우체통으로 보내고(new_letter), 인쇄 완료(printed)와 읽음(read)을 기록한다.

- 편지가 저장되면 `deliver_letter`로 바로 보낸다. 연결이 없으면 그냥 두고,
- 우체통이 다시 붙어 `hello`를 보내면 `resend_unprinted_letters`로 안 인쇄된 편지를 오래된 순서로 다시 보낸다.
- 우체통은 인쇄가 끝나면 `printed`를 보내고, 그때 `printed_at`을 채운다.
  `printed_at`이 비어 있는 동안은 재연결 때마다 다시 보내진다.
- 어르신이 종이를 꺼내거나(센서) 버튼을 누르면 우체통이 `read`를 보내고,
  `mark_received_letters_read`로 인쇄됐지만 안 읽은 편지를 모두 읽음으로 바꾼다.

공공장소 우체통(PICKUP_DEVICES, docs/SPEC.md F11)은 편지 내용을 바로 보내지 않는다.
`letters_waiting { count }`만 보내고, 등록한 사람이 받기 QR로 확인하면 `release_letters`로 보낸다.
"""

import logging
from datetime import timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, utc_now
from app.devices.connection_manager import connection_manager
from app.letters.model import Letter
from app.pickup.service import is_pickup_device
from app.voices.service import sender_voice_url

logger = logging.getLogger(__name__)


def to_new_letter_data(letter: Letter) -> dict[str, Any]:
    """new_letter 이벤트 data (docs/API.md). 보낸 사람 이름 안내음이 있으면 sender_voice_url을 넣는다."""
    data: dict[str, Any] = {
        "id": letter.id,
        "type": letter.type,
        "sender_name": letter.sender_name,
        "recipient_title": letter.recipient_title,
        "sender_title": letter.sender_title,
        "content": letter.content,
        "created_at": letter.created_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    voice_url = sender_voice_url(letter.from_user, letter.sender_name)
    if voice_url:
        data["sender_voice_url"] = voice_url
    return data


async def deliver_letter(letter: Letter) -> bool:
    """편지가 저장됐을 때 받는 우체통에 알린다. 보냈으면 True.

    보통 우체통은 new_letter(내용)를 보내고, 공공장소 우체통은 기다리는 편지 수(letters_waiting)만 보낸다.
    """
    if letter.to_device is None:
        return False
    if is_pickup_device(letter.to_device):
        return await notify_waiting(letter.to_device)
    return await send_letter_to_device(letter)


async def send_letter_to_device(letter: Letter) -> bool:
    """인쇄 모드와 상관없이 new_letter를 보낸다. 보냈으면 True."""
    if letter.to_device is None:
        return False
    sent = await connection_manager.send_event(letter.to_device, "new_letter", to_new_letter_data(letter))
    # 편지 본문은 로그에 남기지 않는다 (docs/SPEC.md 8장).
    if sent:
        logger.info("sent letter %s to device %s", letter.id, letter.to_device)
    else:
        logger.info("device %s offline; letter %s waits for reconnect", letter.to_device, letter.id)
    return sent


def count_unprinted_letters(db: Session, device_id: str) -> int:
    return len(find_unprinted_letters(db, device_id))


async def notify_waiting(device_id: str) -> bool:
    """공공장소 우체통에 안 인쇄된 편지 수(letters_waiting)를 보낸다. 내용과 보낸 사람은 보내지 않는다."""
    with SessionLocal() as db:
        count = count_unprinted_letters(db, device_id)
    sent = await connection_manager.send_event(device_id, "letters_waiting", {"count": count})
    if sent:
        logger.info("device %s has %d letters waiting for pickup", device_id, count)
    return sent


async def release_letters(db: Session, device_id: str) -> int:
    """받기 QR로 본인 확인이 끝나면 안 인쇄된 편지를 오래된 순서로 new_letter로 보낸다. 보낸 개수를 돌려준다."""
    sent_count = 0
    for letter in find_unprinted_letters(db, device_id):
        if not await send_letter_to_device(letter):
            break  # 끊기면 나머지는 그대로 기다린다.
        sent_count += 1
    return sent_count


def find_unprinted_letters(db: Session, device_id: str) -> list[Letter]:
    statement = (
        select(Letter)
        .where(Letter.to_device == device_id, Letter.printed_at.is_(None))
        .order_by(Letter.created_at, Letter.id)
    )
    return list(db.scalars(statement))


async def resend_unprinted_letters(db: Session, device_id: str) -> int:
    """hello 때 안 인쇄된 편지를 오래된 순서로 보낸다. 보낸 개수를 돌려준다.

    공공장소 우체통이면 내용 대신 기다리는 편지 수만 보내고 0을 돌려준다.
    """
    if is_pickup_device(device_id):
        await notify_waiting(device_id)
        return 0
    sent_count = 0
    for letter in find_unprinted_letters(db, device_id):
        if not await send_letter_to_device(letter):
            break  # 보내다 연결이 끊기면 나머지는 다음 hello 때 보낸다.
        sent_count += 1
    return sent_count


def mark_printed(db: Session, device_id: str, letter_id: int) -> bool:
    """이 우체통이 받은 편지면 printed_at을 채운다. 이미 채워져 있으면 그대로 둔다."""
    letter = db.get(Letter, letter_id)
    if letter is None or letter.to_device != device_id:
        logger.warning("device %s reported printed for unknown letter %s", device_id, letter_id)
        return False
    if letter.printed_at is None:
        letter.printed_at = utc_now()
        db.commit()
        logger.info("letter %s printed on device %s", letter_id, device_id)
    return True


def mark_received_letters_read(db: Session, device_id: str) -> list[Letter]:
    """이 우체통이 받은 편지 중 인쇄됐고 아직 안 읽은 편지를 모두 읽음으로 바꾼다.

    우체통은 어떤 편지를 읽었는지 모르고 "종이를 꺼냈다"만 알기 때문에 한 통씩이 아니라 한꺼번에 처리한다.
    아직 인쇄되지 않은 편지는 종이로 나온 적이 없으므로 건드리지 않는다.
    빠른 답장(quick_reply)을 받을 때도 같은 읽음 처리를 한다 (docs/API.md).
    읽음으로 바꾼 편지 목록을 돌려준다. 없으면 빈 목록이다.
    """
    statement = select(Letter).where(
        Letter.to_device == device_id,
        Letter.printed_at.is_not(None),
        Letter.read_at.is_(None),
    )
    letters = list(db.scalars(statement))
    if not letters:
        return []

    read_at = utc_now()
    for letter in letters:
        letter.read_at = read_at
    db.commit()
    logger.info("marked %d letters read on device %s", len(letters), device_id)
    return letters
