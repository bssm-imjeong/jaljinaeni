"""verify_google_credential가 구글 라이브러리 결과를 어떻게 다루는지 (구글 서버에는 묻지 않는다)"""

import pytest

from app.auth import google


def _fake_verify(claims=None, error=None):
    def verify(credential, request, audience):
        assert audience == "test-client-id"
        if error:
            raise error
        return claims

    return verify


def test_verified_claims_become_profile(monkeypatch):
    claims = {"sub": "123", "email": "a@example.com", "email_verified": True, "name": "도윤", "picture": "p.png"}
    monkeypatch.setattr(google.id_token, "verify_oauth2_token", _fake_verify(claims))

    profile = google.verify_google_credential("token")

    assert profile == google.GoogleProfile(sub="123", email="a@example.com", name="도윤", picture_url="p.png")


def test_name_falls_back_to_email(monkeypatch):
    claims = {"sub": "123", "email": "doyun@example.com", "email_verified": True}
    monkeypatch.setattr(google.id_token, "verify_oauth2_token", _fake_verify(claims))

    assert google.verify_google_credential("token").name == "doyun"


def test_unverified_email_is_rejected(monkeypatch):
    claims = {"sub": "123", "email": "a@example.com", "email_verified": False}
    monkeypatch.setattr(google.id_token, "verify_oauth2_token", _fake_verify(claims))

    with pytest.raises(google.InvalidGoogleTokenError):
        google.verify_google_credential("token")


def test_library_error_is_invalid_token(monkeypatch):
    monkeypatch.setattr(google.id_token, "verify_oauth2_token", _fake_verify(error=ValueError("bad signature")))

    with pytest.raises(google.InvalidGoogleTokenError):
        google.verify_google_credential("token")
