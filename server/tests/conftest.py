import hashlib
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
# 관리자 화면에서 바꾼 토큰은 테스트마다 지우는 임시 파일에 둔다.
os.environ["ADMIN_TOKEN_FILE"] = str(Path(_db_dir) / "admin_token.json")
os.environ["DEMO_MODE_FILE"] = str(Path(_db_dir) / "demo_mode.json")
os.environ["SESSION_SECRET"] = "test-session-secret"
# 맥 주소 알리기 토큰 "test-print-host-token"의 sha256
os.environ["PRINT_HOST_TOKEN_HASH"] = hashlib.sha256(b"test-print-host-token").hexdigest()
os.environ["GOOGLE_CLIENT_ID"] = "test-client-id"
# TestClient는 http://testserver라서 Secure 쿠키를 보내지 않는다.
os.environ["SESSION_COOKIE_SECURE"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.auth.session import SESSION_COOKIE_NAME, make_session_token  # noqa: E402
from app.core.database import Base, SessionLocal, engine, init_db  # noqa: E402
from app.devices.model import DeviceMember  # noqa: E402
from app.pickup import service as pickup_service  # noqa: E402
from app.users.model import User  # noqa: E402
from app.main import app  # noqa: E402
from seed import seed  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Path(os.environ["ADMIN_TOKEN_FILE"]).unlink(missing_ok=True)
    Path(os.environ["DEMO_MODE_FILE"]).unlink(missing_ok=True)
    Base.metadata.drop_all(bind=engine)
    init_db()
    seed()
    # 받기 QR 코드는 서버 메모리에 있어서 테스트마다 비운다.
    pickup_service.clear()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def login(client):
    """가족 사용자를 만들고 우체통에 등록한 뒤 client에 세션 쿠키를 넣는다.

    login() 하면 mailbox-a에 등록한 "도윤"으로 로그인한다. devices=()면 아무 우체통에도 등록하지 않는다.
    """

    def _login(devices=("mailbox-a",), name="도윤", google_sub=None):
        with SessionLocal() as session:
            user = User(
                google_sub=google_sub or f"google-{name}",
                email=f"{name}@example.com",
                name=name,
            )
            session.add(user)
            session.flush()
            for device_id in devices:
                session.add(DeviceMember(device_id=device_id, user_id=user.id))
            session.commit()
            session.refresh(user)
        client.cookies.set(SESSION_COOKIE_NAME, make_session_token(user.id))
        return user

    return _login
