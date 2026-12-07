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
    # 내가 정한 닉네임. 편지에 보내는 사람 이름으로 찍힌다. 정하기 전에는 비어 있다.
    nickname: Mapped[str | None] = mapped_column(String(20), nullable=True)
    picture_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    last_login_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    @property
    def display_name(self) -> str:
        """편지와 화면에 쓰는 이름: 닉네임이 있으면 닉네임, 없으면 구글 이름"""
        return self.nickname or self.name
