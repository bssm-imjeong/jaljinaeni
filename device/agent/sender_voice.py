"""보낸 사람 이름 안내음 받아 두기 (docs/API.md new_letter.sender_voice_url)

- new_letter에 sender_voice_url이 있으면 편지를 받자마자 백그라운드로 받기 시작한다.
- 저장: assets/sounds/cache/letter_from_<정리된 이름>.wav. 이미 있고 CACHE_MAX_AGE_SECONDS 안이면 다시 받지 않는다.
- 안내음을 틀 때 아직 받는 중이면 잠깐(wait) 기다린다. 끝내 없으면 기본 안내음(letter_arrived)을 튼다.
- 서버 주소는 SERVER_WS_URL에서 만든다 (wss://host/ws/device → https://host).
"""

from __future__ import annotations

import asyncio
import logging
import time
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

logger = logging.getLogger(__name__)

CACHE_MAX_AGE_SECONDS = 24 * 60 * 60
DOWNLOAD_TIMEOUT_SECONDS = 15
# 서버가 주는 wav 한 개는 수백 KB. 이보다 크면 받지 않는다
MAX_DOWNLOAD_BYTES = 5 * 1024 * 1024
# 서버 앞의 Cloudflare가 파이썬 기본 User-Agent(Python-urllib)를 403으로 막는다
USER_AGENT = "jaljinaeni-device"


def http_base_from_ws(server_ws_url: str) -> str:
    """wss://host/ws/device → https://host"""
    parts = urlsplit(server_ws_url)
    scheme = {"wss": "https", "ws": "http"}.get(parts.scheme, parts.scheme)
    return f"{scheme}://{parts.netloc}"


def _download(url: str, path: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 (서버 주소만)
    with urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:  # noqa: S310 (서버 주소만)
        body = response.read(MAX_DOWNLOAD_BYTES + 1)
    if len(body) > MAX_DOWNLOAD_BYTES:
        raise ValueError("voice file too large")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(body)
    tmp.replace(path)


class SenderVoiceCache:
    def __init__(self, cache_dir: Path, http_base: str, max_age: float = CACHE_MAX_AGE_SECONDS) -> None:
        self.cache_dir = cache_dir
        self.http_base = http_base
        self.max_age = max_age
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def _is_fresh(self, path: Path) -> bool:
        return path.exists() and time.time() - path.stat().st_mtime < self.max_age

    def prefetch(self, sound_name: str, data: dict[str, Any]) -> None:
        """sender_voice_url이 있고 받아 둔 파일이 없거나 오래됐으면 받기 시작한다."""
        url = data.get("sender_voice_url")
        if not sound_name or not isinstance(url, str) or not url:
            return
        path = self.cache_dir / f"{sound_name}.wav"
        if self._is_fresh(path):
            return
        running = self._tasks.get(sound_name)
        if running is not None and not running.done():
            return
        full_url = urljoin(self.http_base + "/", url)
        self._tasks[sound_name] = asyncio.create_task(self._fetch(full_url, path))

    async def _fetch(self, url: str, path: Path) -> None:
        try:
            await asyncio.to_thread(_download, url, path)
            logger.info("sender voice saved: %s", path.name)
        except Exception as error:  # 네트워크·서버 오류는 기본 안내음으로 넘어간다
            logger.warning("sender voice download failed: %s", error)

    async def wait(self, sound_name: str, timeout: float) -> None:
        """받는 중이면 timeout까지 기다린다."""
        task = self._tasks.get(sound_name)
        if task is None or task.done():
            return
        try:
            await asyncio.wait_for(asyncio.shield(task), timeout)
        except asyncio.TimeoutError:
            logger.info("sender voice not ready; using default sound")
