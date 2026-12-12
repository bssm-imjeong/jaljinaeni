"""보낸 사람 이름 안내음: users.voice_state, users.voice_name

Revision ID: 0004_sender_voice
Revises: 0003_nickname_relationships
Create Date: 2026-12-12
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_sender_voice"
down_revision = "0003_nickname_relationships"
branch_labels = None
depends_on = None


def _columns(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # 0001이 빈 DB에서 create_all로 지금 모델을 다 만들었으면 이미 있으니 건너뛴다.
    columns = _columns("users")
    if "voice_state" not in columns:
        op.add_column("users", sa.Column("voice_state", sa.String(10), nullable=True))
    if "voice_name" not in columns:
        op.add_column("users", sa.Column("voice_name", sa.String(50), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("voice_name")
        batch.drop_column("voice_state")
