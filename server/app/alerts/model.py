from datetime import datetime

from sqlalchemy import ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, UTCDateTime, utc_now


class Alert(Base):
    """안부 알림 기록 (docs/DB.md alerts). 같은 알림이 여러 번 생기지 않게 남겨 둔다."""

    __tablename__ = "alerts"
    __table_args__ = (Index("ix_alerts_device_id_resolved_at", "device_id", "resolved_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # 알림을 봐야 하는 쪽 우체통 (편지를 보낸 쪽, 끊긴 우체통의 짝)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"))
    # unread면 어떤 편지 때문인지. offline이면 NULL
    letter_id: Mapped[int | None] = mapped_column(ForeignKey("letters.id"), nullable=True)
    type: Mapped[str] = mapped_column(String(10))
    sent_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
