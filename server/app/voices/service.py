"""보낸 사람 이름 안내음 ("<이름>님에게서 편지가 왔어요. 우체통을 확인해 주세요.")

- 가입하거나 닉네임을 바꾸면 `generate_sender_voice`를 백그라운드로 돌린다.
  TTS 서버에 요청 → 작업 상태를 TTS_POLL_SECONDS마다 확인 → wav를 VOICES_DIR/<user_id>.wav로 저장.
- users.voice_state: queued → done / failed. voice_name은 만들 때 쓴 이름이다.
- 편지를 보낼 때 voice_state가 done이고 voice_name이 편지의 보낸 사람 이름과 같으면
  new_letter에 sender_voice_url(서명 링크)을 넣는다. 우체통은 그 링크로 wav를 받아 둔다.
- TTS_API_KEY가 없으면 아무것도 하지 않는다. 실패(429 등)는 failed로 두고 로그만 남긴다 (이름은 로그에 남기지 않는다).
"""

import logging
import time
from pathlib import Path
from typing import Any

import requests
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.core.config import settings
from app.core.database import SessionLocal
from app.users.model import User

logger = logging.getLogger(__name__)

VOICE_QUEUED = "queued"
VOICE_DONE = "done"
VOICE_FAILED = "failed"
_LINK_SALT = "jaljinaeni-sender-voice"
REQUEST_TIMEOUT_SECONDS = 30


class TTSError(Exception):
    """TTS 서버가 실패했거나 시간이 넘었다."""


def sender_voice_text(name: str) -> str:
    return f"{name}님에게서 편지가 왔어요. 우체통을 확인해 주세요."


def voice_path(user_id: int) -> Path:
    return Path(settings.VOICES_DIR) / f"{user_id}.wav"


def mark_queued(user: User) -> bool:
    """안내음을 새로 만들어야 하면 queued로 바꾸고 True. 커밋은 부르는 쪽이 한다."""
    if not settings.tts_enabled:
        return False
    if user.voice_state in (VOICE_QUEUED, VOICE_DONE) and user.voice_name == user.display_name:
        return False
    user.voice_state = VOICE_QUEUED
    user.voice_name = user.display_name
    return True


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.TTS_API_KEY}"}


def request_tts_wav(text: str, sleep=time.sleep) -> bytes:
    """TTS 서버에 생성 요청 → 끝날 때까지 기다림 → wav 바이트. 실패하면 TTSError."""
    base = settings.TTS_API_URL.rstrip("/")
    response = requests.post(
        f"{base}/v1/tts",
        # TTS_VOICE가 비면 TTS 서버의 기본 목소리
        json={"voice": settings.TTS_VOICE, "text": text} if settings.TTS_VOICE else {"text": text},
        headers=_headers(),
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    if response.status_code >= 400:
        raise TTSError(f"tts request failed: HTTP {response.status_code}")
    job_id = response.json().get("id")
    if not job_id:
        raise TTSError("tts response without id")

    waited = 0.0
    while waited < settings.TTS_TIMEOUT_SECONDS:
        sleep(settings.TTS_POLL_SECONDS)
        waited += settings.TTS_POLL_SECONDS
        job = requests.get(f"{base}/v1/jobs/{job_id}", headers=_headers(), timeout=REQUEST_TIMEOUT_SECONDS)
        if job.status_code >= 400:
            raise TTSError(f"tts job check failed: HTTP {job.status_code}")
        data: dict[str, Any] = job.json()
        state = data.get("state")
        if state == "done":
            audio = requests.get(data["audio_url"], timeout=REQUEST_TIMEOUT_SECONDS)
            if audio.status_code >= 400:
                raise TTSError(f"tts audio download failed: HTTP {audio.status_code}")
            return audio.content
        if state in ("failed", "error", "canceled"):
            raise TTSError(f"tts job {state}")
    raise TTSError("tts job timed out")


def generate_sender_voice(user_id: int, sleep=time.sleep) -> None:
    """백그라운드 작업: 사용자의 지금 이름으로 안내음을 만든다. 그사이 이름이 바뀌었으면 결과를 버린다."""
    if not settings.tts_enabled:
        return
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is None or user.voice_state != VOICE_QUEUED or not user.voice_name:
            return
        name = user.voice_name

    try:
        wav = request_tts_wav(sender_voice_text(name), sleep=sleep)
    except (TTSError, requests.RequestException, ValueError, KeyError) as error:
        logger.warning("sender voice for user %s failed: %s", user_id, error)
        _finish(user_id, name, VOICE_FAILED)
        return

    path = voice_path(user_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(wav)
    tmp.replace(path)
    _finish(user_id, name, VOICE_DONE)
    logger.info("sender voice for user %s done (%d bytes)", user_id, len(wav))


def _finish(user_id: int, name: str, state: str) -> None:
    with SessionLocal() as db:
        user = db.get(User, user_id)
        # 만드는 동안 이름이 또 바뀌었으면 그쪽 작업이 다시 queued로 만든다. 덮어쓰지 않는다.
        if user is None or user.voice_name != name:
            return
        user.voice_state = state
        db.commit()


def _serializer() -> URLSafeTimedSerializer | None:
    if not settings.SESSION_SECRET:
        return None
    return URLSafeTimedSerializer(settings.SESSION_SECRET, salt=_LINK_SALT)


def sender_voice_url(user: User | None, sender_name: str | None) -> str | None:
    """new_letter에 넣을 안내음 링크 (서버 기준 경로). 쓸 수 있는 안내음이 없으면 None."""
    if user is None or user.voice_state != VOICE_DONE or not sender_name or user.voice_name != sender_name:
        return None
    serializer = _serializer()
    if serializer is None or not voice_path(user.id).exists():
        return None
    return f"/api/voices/{serializer.dumps({'user_id': user.id})}"


def read_voice_link(token: str) -> int | None:
    """서명 링크에서 사용자 ID. 틀리거나 기간이 지났으면 None."""
    serializer = _serializer()
    if serializer is None:
        return None
    try:
        data = serializer.loads(token, max_age=settings.VOICE_LINK_MAX_AGE_DAYS * 24 * 60 * 60)
    except BadSignature:
        return None
    user_id = data.get("user_id") if isinstance(data, dict) else None
    return user_id if isinstance(user_id, int) else None
