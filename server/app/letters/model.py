from datetime import datetime

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, UTCDateTime, utc_now


class Letter(Base):
    """웹 편지(text)와 버튼 답장(quick)을 모두 저장한다 (docs/DB.md letters)."""

    __tablename__ = "letters"
    __table_args__ = (
        Index("ix_letters_to_device_printed_at", "to_device", "printed_at"),
        Index("ix_letters_to_device_read_at", "to_device", "read_at"),
        Index("ix_letters_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    from_device: Mapped[str] = mapped_column(ForeignKey("devices.id"))
    to_device: Mapped[str] = mapped_column(ForeignKey("devices.id"))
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
