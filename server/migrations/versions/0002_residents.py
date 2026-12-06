"""여러 어르신 (docs/SPEC.md resident): residents 테이블

받는 분, 보낸 어르신, 읽은 어르신 칼럼(letters)은 그 기능을 만들 때 다음 마이그레이션으로 추가한다 (docs/DB.md 바뀔 테이블).

Revision ID: 0002_residents
Revises: 0001_google_login
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from alembic import op

from app.core.database import UTCDateTime

revision = "0002_residents"
down_revision = "0001_google_login"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 0001이 빈 DB에서 create_all로 모든 테이블을 만들었으면 이미 있다.
    if "residents" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "residents",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("device_id", sa.String(50), sa.ForeignKey("devices.id"), nullable=False),
        sa.Column("name", sa.String(20), nullable=False),
        sa.Column("sort_order", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_at", UTCDateTime, nullable=False),
        sa.UniqueConstraint("device_id", "name", name="uq_residents_device_name"),
    )
    op.create_index("ix_residents_device_id", "residents", ["device_id"])


def downgrade() -> None:
    op.drop_index("ix_residents_device_id", table_name="residents")
    op.drop_table("residents")
