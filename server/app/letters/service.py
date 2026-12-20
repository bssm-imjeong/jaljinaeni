import logging

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.devices.model import Device, Resident
from app.devices.service import letter_destination_id
from app.letters.model import Letter
from app.letters.schemas import LetterCreate
from app.relationships.model import Relationship
from app.users.model import User

logger = logging.getLogger(__name__)


class DeviceNotFoundError(Exception):
    """우체통이 DB에 없다."""


class NoPairDeviceError(Exception):
    """내 우체통에 짝(상대 우체통)이 없어서 편지를 보낼 곳이 없다."""


class RelationshipNotFoundError(Exception):
    """받는 사람으로 고른 관계가 없거나, 내 관계가 아니거나, 다른 우체통의 관계다."""


def send_letter(db: Session, my_device: Device, user: User, letter_in: LetterCreate) -> Letter:
    """웹에서 쓴 편지를 내 우체통(my_device)의 짝, 곧 상대 우체통으로 보낸다.

    보낸 사람 이름은 닉네임(없으면 구글 이름)이다. 받는 사람(relationship_id)을 고르면 그 호칭을 편지에 복사해 둔다.

    QR로 등록한 우체통은 내 우체통이다. 편지는 거기서 나가서 상대 우체통에서 인쇄된다.
    시연 모드(PRINT_AT_SCANNED_MAILBOX)면 내 우체통에서 바로 인쇄된다.
    우체통이 있는지, 이 사용자가 등록했는지는 라우터에서 먼저 확인한다.
    """
    to_device_id = letter_destination_id(my_device)
    if to_device_id is None:
        raise NoPairDeviceError

    relationship = None
    if letter_in.relationship_id is not None:
        relationship = db.get(Relationship, letter_in.relationship_id)
        if relationship is None or relationship.user_id != user.id or relationship.device_id != my_device.id:
            raise RelationshipNotFoundError

    letter = Letter(
        from_device=my_device.id,
        to_device=to_device_id,
        from_user_id=user.id,
        type="text",
        sender_name=user.display_name,
        recipient_title=relationship.title_for_them if relationship else None,
        sender_title=relationship.title_for_me if relationship else None,
        content=letter_in.content,
    )
    db.add(letter)
    db.commit()
    # commit 뒤에 DB가 정한 id, created_at을 객체에 다시 읽어 온다.
    db.refresh(letter)
    return letter


class LetterNotFoundError(Exception):
    """편지가 DB에 없다."""


# 우체통 버튼 답장 코드 → 인쇄 문구 (docs/API.md 빠른 답장 문구)
QUICK_REPLY_TEXTS = {
    "thanks": "고마워",
    "love": "사랑해",
    "miss": "보고싶어",
}


def create_quick_reply(db: Session, from_device_id: str, reply: str, resident_id: int | None = None) -> Letter:
    """우체통 버튼 답장을 quick 편지로 저장한다. 짝(상대) 우체통으로 보내서 인쇄한다.

    상대 쪽 사람은 웹 편지함에서 받은 편지로 본다. 짝이 없으면 to_device는 비어 있다.
    보낸 사람 이름은 우체통 화면 "누가 보내세요?"에서 고른 어르신 이름(resident_id)이다.
    고르지 않았거나 이 우체통의 어르신이 아니면 우체통 이름을 넣는다 (docs/DB.md letters.sender_name).
    reply는 QUICK_REPLY_TEXTS에 있는 코드여야 한다. 확인은 부르는 쪽에서 한다.
    """
    from_device = db.get(Device, from_device_id)
    if from_device is None:
        raise DeviceNotFoundError

    sender_name = from_device.name
    if resident_id is not None:
        resident = db.get(Resident, resident_id)
        if resident is not None and resident.device_id == from_device.id:
            sender_name = resident.name
        else:
            # 다른 우체통의 어르신이면 그 값만 버린다 (docs/API.md).
            logger.warning("device %s sent resident %s of another device; ignored", from_device.id, resident_id)

    letter = Letter(
        from_device=from_device.id,
        to_device=from_device.pair_id,
        type="quick",
        sender_name=sender_name,
        content=QUICK_REPLY_TEXTS[reply],
    )
    db.add(letter)
    db.commit()
    db.refresh(letter)
    return letter


def list_letters(db: Session, device_id: str, limit: int, before: int | None) -> list[Letter]:
    """이 우체통으로 간 편지와 이 우체통에서 온 편지를 최신순으로 돌려준다.

    before가 있으면 그 편지 ID보다 오래된(ID가 작은) 편지만 돌려준다.
    웹에서 "더 보기"를 누를 때 마지막으로 받은 편지 ID를 넣으면 다음 묶음이 온다.
    """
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
