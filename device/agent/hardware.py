"""아케이드 버튼, 알림 LED, 안내음 (docs/DEVICE.md 2장 핀 맵)

| 부품 | GPIO(BCM) | 물리 핀 |
|---|---|---|
| 버튼 "고마워" | 5 | 29 |
| 버튼 "사랑해" | 6 | 31 |
| 버튼 "보고싶어" | 13 | 33 |
| LED (알림등) | 23 | 16 |

- 버튼 반대쪽 단자는 GND. 내부 풀업을 쓴다.
- gpiozero + lgpio (GPIOZERO_PIN_FACTORY=lgpio). RPi.GPIO는 쓰지 않는다.
- MOCK_HARDWARE=1이거나 gpiozero가 없으면(노트북) GPIO 없이 로그만 찍는다. 소리는 그래도 낸다.

동작
- 편지 인쇄 완료 → LED 켬 → 안내음 letter_arrived
- 버튼 누름 → 서버로 답장(controller) → LED 끔 → 안내음 reply_<코드>
- 안내음 파일: device/assets/sounds/<이름>.mp3 (mpg123) 또는 .wav (aplay). 없으면 조용히 넘어간다.
  출력 장치는 .env의 SOUND_DEVICE (예: hw:0,0). 비우면 기본 출력.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from agent.controller import PRESS_IGNORED, MailboxController

logger = logging.getLogger(__name__)

SOUNDS_DIR = Path(__file__).resolve().parent.parent / "assets" / "sounds"

BUTTON_PINS = {"thanks": 5, "love": 6, "miss": 13}
LED_PIN = 23
# 손이 떨려서 두 번 눌리는 것을 막는다 (초). 3초 쿨다운은 controller가 따로 한다
BUTTON_BOUNCE_SECONDS = 0.1

SOUND_LETTER_ARRIVED = "letter_arrived"
SOUND_REPLY = {"thanks": "reply_thanks", "love": "reply_love", "miss": "reply_miss"}
SOUND_READ = "read_done"


class PromptPlayer:
    """미리 만든 안내음을 하나씩 재생한다. 앞의 소리가 나오는 중이면 끊고 새로 튼다."""

    def __init__(self, folder: Path = SOUNDS_DIR, device: str | None = None) -> None:
        self.folder = folder
        self.device = device if device is not None else os.getenv("SOUND_DEVICE", "").strip()
        self._proc: subprocess.Popen[bytes] | None = None

    def find(self, name: str) -> Path | None:
        for ext in (".mp3", ".wav"):
            path = self.folder / f"{name}{ext}"
            if path.exists():
                return path
        return None

    def command(self, path: Path) -> list[str]:
        if path.suffix == ".wav":
            return ["aplay", "-q", *(["-D", self.device] if self.device else []), str(path)]
        return ["mpg123", "-q", *(["-o", "alsa", "-a", self.device] if self.device else []), str(path)]

    def play(self, name: str) -> bool:
        path = self.find(name)
        if path is None:
            logger.info("sound %s not found in %s; skipped", name, self.folder)
            return False
        cmd = self.command(path)
        if shutil.which(cmd[0]) is None:
            logger.warning("%s not installed; cannot play %s", cmd[0], path.name)
            return False
        self.stop()
        self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True

    def stop(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None


class MailboxHardware:
    """controller에 버튼·LED·소리를 붙인다. `attach()`는 이벤트 루프 안에서 부른다."""

    def __init__(self, controller: MailboxController, use_gpio: bool, sounds: PromptPlayer | None = None) -> None:
        self._controller = controller
        self._use_gpio = use_gpio
        self._sounds = sounds or PromptPlayer()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._led: Any = None
        self._buttons: list[Any] = []

    def attach(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._controller.on_letter_printed = self._on_letter_printed
        self._controller.on_pressed = self._on_pressed
        if self._use_gpio:
            self._setup_gpio()
        else:
            logger.info("gpio disabled (MOCK_HARDWARE=1); buttons only on screen")

    def _setup_gpio(self) -> None:
        try:
            from gpiozero import LED, Button
        except ImportError:
            logger.warning("gpiozero not installed; gpio disabled")
            return
        try:
            self._led = LED(LED_PIN)
            for reply, pin in BUTTON_PINS.items():
                button = Button(pin, pull_up=True, bounce_time=BUTTON_BOUNCE_SECONDS)
                button.when_pressed = lambda reply=reply: self._from_gpio_thread(reply)
                self._buttons.append(button)
        except Exception:
            # 핀 팩토리 없음, 권한 없음 등. 에이전트는 화면 버튼으로 계속 돈다
            logger.exception("gpio setup failed; buttons only on screen")
            return
        logger.info("gpio ready: buttons %s, led %d", BUTTON_PINS, LED_PIN)

    def _from_gpio_thread(self, reply: str) -> None:
        # gpiozero 콜백은 별도 스레드에서 불린다 → 이벤트 루프로 넘긴다
        logger.info("arcade button %s pressed", reply)
        if self._loop is not None:
            asyncio.run_coroutine_threadsafe(self.press(reply), self._loop)

    async def press(self, reply: str) -> str:
        result = await self._controller.press_quick_reply(reply)
        if result == PRESS_IGNORED:
            logger.info("arcade button %s ignored (cooldown)", reply)
        return result

    def set_led(self, on: bool) -> None:
        if self._led is None:
            logger.info("led %s", "on" if on else "off")
            return
        self._led.on() if on else self._led.off()

    async def _on_letter_printed(self, data: dict[str, Any]) -> None:
        self.set_led(True)
        self._sounds.play(SOUND_LETTER_ARRIVED)

    async def _on_pressed(self, label: str) -> None:
        self.set_led(self._controller.has_unread)
        if label.startswith("quick_reply:"):
            self._sounds.play(SOUND_REPLY.get(label.split(":", 1)[1], ""))
        else:
            self._sounds.play(SOUND_READ)

    def close(self) -> None:
        self._sounds.stop()
        for device in [*self._buttons, self._led]:
            if device is not None:
                device.close()
