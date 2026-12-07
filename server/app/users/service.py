from sqlalchemy.orm import Session

from app.users.model import User


def update_nickname(db: Session, user: User, nickname: str) -> User:
    user.nickname = nickname
    db.commit()
    db.refresh(user)
    return user
