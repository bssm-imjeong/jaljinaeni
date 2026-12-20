"""아케이드 버튼, 알림 LED, 깃발(서보), 부저, 종이 센서, 안내음 (docs/DEVICE.md 2장 핀 맵, 3장 동작)

| 부품 | GPIO(BCM) | 물리 핀 |
|---|---|---|
| 서보 (깃발) 신호 | 18 | 12 |
| LED (알림등) | 23 | 16 |
| 부저 (액티브) | 24 | 18 |
| 버튼 "고마워" | 5 | 29 |
| 버튼 "사랑해" | 6 | 31 |
| 버튼 "보고싶어" | 13 | 33 |
| 적외선 센서 DO | 17 | 11 |

- 버튼 반대쪽 단자는 GND. 내부 풀업을 쓴다.
- gpiozero + lgpio (GPIOZERO_PIN_FACTORY=lgpio). RPi.GPIO는 쓰지 않는다.
- MOCK_HARDWARE=1이거나 gpiozero가 없으면(노트북) GPIO 없이 로그만 찍는다. 소리는 그래도 낸다.
- 부품 하나가 안 잡혀도(배선 전 등) 나머지는 그대로 쓴다.

동작
- 편지를 받음 → 깃발 올림 → LED 켬 → 부저 두 번 → 안내음 letter_from_<보낸 사람>(없으면 letter_arrived). 인쇄와 동시에 한다
- 편지 인쇄 완료 → 종이 센서 지켜보기 시작
- 버튼 누름 → 서버로 답장(controller) → 부저 한 번 → 안 읽은 편지가 없으면 깃발 내림, LED 끔 → 안내음 reply_<코드>
- 안 읽은 편지가 없을 때 답장 버튼 → 보내지 않음 → 안내음 no_letter ("아직 온 편지가 없어요")
- 종이를 꺼냄(센서) → 서버로 read(source: sensor) → 깃발 내림, LED 끔 → 안내음 read_done
- 안내음 파일: device/assets/sounds/<이름>.mp3 (mpg123) 또는 .wav (aplay). 없으면 조용히 넘어간다.
  출력 장치는 .env의 SOUND_DEVICE (예: hw:0,0). 비우면 기본 출력.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from agent.controller import PRESS_IGNORED, PRESS_NO_LETTER, MailboxController
from agent.sender_voice import SenderVoiceCache

logger = logging.getLogger(__name__)

SOUNDS_DIR = Path(__file__).resolve().parent.parent / "assets" / "sounds"
# 서버에서 받은 보낸 사람 이름 안내음 (agent/sender_voice.py)
SOUNDS_CACHE_DIR = SOUNDS_DIR / "cache"
# 안내음을 틀 차례인데 이름 안내음을 아직 받는 중이면 이만큼만 기다린다(초)
SENDER_VOICE_WAIT_SECONDS = 3.0

BUTTON_PINS = {"thanks": 5, "love": 6, "miss": 13}
LED_PIN = 23
FLAG_PIN = 18
BUZZER_PIN = 24
PAPER_SENSOR_PIN = 17
# 손이 떨려서 두 번 눌리는 것을 막는다 (초). 3초 쿨다운은 controller가 따로 한다
BUTTON_BOUNCE_SECONDS = 0.1

SOUND_LETTER_ARRIVED = "letter_arrived"
# 보낸 사람 이름을 읽어 주는 안내음: letter_from_<이름>.mp3 ("<이름>님에게서 편지가 왔어요"). 없으면 letter_arrived
SOUND_LETTER_FROM_PREFIX = "letter_from_"
SOUND_REPLY = {"thanks": "reply_thanks", "love": "reply_love", "miss": "reply_miss"}
SOUND_READ = "read_done"
SOUND_NO_LETTER = "no_letter"



def sound_name_for_sender(sender_name: Any) -> str:
    """보낸 사람 이름 → 안내음 파일 이름. 글자·숫자만 남긴다 (경로 문자 차단). 비면 ""."""
    if not isinstance(sender_name, str):
        return ""
    cleaned = re.sub(r"[^\w]", "", sender_name)
    return f"{SOUND_LETTER_FROM_PREFIX}{cleaned}" if cleaned else ""


# 서보는 움직인 뒤 신호를 끊어야 떨지 않는다 (lgpio는 소프트웨어 PWM). 움직일 시간을 기다린 뒤 끊는다
FLAG_MOVE_SECONDS = 0.6
# 부저: 편지가 오면 짧게 두 번, 버튼을 누르면 짧게 한 번
BUZZER_ARRIVED_BEEPS = 2
BUZZER_PRESSED_BEEPS = 1
BUZZER_BEEP_SECONDS = 0.15
# 부저가 끝난 뒤 안내음을 튼다 (겹치면 음성이 잘 안 들린다)
BUZZER_TO_VOICE_DELAY = 0.4

# 종이 센서 (docs/DEVICE.md 3장 "종이를 꺼냈을 때")
PAPER_WATCH_DELAY_SECONDS = 2.0  # 인쇄가 끝나고 이만큼 지난 뒤부터 본다 (종이가 다 나올 시간)
PAPER_GONE_SECONDS = 1.0  # 종이가 보이다가 이만큼 안 보이면 꺼낸 것이다
PAPER_GIVE_UP_SECONDS = 15.0  # 그동안 종이가 한 번도 안 보이면(말려서 센서를 벗어남) 센서 판단을 포기한다
PAPER_POLL_SECONDS = 0.1


class PromptPlayer:
    """미리 만든 안내음을 하나씩 재생한다. 앞의 소리가 나오는 중이면 끊고 새로 튼다."""

    def __init__(self, folder: Path = SOUNDS_DIR, device: str | None = None) -> None:
        self.folder = folder
        self.device = device if device is not None else os.getenv("SOUND_DEVICE", "").strip()
        self._proc: subprocess.Popen[bytes] | None = None

    def find(self, name: str) -> Path | None:
        # 직접 넣은 파일(folder)이 서버에서 받은 파일(cache)보다 먼저다
        if not name:
            return None
        for folder in (self.folder, self.folder / "cache"):
            for ext in (".mp3", ".wav"):
                path = folder / f"{name}{ext}"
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

    async def finished_ok(self, timeout: float = 15.0) -> bool:
        """방금 튼 소리가 오류 없이 끝났는지. 스피커 장치를 못 열면 aplay·mpg123이 오류로 끝난다."""
        proc = self._proc
        if proc is None:
            return False
        try:
            return await asyncio.to_thread(proc.wait, timeout) == 0
        except subprocess.TimeoutExpired:
            return False

    def stop(self) -> None:
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None


class PaperRemovalWatcher:
    """종이 센서 값으로 "종이를 꺼냈다"를 판단한다. GPIO 없이 시각과 센서 값만으로 돈다 (테스트하기 쉽게).

    1. arm(now): 편지 인쇄가 끝났을 때 부른다.
    2. update(now, paper_seen): 센서를 읽을 때마다 부른다. 꺼냈다고 판단하면 True를 돌려주고 멈춘다.
    - 인쇄 후 PAPER_WATCH_DELAY_SECONDS 동안은 보지 않는다 (종이가 아직 나오는 중일 수 있다).
    - 종이가 보이다가 PAPER_GONE_SECONDS 넘게 계속 안 보이면 꺼낸 것이다. 잠깐 흔들려서 안 보인 건 무시한다.
    - PAPER_GIVE_UP_SECONDS 동안 종이를 한 번도 못 봤으면 포기한다. 그때는 버튼 읽음만 쓴다.
    """

    def __init__(
        self,
        watch_delay: float = PAPER_WATCH_DELAY_SECONDS,
        gone_seconds: float = PAPER_GONE_SECONDS,
        give_up_seconds: float = PAPER_GIVE_UP_SECONDS,
    ) -> None:
        self._watch_delay = watch_delay
        self._gone_seconds = gone_seconds
        self._give_up_seconds = give_up_seconds
        self._armed_at: float | None = None
        self._seen = False
        self._gone_since: float | None = None

    @property
    def armed(self) -> bool:
        return self._armed_at is not None

    def arm(self, now: float) -> None:
        self._armed_at = now
        self._seen = False
        self._gone_since = None

    def disarm(self) -> None:
        self._armed_at = None

    def update(self, now: float, paper_seen: bool) -> bool:
        if self._armed_at is None or now - self._armed_at < self._watch_delay:
            return False
        if paper_seen:
            self._seen = True
            self._gone_since = None
            return False
        if not self._seen:
            if now - self._armed_at >= self._watch_delay + self._give_up_seconds:
                logger.info("paper never seen by sensor; using button read only")
                self.disarm()
            return False
        if self._gone_since is None:
            self._gone_since = now
        if now - self._gone_since >= self._gone_seconds:
            self.disarm()
            return True
        return False


class Flag:
    """깃발 서보. 올리고 내린 뒤 신호를 끊는다 (docs/DEVICE.md 5장)."""

    def __init__(self, servo: Any, up_angle: int, down_angle: int) -> None:
        self._servo = servo
        self._up_angle = up_angle
        self._down_angle = down_angle
        self._is_up: bool | None = None

    async def move(self, up: bool) -> None:
        if self._is_up == up:
            return
        self._is_up = up
        self._servo.angle = self._up_angle if up else self._down_angle
        await asyncio.sleep(FLAG_MOVE_SECONDS)
        self._servo.detach()

    def close(self) -> None:
        self._servo.close()


class MailboxHardware:
    """controller에 버튼·LED·소리를 붙인다. `attach()`는 이벤트 루프 안에서 부른다."""

    def __init__(
        self,
        controller: MailboxController,
        use_gpio: bool,
        sounds: PromptPlayer | None = None,
        flag_up_angle: int = 90,
        flag_down_angle: int = 0,
        paper_sensor_active_low: bool = True,
        clock: Callable[[], float] = time.monotonic,
        voice_cache: SenderVoiceCache | None = None,
    ) -> None:
        self._controller = controller
        self._voice_cache = voice_cache
        self._use_gpio = use_gpio
        self._sounds = sounds or PromptPlayer()
        self._flag_up_angle = flag_up_angle
        self._flag_down_angle = flag_down_angle
        self._paper_sensor_active_low = paper_sensor_active_low
        self._clock = clock
        self._loop: asyncio.AbstractEventLoop | None = None
        # GPIO 장치. 없으면(노트북, 배선 전) None이고 로그만 찍는다
        self._led: Any = None
        self._flag: Flag | None = None
        self._buzzer: Any = None
        self._paper_sensor: Any = None
        self._buttons: list[Any] = []
        self.paper_watcher = PaperRemovalWatcher()
        self._paper_task: asyncio.Task[None] | None = None
        # 편지 도착 알림. 끝날 때까지 참조를 들고 있어야 중간에 사라지지 않는다
        self._announce_tasks: set[asyncio.Task[bool]] = set()

    def attach(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._controller.on_letter_printed = self._on_letter_printed
        self._controller.on_letter_received = self._on_letter_received
        self._controller.on_pressed = self._on_pressed
        if self._use_gpio:
            self._setup_gpio()
        else:
            logger.info("gpio disabled (MOCK_HARDWARE=1); buttons only on screen")
        if self._paper_sensor is not None:
            self._paper_task = asyncio.create_task(self.watch_paper())

    def _setup_gpio(self) -> None:
        try:
            from gpiozero import LED, AngularServo, Button, Buzzer, DigitalInputDevice
        except ImportError:
            logger.warning("gpiozero not installed; gpio disabled")
            return
        # 부품마다 따로 연다. 하나가 실패해도(배선 전, 권한 없음 등) 나머지와 화면 버튼은 계속 쓴다.
        self._led = self._open("led", lambda: LED(LED_PIN))
        servo = self._open(
            "flag servo",
            lambda: AngularServo(FLAG_PIN, min_angle=0, max_angle=180, min_pulse_width=0.0005, max_pulse_width=0.0024),
        )
        if servo is not None:
            self._flag = Flag(servo, self._flag_up_angle, self._flag_down_angle)
        self._buzzer = self._open("buzzer", lambda: Buzzer(BUZZER_PIN))
        # HW-511은 종이(장애물)를 보면 DO가 LOW다. 풀업은 모듈에 있어서 끈다
        self._paper_sensor = self._open(
            "paper sensor",
            lambda: DigitalInputDevice(
                PAPER_SENSOR_PIN, pull_up=None, active_state=not self._paper_sensor_active_low
            ),
        )
        for reply, pin in BUTTON_PINS.items():
            button = self._open(f"button {reply}", lambda pin=pin: Button(pin, pull_up=True, bounce_time=BUTTON_BOUNCE_SECONDS))
            if button is not None:
                button.when_pressed = lambda reply=reply: self._from_gpio_thread(reply)
                self._buttons.append(button)
        logger.info(
            "gpio ready: buttons %s, led %d, flag %d, buzzer %d, paper sensor %d",
            BUTTON_PINS, LED_PIN, FLAG_PIN, BUZZER_PIN, PAPER_SENSOR_PIN,
        )

    @staticmethod
    def _open(name: str, factory: Callable[[], Any]) -> Any:
        try:
            return factory()
        except Exception:
            logger.exception("gpio %s setup failed; continuing without it", name)
            return None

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

    async def set_flag(self, up: bool) -> None:
        if self._flag is None:
            logger.info("flag %s", "up" if up else "down")
            return
        try:
            await self._flag.move(up)
        except Exception:
            logger.exception("flag move failed")

    def beep(self, times: int) -> None:
        if self._buzzer is None:
            logger.info("buzzer beep x%d", times)
            return
        # background=True라서 기다리지 않고 바로 돌아온다
        self._buzzer.beep(on_time=BUZZER_BEEP_SECONDS, off_time=BUZZER_BEEP_SECONDS, n=times, background=True)

    async def _show_no_letter_if_all_read(self) -> None:
        """안 읽은 편지가 없으면 깃발을 내리고 LED를 끈다."""
        if self._controller.has_unread:
            return
        self.paper_watcher.disarm()
        self.set_led(False)
        await self.set_flag(False)

    async def _announce_letter(self, data: dict[str, Any]) -> bool:
        """깃발·LED·부저·안내음으로 알린다. 안내음을 틀었으면 True"""
        # docs/DEVICE.md 3장: 깃발 올림, LED 켬, 부저, 음성 순서
        await self.set_flag(True)
        self.set_led(True)
        self.beep(BUZZER_ARRIVED_BEEPS)
        if self._buzzer is not None:
            # 부저 소리가 끝난 뒤 음성을 낸다. 부저가 없으면 바로 낸다
            await asyncio.sleep(BUZZER_TO_VOICE_DELAY)
        sender_sound = sound_name_for_sender(data.get("sender_name"))
        if self._voice_cache is not None and self._sounds.find(sender_sound) is None:
            await self._voice_cache.wait(sender_sound, SENDER_VOICE_WAIT_SECONDS)
        if not self._controller.has_unread:
            # 알리는 사이에 이미 읽거나 답장했다. 답장 안내음을 끊지 않고, 올린 깃발은 다시 내린다
            await self._show_no_letter_if_all_read()
            return False
        return self._sounds.play(self._letter_sound(data))

    async def _on_letter_printed(self, data: dict[str, Any]) -> None:
        # 시연 편지(종이 없이 화면에만 나옴)는 센서로 볼 종이가 없다
        if self._paper_sensor is not None and not data.get("demo"):
            self.paper_watcher.arm(self._clock())

    def connected_parts(self) -> dict[str, bool]:
        """GPIO 부품별로 핀을 열었는지. 선이 빠진 것까지는 알 수 없다."""
        return {
            "flag": self._flag is not None,
            "led": self._led is not None,
            "buzzer": self._buzzer is not None,
            "buttons": len(self._buttons) == len(BUTTON_PINS),
        }

    async def announce_test_letter(self, data: dict[str, Any]) -> bool:
        """편지가 온 것처럼 알린다 (관리자 테스트). 안내음이 끝까지 나왔으면 True"""
        return await self._announce_letter(data) and await self._sounds.finished_ok()

    async def settle_after_test(self) -> None:
        await self._show_no_letter_if_all_read()

    def _on_letter_received(self, data: dict[str, Any]) -> None:
        """편지를 받자마자 알린다. 인쇄가 기다리지 않게 따로 돌린다."""
        if self._voice_cache is not None:
            self._voice_cache.prefetch(sound_name_for_sender(data.get("sender_name")), data)
        task = asyncio.create_task(self._announce_letter(data))
        self._announce_tasks.add(task)
        task.add_done_callback(self._announce_done)

    def _announce_done(self, task: asyncio.Task[bool]) -> None:
        self._announce_tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            logger.error("letter announcement failed", exc_info=task.exception())

    def _letter_sound(self, data: dict[str, Any]) -> str:
        """보낸 사람 이름 안내음이 있으면 그것, 없으면 기본 도착 안내음."""
        name = sound_name_for_sender(data.get("sender_name"))
        if name and self._sounds.find(name) is not None:
            return name
        return SOUND_LETTER_ARRIVED

    async def _on_pressed(self, label: str) -> None:
        if label == PRESS_NO_LETTER:
            # 편지가 없을 때 답장 버튼: 안내음만. 부저·깃발·LED는 그대로
            self._sounds.play(SOUND_NO_LETTER)
            return
        if label.startswith("quick_reply:"):
            self.beep(BUZZER_PRESSED_BEEPS)
            self._sounds.play(SOUND_REPLY.get(label.split(":", 1)[1], ""))
        else:
            self._sounds.play(SOUND_READ)
        await self._show_no_letter_if_all_read()

    def paper_seen(self) -> bool:
        return bool(self._paper_sensor is not None and self._paper_sensor.is_active)

    async def watch_paper(self) -> None:
        """종이 센서를 계속 읽다가, 인쇄한 종이를 꺼내면 read(source: sensor)를 보낸다."""
        while True:
            await asyncio.sleep(PAPER_POLL_SECONDS)
            if not self.paper_watcher.armed:
                continue
            try:
                removed = self.paper_watcher.update(self._clock(), self.paper_seen())
            except Exception:
                logger.exception("paper sensor read failed")
                continue
            if removed:
                await self.paper_removed()

    async def paper_removed(self) -> None:
        logger.info("paper taken out (sensor); sending read")
        result = await self._controller.press_read(source="sensor")
        if result == PRESS_IGNORED:
            # 방금 버튼으로 답장해서 이미 읽음이 갔다
            logger.info("sensor read ignored (cooldown)")

    def close(self) -> None:
        if self._paper_task is not None:
            self._paper_task.cancel()
        self._sounds.stop()
        for device in [*self._buttons, self._led, self._flag, self._buzzer, self._paper_sensor]:
            if device is not None:
                device.close()
