from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, UTCDateTime, utc_now

if TYPE_CHECKING:
    from app.users.model import User


class Letter(Base):
    """웹 편지(text)와 버튼 답장(quick)을 모두 저장한다 (docs/DB.md letters)."""

    __tablename__ = "letters"
    __table_args__ = (
        Index("ix_letters_to_device_printed_at", "to_device", "printed_at"),
        Index("ix_letters_to_device_read_at", "to_device", "read_at"),
        Index("ix_letters_created_at", "created_at"),
        Index("ix_letters_from_user_id", "from_user_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 편지가 나간 우체통. 웹 편지는 보낸 사람이 등록한 내 우체통, 버튼 답장은 버튼을 누른 우체통이다.
    from_device: Mapped[str | None] = mapped_column(ForeignKey("devices.id"), nullable=True)
    # 편지가 인쇄되는 우체통 (보낸 우체통의 짝). 짝이 없을 때 버튼 답장은 비어 있다.
    to_device: Mapped[str | None] = mapped_column(ForeignKey("devices.id"), nullable=True)
    # 받는 사람 호칭("할아버지")과 보낸 사람 호칭("손자"). 보낼 때 관계에서 복사해 둔다.
    # 관계를 고치거나 지워도 이미 보낸 편지는 바뀌지 않는다. 관계 없이 보낸 편지와 버튼 답장은 비어 있다.
    recipient_title: Mapped[str | None] = mapped_column(String(10), nullable=True)
    sender_title: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # 웹에서 편지를 보낸 가족 (docs/DB.md letters.from_user_id)
    from_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    # 응답에 보낸 가족 이름을 넣으려고 같이 읽는다.
    from_user: Mapped["User | None"] = relationship("User", lazy="joined")
    type: Mapped[str] = mapped_column(String(10))
    sender_name: Mapped[str | None] = mapped_column(String(50), nullable=True)
    content: Mapped[str] = mapped_column(Text)
    image_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    printed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    @property
    def status(self) -> str:
        """DB 컬럼이 아니라 시각으로 계산한다 (docs/API.md)."""
        if self.read_at is not None:
            return "read"
        if self.printed_at is not None:
            return "printed"
        return "sent"
