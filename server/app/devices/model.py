import secrets
from datetime import datetime

from sqlalchemy import ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, UTCDateTime, utc_now


def generate_join_code() -> str:
    """QR에 넣는 등록 코드. 추측할 수 없게 무작위 43자 (docs/SPEC.md F0)."""
    return secrets.token_urlsafe(32)


class Device(Base):
    """우체통 (docs/DB.md devices)"""

    __tablename__ = "devices"

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    # 가족 우체통(B)용으로 남겨 두지만 새 설계에서는 쓰지 않는다 (docs/DB.md).
    pair_id: Mapped[str | None] = mapped_column(ForeignKey("devices.id"), nullable=True)
    last_seen: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    # 가족이 QR로 이 우체통에 등록할 때 쓰는 코드. 유출되면 관리자가 새로 발급한다.
    join_code: Mapped[str | None] = mapped_column(
        String(64), unique=True, nullable=True, default=generate_join_code
    )


class DeviceMember(Base):
    """우체통에 등록한 가족 (docs/DB.md device_members). 한 우체통에 여러 가족, 한 가족이 여러 우체통."""

    __tablename__ = "device_members"
    __table_args__ = (Index("ix_device_members_user_id", "user_id"),)

    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    joined_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)


class Resident(Base):
    """우체통을 같이 쓰는 어르신 (docs/DB.md residents, SPEC "어르신"). 우체통마다 1명 이상.

    이름은 화면 버튼과 인쇄 머리말("할머니께")에 쓰는 호칭이다. 로그인은 없다.
    """

    __tablename__ = "residents"
    __table_args__ = (UniqueConstraint("device_id", "name", name="uq_residents_device_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device_id: Mapped[str] = mapped_column(ForeignKey("devices.id"), index=True)
    name: Mapped[str] = mapped_column(String(20))
    # 화면에 놓는 순서 (작은 것부터)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)
