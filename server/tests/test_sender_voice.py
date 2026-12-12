"""보낸 사람 이름 안내음 (app/voices). TTS 서버는 가짜로 바꾼다."""

import pytest

from app.core.config import settings
from app.letters import delivery
from app.letters.model import Letter
from app.users.model import User
from app.voices import service


class FakeResponse:
    def __init__(self, status_code=200, data=None, content=b""):
        self.status_code = status_code
        self._data = data or {}
        self.content = content

    def json(self):
        return self._data


@pytest.fixture
def tts(monkeypatch, tmp_path):
    """TTS를 켜고 requests를 가짜로 바꾼다. calls에 요청이 쌓인다."""
    monkeypatch.setattr(settings, "TTS_API_URL", "https://tts.test")
    monkeypatch.setattr(settings, "TTS_API_KEY", "test-key")
    monkeypatch.setattr(settings, "TTS_VOICE", "test_voice")
    monkeypatch.setattr(settings, "VOICES_DIR", str(tmp_path / "voices"))
    state = {"post_status": 200, "job_state": "done", "calls": []}

    def fake_post(url, json, headers, timeout):
        state["calls"].append(("post", url, json))
        return FakeResponse(state["post_status"], {"id": "job1", "state": "queued"})

    def fake_get(url, headers=None, timeout=None):
        state["calls"].append(("get", url, None))
        if url.endswith("/v1/jobs/job1"):
            return FakeResponse(200, {"state": state["job_state"], "audio_url": "https://tts.test/v1/audio/job1?sig=x"})
        return FakeResponse(200, content=b"RIFFfake-wav")

    monkeypatch.setattr(service.requests, "post", fake_post)
    monkeypatch.setattr(service.requests, "get", fake_get)
    # 폴링 대기는 건너뛴다
    monkeypatch.setattr(service.time, "sleep", lambda seconds: None)
    return state


def _user(db, user_id):
    db.expire_all()
    return db.get(User, user_id)


def test_nickname_change_makes_sender_voice(client, login, db, tts):
    user = login()

    response = client.patch("/api/users/me", json={"nickname": "제민"})

    assert response.status_code == 200
    saved = _user(db, user.id)
    assert (saved.voice_state, saved.voice_name) == ("done", "제민")
    assert service.voice_path(user.id).read_bytes() == b"RIFFfake-wav"
    assert tts["calls"][0] == (
        "post",
        "https://tts.test/v1/tts",
        {"voice": "test_voice", "text": "제민님에게서 편지가 왔어요. 우체통을 확인해 주세요."},
    )


def test_same_name_is_not_made_again(client, login, db, tts):
    login()
    client.patch("/api/users/me", json={"nickname": "제민"})
    count = len(tts["calls"])

    client.patch("/api/users/me", json={"nickname": "제민"})

    assert len(tts["calls"]) == count


def test_tts_failure_marks_failed(client, login, db, tts):
    tts["post_status"] = 429
    user = login()

    client.patch("/api/users/me", json={"nickname": "제민"})

    assert _user(db, user.id).voice_state == "failed"
    assert not service.voice_path(user.id).exists()


def test_without_key_does_nothing(client, login, db, tts, monkeypatch):
    monkeypatch.setattr(settings, "TTS_API_KEY", "")
    user = login()

    client.patch("/api/users/me", json={"nickname": "제민"})

    assert _user(db, user.id).voice_state is None
    assert tts["calls"] == []


def _letter_from(db, user, sender_name):
    letter = Letter(
        from_device="mailbox-a",
        to_device="mailbox-b",
        from_user_id=user.id,
        type="text",
        sender_name=sender_name,
        content="안녕",
    )
    db.add(letter)
    db.commit()
    db.refresh(letter)
    return letter


def test_new_letter_has_voice_url_and_device_can_download(client, login, db, tts):
    user = login()
    client.patch("/api/users/me", json={"nickname": "제민"})
    letter = _letter_from(db, _user(db, user.id), "제민")

    data = delivery.to_new_letter_data(letter)

    url = data["sender_voice_url"]
    assert url.startswith("/api/voices/")
    download = client.get(url)
    assert download.status_code == 200
    assert download.content == b"RIFFfake-wav"


def test_no_voice_url_when_name_differs_or_not_done(client, login, db, tts):
    user = login()
    client.patch("/api/users/me", json={"nickname": "제민"})

    # 예전 이름으로 보낸 편지
    assert "sender_voice_url" not in delivery.to_new_letter_data(_letter_from(db, _user(db, user.id), "도윤"))

    tts["post_status"] = 500
    client.patch("/api/users/me", json={"nickname": "새이름"})
    assert "sender_voice_url" not in delivery.to_new_letter_data(_letter_from(db, _user(db, user.id), "새이름"))


def test_bad_voice_link_is_404(client):
    assert client.get("/api/voices/not-a-real-token").status_code == 404
