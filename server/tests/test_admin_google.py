"""ADMIN_EMAILS 구글 계정이면 토큰 없이 관리자 API를 쓴다. 토큰은 비상용으로 그대로"""

import pytest

from app.core.config import settings

TOKEN = {"X-Admin-Token": "test-admin-token"}


@pytest.fixture
def admin_emails(monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_EMAILS", " 관리자@Example.com , other@example.com")


def test_google_admin_needs_no_token(client, login, admin_emails):
    login(name="관리자")

    assert client.get("/api/admin/me").json() == {"via": "google", "email": "관리자@example.com"}
    assert client.get("/api/admin/device-errors").status_code == 200


def test_other_google_user_is_not_admin(client, login, admin_emails):
    login(name="도윤")

    assert client.get("/api/admin/me").status_code == 401
    assert client.get("/api/admin/device-errors").status_code == 401


def test_no_admin_emails_means_google_login_is_not_admin(client, login):
    login(name="관리자")

    assert client.get("/api/admin/me").status_code == 401


def test_token_still_works(client):
    assert client.get("/api/admin/me", headers=TOKEN).json() == {"via": "token", "email": None}


def test_wrong_token_is_rejected_even_for_google_admin(client, login, admin_emails):
    # 토큰을 보냈으면 토큰을 본다 (틀린 토큰을 조용히 넘기지 않는다)
    login(name="관리자")

    assert client.get("/api/admin/me", headers={"X-Admin-Token": "wrong"}).status_code == 401


def test_google_admin_can_reset_forgotten_token(client, login, admin_emails, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_TOKEN_FILE", str(tmp_path / "admin_token.json"))
    login(name="관리자")

    response = client.put("/api/admin/token", json={"new_token": "new-admin-token-1234"})

    assert response.status_code == 204
    client.cookies.clear()
    assert client.get("/api/admin/me", headers={"X-Admin-Token": "new-admin-token-1234"}).status_code == 200
