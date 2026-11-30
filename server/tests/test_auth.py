import pytest
from sqlalchemy import select

from app.auth import google
from app.auth.session import SESSION_COOKIE_NAME
from app.devices.model import Device, DeviceMember
from app.users.model import User

VALID_CREDENTIAL = "valid-google-credential"


@pytest.fixture(autouse=True)
def fake_google(monkeypatch):
    """구글 서버에 묻지 않고, VALID_CREDENTIAL만 맞는 토큰으로 본다."""

    def verify(credential):
        if credential != VALID_CREDENTIAL:
            raise google.InvalidGoogleTokenError
        return google.GoogleProfile(
            sub="google-sub-1",
            email="doyun@example.com",
            name="도윤",
            picture_url="https://example.com/doyun.png",
        )

    monkeypatch.setattr(google, "verify_google_credential", verify)


def _google_login(client, credential=VALID_CREDENTIAL):
    return client.post("/api/auth/google", json={"credential": credential})


def _join_code(db, device_id="mailbox-a"):
    return db.get(Device, device_id).join_code


def test_google_login_creates_user_and_sets_cookie(client, db):
    response = _google_login(client)

    assert response.status_code == 200
    assert response.json()["user"]["name"] == "도윤"
    assert response.json()["user"]["email"] == "doyun@example.com"
    assert response.json()["devices"] == []
    set_cookie = response.headers["set-cookie"]
    assert SESSION_COOKIE_NAME in set_cookie
    assert "HttpOnly" in set_cookie
    assert "samesite=lax" in set_cookie.lower()
    assert db.scalar(select(User).where(User.google_sub == "google-sub-1")) is not None


def test_google_login_twice_keeps_one_user(client, db):
    _google_login(client)
    _google_login(client)

    assert len(db.scalars(select(User)).all()) == 1


def test_google_login_rejects_bad_credential(client):
    response = _google_login(client, credential="forged")

    assert response.status_code == 401
    assert SESSION_COOKIE_NAME not in response.headers.get("set-cookie", "")


def test_google_login_without_client_id_returns_503(client, monkeypatch):
    def not_configured(credential):
        raise google.GoogleNotConfiguredError

    monkeypatch.setattr(google, "verify_google_credential", not_configured)

    assert _google_login(client).status_code == 503


def test_me_requires_login(client):
    assert client.get("/api/auth/me").status_code == 401


def test_me_rejects_tampered_cookie(client):
    client.cookies.set(SESSION_COOKIE_NAME, "tampered.cookie.value")

    assert client.get("/api/auth/me").status_code == 401


def test_logout_clears_session(client):
    _google_login(client)
    assert client.get("/api/auth/me").status_code == 200

    response = client.post("/api/auth/logout")

    assert response.status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_join_device_with_code(client, db):
    _google_login(client)

    response = client.post("/api/devices/join", json={"code": _join_code(db)})

    assert response.status_code == 200
    assert response.json() == {"id": "mailbox-a", "name": "할머니 우체통"}
    assert client.get("/api/auth/me").json()["devices"] == [{"id": "mailbox-a", "name": "할머니 우체통"}]
    # 등록하면 그 우체통 편지를 보내고 볼 수 있다.
    assert client.get("/api/devices/mailbox-a/letters").status_code == 200


def test_join_device_twice_is_ok(client, db):
    _google_login(client)
    code = _join_code(db)

    client.post("/api/devices/join", json={"code": code})
    response = client.post("/api/devices/join", json={"code": code})

    assert response.status_code == 200
    assert len(db.scalars(select(DeviceMember)).all()) == 1


def test_join_device_with_wrong_code_returns_404(client):
    _google_login(client)

    response = client.post("/api/devices/join", json={"code": "wrong-code"})

    assert response.status_code == 404


def test_join_device_requires_login(client, db):
    response = client.post("/api/devices/join", json={"code": _join_code(db)})

    assert response.status_code == 401


def test_each_device_has_unique_join_code(db):
    codes = [device.join_code for device in db.scalars(select(Device))]

    assert all(code and len(code) >= 32 for code in codes)
    assert len(set(codes)) == len(codes)
