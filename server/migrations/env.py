"""Alembic 실행 환경. 접속 주소는 app 설정(.env의 DATABASE_URL)에서 읽는다."""

from logging.config import fileConfig

from alembic import context

import app.models  # noqa: F401  모든 모델을 metadata에 등록한다.
from app.core.database import Base, engine

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

target_metadata = Base.metadata


def run_migrations_online() -> None:
    with engine.connect() as connection:
        # SQLite는 ALTER COLUMN이 없어서 batch 모드(테이블을 새로 만들어 옮김)로 바꾼다.
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=connection.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
