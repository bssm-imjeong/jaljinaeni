from datetime import datetime

from sqlalchemy import ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, UTCDateTime, utc_now


class Relationship(Base):
    """내가 편지를 주고받는 상대 한 사람과의 관계 (docs/DB.md relationships)

    내 우체통(device_id)의 짝, 곧 상대 우체통 쪽 사람이다. 호칭은 양쪽 모두 내가 정한다.
    예: 나는 상대를 "할아버지"(title_for_them)라고 부르고, 할아버지는 나를 "손자"(title_for_me)라고 부른다.
    가족뿐 아니라 연인, 친구도 같은 모양이라 관계 종류는 따로 두지 않는다.
    """

    __tablename__ = "relationships"
    __table_args__ = (
        # 같은 우체통에서 같은 호칭으로 두 사람을 만들면 받는 사람을 고를 때 헷갈린다.
        UniqueConstraint("user_id", "device_id", "title_for_them", name="uq_relationships_user_device_title"),
        Index("ix_relationships_user_device", "user_id", "device_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    # 내 우체통. 편지는 이 우체통의 짝으로 간다.
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"))
    # 내가 상대를 부르는 호칭 ("할아버지", "자기")
    title_for_them: Mapped[str] = mapped_column(String(10))
    # 상대가 나를 부르는 호칭 ("손자", "여보")
    title_for_me: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
