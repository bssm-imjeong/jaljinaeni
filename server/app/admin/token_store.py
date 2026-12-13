"""관리자 토큰 저장소.

관리자 화면에서 토큰을 바꾸면 새 토큰의 sha256 해시만 ADMIN_TOKEN_FILE에 저장한다.
파일이 있으면 .env의 ADMIN_TOKEN보다 우선한다. 파일을 지우면 다시 .env 값을 쓴다.
루트 compose.yaml은 data/admin을 admin 볼륨으로 붙여 컨테이너를 다시 만들어도 남게 한다.
"""

import hashlib
import json
import logging
import os
import secrets
import threading
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)

_lock = threading.Lock()


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _token_file() -> Path:
    return Path(settings.ADMIN_TOKEN_FILE)


def _read_stored_hash() -> str | None:
    """저장된 해시. 파일이 없으면 None. 파일이 깨졌으면 아무도 못 들어오게 예외를 낸다."""
    path = _token_file()
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    stored = data.get("sha256")
    if not isinstance(stored, str) or len(stored) != 64:
        raise ValueError(f"{path}의 sha256 값이 올바르지 않아요.")
    return stored


def current_hash() -> str | None:
    """지금 유효한 관리자 토큰의 해시. 아무 토큰도 없으면 None (관리자 API를 막는다)."""
    stored = _read_stored_hash()
    if stored is not None:
        return stored
    if settings.ADMIN_TOKEN:
        return _hash(settings.ADMIN_TOKEN)
    return None


def is_configured() -> bool:
    return current_hash() is not None


def verify(token: str | None) -> bool:
    expected = current_hash()
    if expected is None or token is None:
        return False
    return secrets.compare_digest(_hash(token), expected)


def change(new_token: str) -> None:
    """새 토큰의 해시를 파일에 저장한다. 중간에 꺼져도 파일이 반쯤 써지지 않게 임시 파일을 바꿔 끼운다."""
    path = _token_file()
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_suffix(path.suffix + ".tmp")
        temp_path.write_text(json.dumps({"sha256": _hash(new_token)}), encoding="utf-8")
        os.chmod(temp_path, 0o600)
        os.replace(temp_path, path)
    # 토큰 값은 로그에 남기지 않는다.
    logger.info("관리자 토큰을 바꿨어요 (%s)", path)
