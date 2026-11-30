from datetime import datetime

from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, UTCDateTime, utc_now


class User(Base):
    """구글로 로그인한 가족 (docs/DB.md users). 회원가입 화면 없이 첫 로그인 때 만든다."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 구글 계정의 고유 ID(sub). 이메일은 바뀔 수 있어서 이 값으로 사람을 찾는다.
    google_sub: Mapped[str] = mapped_column(String(255), unique=True)
    email: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(50))
    picture_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    last_login_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
