"""스피커 소리 테스트용 mp3 재생 (mpg123). /device/:deviceId/sound-test 화면에서 쓴다.

유튜브 링크는 yt-dlp로 mp3를 받아 폴더에 넣는다 (에이전트 venv에 yt-dlp, 파이에 ffmpeg 필요).
출력 장치는 .env의 SOUND_DEVICE (예: hw:1,0, `aplay -l`의 card,device). 비우면 기본 출력.
"""

from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Awaitable, Callable
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

DEFAULT_SOUND_DIR = Path(__file__).resolve().parent.parent / "sound-test"


class SoundPlayer:
    def __init__(self, folder: Path = DEFAULT_SOUND_DIR, device: str | None = None) -> None:
        self.folder = folder
        self.device = device if device is not None else os.getenv("SOUND_DEVICE", "").strip()
        self.volume = 80
        self.current: str | None = None
        self.error = ""
        self._proc: subprocess.Popen[bytes] | None = None
        # 유튜브를 받는 중이면 True
        self.busy = False

    def _path(self, name: str) -> Path:
        safe = Path(name).name
        if not safe.lower().endswith(".mp3"):
            raise ValueError("mp3 파일만 올릴 수 있어요")
        return self.folder / safe

    def files(self) -> list[str]:
        if not self.folder.exists():
            return []
        return sorted(p.name for p in self.folder.glob("*.mp3"))

    def save(self, name: str, data: bytes) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self._path(name).write_bytes(data)

    def download_youtube(self, url: str) -> str:
        """유튜브 링크의 소리를 mp3로 받고 파일 이름을 돌려준다. 몇십 초 걸릴 수 있다."""
        host = urlparse(url).hostname or ""
        if not (url.startswith(("https://", "http://")) and host.endswith(("youtube.com", "youtu.be"))):
            raise ValueError("유튜브 링크만 넣을 수 있어요")
        self.folder.mkdir(parents=True, exist_ok=True)
        cmd = [
            sys.executable, "-m", "yt_dlp", "-x", "--audio-format", "mp3", "--no-playlist",
            "-o", str(self.folder / "%(title).60s.%(ext)s"),
            "--print", "after_move:filepath", "--", url,
        ]
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if "No module named yt_dlp" in done.stderr:
            raise RuntimeError("yt-dlp가 없어요 (에이전트 venv에서 pip install yt-dlp)")
        if done.returncode != 0:
            raise RuntimeError(done.stderr.strip()[-300:] or "받지 못했어요")
        return Path(done.stdout.strip().splitlines()[-1]).name

    def play(self, name: str) -> None:
        self.stop()
        path = self._path(name)
        if not path.exists():
            raise FileNotFoundError(name)
        cmd = ["mpg123", "-q"]
        if self.device:
            cmd += ["-o", "alsa", "-a", self.device]
        self.error = ""
        self.current = path.name
        try:
            self._proc = subprocess.Popen([*cmd, str(path)], stderr=subprocess.PIPE)
        except FileNotFoundError:
            self.error = "mpg123이 없어요 (sudo apt install mpg123)"

    def stop(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            self._proc.wait(timeout=3)
        self._proc = None

    def set_volume(self, volume: int) -> None:
        self.volume = max(0, min(100, volume))
        # PulseAudio/PipeWire가 있으면 그쪽, 없으면 ALSA Master
        for cmd in (
            ["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{self.volume}%"],
            ["amixer", "-q", "sset", "Master", f"{self.volume}%"],
        ):
            try:
                if subprocess.run(cmd, capture_output=True, timeout=3).returncode == 0:
                    return
            except (FileNotFoundError, subprocess.TimeoutExpired):
                continue

    @property
    def playing(self) -> bool:
        if self._proc and self._proc.poll() is not None:
            code = self._proc.returncode
            if code not in (0, -15) and self._proc.stderr:
                self.error = self._proc.stderr.read().decode(errors="ignore")[-300:]
            self._proc = None
        return self._proc is not None

    def status(self) -> dict[str, Any]:
        playing = self.playing
        return {
            "files": self.files(),
            "playing": playing,
            "current": self.current,
            "volume": self.volume,
            "error": self.error,
            "busy": self.busy,
        }


SendEvent = Callable[[str, dict[str, Any]], Awaitable[bool]]


async def run_sound_command(sound: SoundPlayer, data: dict[str, Any], send: SendEvent) -> None:
    """서버에서 온 sound_command(관리자 소리 테스트 화면)를 처리하고 sound_status로 결과를 보낸다."""
    action = data.get("action")
    try:
        if action == "youtube":
            sound.busy = True
            await send("sound_status", sound.status())
            try:
                name = await asyncio.to_thread(sound.download_youtube, str(data.get("url", "")))
            finally:
                sound.busy = False
            sound.play(name)
        elif action == "play":
            sound.play(str(data.get("name", "")))
        elif action == "stop":
            sound.stop()
        elif action == "volume":
            sound.set_volume(int(data.get("volume", sound.volume)))
    except (ValueError, RuntimeError, OSError) as error:
        sound.error = str(error)
        logger.warning("sound command %s failed: %s", action, error)
    await send("sound_status", sound.status())
