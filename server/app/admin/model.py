from datetime import datetime

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, UTCDateTime, utc_now


class DeviceError(Base):
    """우체통이 3번 다시 해도 안 돼서 포기한 오류 (관리자 페이지에서 본다, docs/DB.md device_errors)"""

    __tablename__ = "device_errors"
    __table_args__ = (Index("ix_device_errors_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"))
    letter_id: Mapped[int | None] = mapped_column(ForeignKey("letters.id"), nullable=True)
    # render_failed, printer_offline, paper_out, print_failed
    code: Mapped[str] = mapped_column(String(30))
    # 우체통이 보낸 오류 설명 (예외 이름과 메시지). 편지 본문은 들어 있지 않다.
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
