"""닉네임과 관계(호칭): users.nickname, relationships 테이블, letters.recipient_title / sender_title

Revision ID: 0003_nickname_relationships
Revises: 0002_residents
Create Date: 2026-12-07
"""

import sqlalchemy as sa
from alembic import op

from app.core.database import UTCDateTime

revision = "0003_nickname_relationships"
down_revision = "0002_residents"
branch_labels = None
depends_on = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _columns(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # 0001이 빈 DB에서 create_all로 지금 모델을 다 만들었으면 이미 있으니 건너뛴다.
    if "nickname" not in _columns("users"):
        op.add_column("users", sa.Column("nickname", sa.String(20), nullable=True))

    letter_columns = _columns("letters")
    if "recipient_title" not in letter_columns:
        op.add_column("letters", sa.Column("recipient_title", sa.String(10), nullable=True))
    if "sender_title" not in letter_columns:
        op.add_column("letters", sa.Column("sender_title", sa.String(10), nullable=True))

    if "relationships" not in _tables():
        op.create_table(
            "relationships",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("device_id", sa.String(50), sa.ForeignKey("devices.id"), nullable=False),
            sa.Column("title_for_them", sa.String(10), nullable=False),
            sa.Column("title_for_me", sa.String(10), nullable=False),
            sa.Column("created_at", UTCDateTime, nullable=False),
            sa.UniqueConstraint("user_id", "device_id", "title_for_them", name="uq_relationships_user_device_title"),
        )
        op.create_index("ix_relationships_user_device", "relationships", ["user_id", "device_id"])


def downgrade() -> None:
    op.drop_index("ix_relationships_user_device", table_name="relationships")
    op.drop_table("relationships")
    with op.batch_alter_table("letters") as batch:
        batch.drop_column("sender_title")
        batch.drop_column("recipient_title")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("nickname")
