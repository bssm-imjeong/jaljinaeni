from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.relationships.model import Relationship
from app.relationships.schemas import RelationshipCreate
from app.users.model import User


class RelationshipNotFoundError(Exception):
    """관계가 없거나 내 관계가 아니다."""


class DuplicateTitleError(Exception):
    """이 우체통에 같은 호칭(title_for_them)의 관계가 이미 있다."""


def list_relationships(db: Session, user: User, device_id: str) -> list[Relationship]:
    statement = (
        select(Relationship)
        .where(Relationship.user_id == user.id, Relationship.device_id == device_id)
        .order_by(Relationship.id)
    )
    return list(db.scalars(statement))


def create_relationship(db: Session, user: User, device_id: str, request: RelationshipCreate) -> Relationship:
    relationship = Relationship(
        user_id=user.id,
        device_id=device_id,
        title_for_them=request.title_for_them,
        title_for_me=request.title_for_me,
    )
    db.add(relationship)
    _commit_or_duplicate(db)
    db.refresh(relationship)
    return relationship


def get_my_relationship(db: Session, user: User, relationship_id: int) -> Relationship:
    """내 관계면 돌려준다. 남의 관계는 있는지조차 알리지 않으려고 없는 것과 똑같이 다룬다."""
    relationship = db.get(Relationship, relationship_id)
    if relationship is None or relationship.user_id != user.id:
        raise RelationshipNotFoundError
    return relationship


def update_relationship(db: Session, relationship: Relationship, request: RelationshipCreate) -> Relationship:
    relationship.title_for_them = request.title_for_them
    relationship.title_for_me = request.title_for_me
    _commit_or_duplicate(db)
    db.refresh(relationship)
    return relationship


def delete_relationship(db: Session, relationship: Relationship) -> None:
    """관계를 지운다. 이미 보낸 편지는 호칭을 따로 저장해 두어서 그대로 남는다."""
    db.delete(relationship)
    db.commit()


def _commit_or_duplicate(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise DuplicateTitleError from error
