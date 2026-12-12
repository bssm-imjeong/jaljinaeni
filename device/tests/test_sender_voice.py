import asyncio
import os
import time

from agent import sender_voice
from agent.sender_voice import SenderVoiceCache, http_base_from_ws


def test_http_base_from_ws():
    assert http_base_from_ws("wss://jal.imjemin.co.kr/ws/device") == "https://jal.imjemin.co.kr"
    assert http_base_from_ws("ws://localhost:8000/ws/device") == "http://localhost:8000"


async def test_prefetch_downloads_once(monkeypatch, tmp_path):
    calls = []

    def fake_download(url, path):
        calls.append(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"wav")

    monkeypatch.setattr(sender_voice, "_download", fake_download)
    cache = SenderVoiceCache(tmp_path / "cache", "https://jal.test")
    data = {"sender_voice_url": "/api/voices/tok"}

    cache.prefetch("letter_from_도윤", data)
    await cache.wait("letter_from_도윤", 1)
    cache.prefetch("letter_from_도윤", data)
    await cache.wait("letter_from_도윤", 1)

    assert calls == ["https://jal.test/api/voices/tok"]
    assert (tmp_path / "cache" / "letter_from_도윤.wav").read_bytes() == b"wav"


async def test_prefetch_redownloads_old_file(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(sender_voice, "_download", lambda url, path: calls.append(url))
    old = tmp_path / "letter_from_도윤.wav"
    old.write_bytes(b"old")
    long_ago = time.time() - 2 * 24 * 60 * 60
    os.utime(old, (long_ago, long_ago))
    cache = SenderVoiceCache(tmp_path, "https://jal.test")

    cache.prefetch("letter_from_도윤", {"sender_voice_url": "/api/voices/tok"})
    await cache.wait("letter_from_도윤", 1)

    assert calls == ["https://jal.test/api/voices/tok"]


async def test_no_url_or_failure_is_quiet(monkeypatch, tmp_path):
    def broken(url, path):
        raise OSError("network down")

    monkeypatch.setattr(sender_voice, "_download", broken)
    cache = SenderVoiceCache(tmp_path, "https://jal.test")

    cache.prefetch("letter_from_도윤", {})
    cache.prefetch("letter_from_도윤", {"sender_voice_url": "/api/voices/tok"})
    await cache.wait("letter_from_도윤", 1)
    await asyncio.sleep(0)

    assert not (tmp_path / "letter_from_도윤.wav").exists()
