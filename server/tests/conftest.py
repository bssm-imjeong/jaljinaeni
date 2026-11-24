import os
import tempfile
from pathlib import Path

# app을 import하기 전에 테스트용 DB를 정해야 한다.
# 운영은 PostgreSQL이지만 테스트는 따로 DB 서버 없이 돌도록 SQLite 파일을 쓴다.
_db_dir = tempfile.mkdtemp(prefix="jaljinaeni-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_db_dir) / 'test.db'}"
# 알림 검사는 테스트에서 직접 부른다. 백그라운드 검사가 끼어들지 않게 끈다.
os.environ["ALERT_CHECK_SECONDS"] = "0"
os.environ["ADMIN_TOKEN"] = "test-admin-token"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import Base, SessionLocal, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402
from seed import seed  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    init_db()
    seed()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session
