"""구글 로그인과 우체통 등록 (docs/SPEC.md F0): users, device_members, devices.join_code, letters.from_user_id

이 마이그레이션 전까지는 서버가 켜질 때 create_all로 테이블을 만들었다. 그래서 운영 DB에는
devices, letters, alerts, device_errors가 이미 있고, 서버를 한 번 켰다면 users, device_members도 있을 수 있다.
있는 것은 건너뛰고 없는 것만 만든다.

Revision ID: 0001_google_login
Revises:
Create Date: 2026-11-30
"""

import secrets

import sqlalchemy as sa
from alembic import op

from app.core.database import Base, UTCDateTime

revision = "0001_google_login"
down_revision = None
branch_labels = None
depends_on = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _columns(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    if "devices" not in _tables():
        # 빈 DB: 지금 모델 그대로 전부 만든다.
        import app.models  # noqa: F401

        Base.metadata.create_all(bind=bind)
        return

    if "users" not in _tables():
        op.create_table(
            "users",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("google_sub", sa.String(255), nullable=False, unique=True),
            sa.Column("email", sa.String(255), nullable=False),
            sa.Column("name", sa.String(50), nullable=False),
            sa.Column("picture_url", sa.String(500), nullable=True),
            sa.Column("created_at", UTCDateTime, nullable=False),
            sa.Column("last_login_at", UTCDateTime, nullable=False),
        )

    if "device_members" not in _tables():
        op.create_table(
            "device_members",
            sa.Column("device_id", sa.String(50), sa.ForeignKey("devices.id"), primary_key=True),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), primary_key=True),
            sa.Column("joined_at", UTCDateTime, nullable=False),
        )
        op.create_index("ix_device_members_user_id", "device_members", ["user_id"])

    if "join_code" not in _columns("devices"):
        with op.batch_alter_table("devices") as batch:
            batch.add_column(sa.Column("join_code", sa.String(64), nullable=True))
            batch.create_unique_constraint("uq_devices_join_code", ["join_code"])
    # 이미 있던 우체통에 등록 코드를 만들어 준다.
    device_ids = bind.execute(sa.text("SELECT id FROM devices WHERE join_code IS NULL")).scalars().all()
    for device_id in device_ids:
        bind.execute(
            sa.text("UPDATE devices SET join_code = :code WHERE id = :id"),
            {"code": secrets.token_urlsafe(32), "id": device_id},
        )

    letter_columns = _columns("letters")
    with op.batch_alter_table("letters") as batch:
        if "from_user_id" not in letter_columns:
            batch.add_column(sa.Column("from_user_id", sa.Integer, nullable=True))
            batch.create_foreign_key("fk_letters_from_user_id_users", "users", ["from_user_id"], ["id"])
            batch.create_index("ix_letters_from_user_id", ["from_user_id"])
        # 가족이 보낸 편지는 from_device가, 짝 없는 우체통의 답장은 to_device가 비어 있다.
        batch.alter_column("from_device", existing_type=sa.String(50), nullable=True)
        batch.alter_column("to_device", existing_type=sa.String(50), nullable=True)


def downgrade() -> None:
    # 로그인으로 생긴 가족 편지는 from_device가 비어 있어서 되돌리면 데이터가 맞지 않는다. 되돌리지 않는다.
    raise NotImplementedError("0001_google_login은 되돌릴 수 없다")
