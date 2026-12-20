import asyncio

import pytest

from agent import hardware
from agent.controller import MailboxController
from agent.hardware import MailboxHardware, PaperRemovalWatcher, sound_name_for_sender
from agent.printer import PrintResult


# ---------- 종이 꺼냄 판단 (GPIO 없이 시각과 센서 값만) ----------


def _watcher():
    return PaperRemovalWatcher(watch_delay=2.0, gone_seconds=1.0, give_up_seconds=15.0)


def test_paper_removed_after_seen_then_gone_for_one_second():
    watcher = _watcher()
    watcher.arm(0.0)

    assert watcher.update(2.5, paper_seen=True) is False
    assert watcher.update(3.0, paper_seen=False) is False  # 막 안 보이기 시작함
    assert watcher.update(3.9, paper_seen=False) is False  # 아직 1초가 안 됨
    assert watcher.update(4.0, paper_seen=False) is True
    assert watcher.armed is False


def test_ignores_sensor_right_after_printing():
    watcher = _watcher()
    watcher.arm(0.0)

    # 인쇄 직후 2초는 종이가 나오는 중이라 보지 않는다.
    assert watcher.update(0.5, paper_seen=True) is False
    assert watcher.update(1.0, paper_seen=False) is False
    assert watcher.update(1.9, paper_seen=False) is False
    assert watcher.armed is True


def test_short_flicker_is_not_removal():
    watcher = _watcher()
    watcher.arm(0.0)
    watcher.update(2.0, paper_seen=True)

    assert watcher.update(2.5, paper_seen=False) is False
    assert watcher.update(3.0, paper_seen=True) is False  # 종이가 흔들려서 잠깐 안 보였을 뿐
    assert watcher.update(3.8, paper_seen=False) is False
    assert watcher.update(4.5, paper_seen=False) is False
    assert watcher.update(4.8, paper_seen=False) is True


def test_gives_up_when_paper_is_never_seen():
    watcher = _watcher()
    watcher.arm(0.0)

    assert watcher.update(10.0, paper_seen=False) is False
    assert watcher.armed is True
    assert watcher.update(17.0, paper_seen=False) is False
    assert watcher.armed is False


def test_not_armed_does_nothing():
    watcher = _watcher()

    assert watcher.update(5.0, paper_seen=False) is False


# ---------- 깃발, LED, 부저, 소리 순서 ----------


class FakePrinter:
    def is_ready(self):
        return True

    def print_image(self, image):
        return PrintResult.success()


class Recorder:
    def __init__(self):
        self.sent = []

    async def __call__(self, event, data, buffer_if_offline=False):
        self.sent.append((event, data))
        return True


class FakeSounds:
    def __init__(self, log, files=()):
        self.log = log
        self.files = set(files)

    def find(self, name):
        return name if name in self.files else None

    def play(self, name):
        self.log.append(("sound", name))
        return True

    def stop(self):
        pass


class FakeLed:
    def __init__(self, log):
        self.log = log

    def on(self):
        self.log.append(("led", "on"))

    def off(self):
        self.log.append(("led", "off"))

    def close(self):
        pass


class FakeFlag:
    def __init__(self, log):
        self.log = log

    async def move(self, up):
        self.log.append(("flag", "up" if up else "down"))

    def close(self):
        pass


class FakeBuzzer:
    def __init__(self, log):
        self.log = log

    def beep(self, on_time, off_time, n, background):
        self.log.append(("beep", n))

    def close(self):
        pass


class FakeSensor:
    def __init__(self):
        self.is_active = True

    def close(self):
        pass


@pytest.fixture
def mailbox(monkeypatch):
    monkeypatch.setattr(hardware, "BUZZER_TO_VOICE_DELAY", 0)
    log = []
    controller = MailboxController(FakePrinter(), retry_delay=0)
    sender = Recorder()
    controller.attach_sender(sender)
    now = [100.0]
    device = MailboxHardware(controller, use_gpio=False, sounds=FakeSounds(log), clock=lambda: now[0])
    device._led = FakeLed(log)
    device._flag = FakeFlag(log)
    device._buzzer = FakeBuzzer(log)
    device._paper_sensor = FakeSensor()
    controller.on_letter_received = device._on_letter_received
    controller.on_letter_printed = device._on_letter_printed
    controller.on_pressed = device._on_pressed
    return controller, device, sender, log, now


def _letter(letter_id=1):
    return {"id": letter_id, "type": "text", "sender_name": "도윤", "content": "안녕", "created_at": "2026-12-07T00:00:00Z"}


async def _announced():
    """따로 도는 도착 알림(_announce_letter)이 끝날 때까지 기다린다."""
    await asyncio.sleep(0.02)


async def _print(controller, letter):
    # 받아서 인쇄가 끝날 때까지 (run_print_worker와 같은 순서)
    await controller._enqueue_letter(letter)
    await _announced()
    data = await controller._queue.get()
    await controller._print_with_retry(data)
    controller._waiting_ids.discard(data["id"])


async def test_letter_arrival_raises_flag_then_led_buzzer_voice(mailbox):
    controller, device, sender, log, _ = mailbox

    await _print(controller, _letter())

    assert log == [("flag", "up"), ("led", "on"), ("beep", 2), ("sound", "letter_arrived")]
    assert device.paper_watcher.armed is True
    assert ("printed", {"letter_id": 1}) in sender.sent


async def test_paper_taken_out_sends_sensor_read_and_resets(mailbox):
    controller, device, sender, log, _ = mailbox
    await _print(controller, _letter())
    log.clear()

    await device.paper_removed()

    assert ("read", {"source": "sensor"}) in sender.sent
    assert log == [("sound", "read_done"), ("led", "off"), ("flag", "down")]
    assert controller.has_unread is False


async def test_button_reply_beeps_once_and_lowers_flag(mailbox):
    controller, device, sender, log, _ = mailbox
    await _print(controller, _letter())
    log.clear()

    await device.press("love")

    assert ("quick_reply", {"reply": "love"}) in sender.sent
    assert log == [("beep", 1), ("sound", "reply_love"), ("led", "off"), ("flag", "down")]
    # 버튼으로 읽음이 갔으니 센서는 더 보지 않는다.
    assert device.paper_watcher.armed is False


async def test_demo_letter_does_not_watch_paper(mailbox):
    controller, device, _, _, _ = mailbox

    await _print(controller, {**_letter(), "demo": True})

    assert device.paper_watcher.armed is False


async def test_without_gpio_devices_only_logs(monkeypatch):
    monkeypatch.setattr(hardware, "BUZZER_TO_VOICE_DELAY", 0)
    log = []
    controller = MailboxController(FakePrinter(), retry_delay=0)
    controller.attach_sender(Recorder())
    device = MailboxHardware(controller, use_gpio=False, sounds=FakeSounds(log))
    controller.on_letter_received = device._on_letter_received
    controller.on_letter_printed = device._on_letter_printed

    await _print(controller, _letter())

    # 노트북(MOCK_HARDWARE=1): 깃발·LED·부저는 로그만, 소리는 낸다. 센서가 없으니 지켜보지 않는다.
    assert log == [("sound", "letter_arrived")]
    assert device.paper_watcher.armed is False


async def test_flag_detaches_after_moving(monkeypatch):
    monkeypatch.setattr(hardware, "FLAG_MOVE_SECONDS", 0)

    class Servo:
        def __init__(self):
            self.calls = []

        @property
        def angle(self):
            return None

        @angle.setter
        def angle(self, value):
            self.calls.append(("angle", value))

        def detach(self):
            self.calls.append(("detach",))

    servo = Servo()
    flag = hardware.Flag(servo, up_angle=80, down_angle=5)

    await flag.move(True)
    await flag.move(True)  # 이미 올라가 있으면 다시 움직이지 않는다
    await flag.move(False)

    assert servo.calls == [("angle", 80), ("detach",), ("angle", 5), ("detach",)]


async def test_watch_loop_sends_read_when_sensor_stops_seeing_paper(mailbox, monkeypatch):
    monkeypatch.setattr(hardware, "PAPER_POLL_SECONDS", 0.01)
    controller, device, sender, _, now = mailbox
    device.paper_watcher = PaperRemovalWatcher(watch_delay=0, gone_seconds=0.5, give_up_seconds=15)
    await _print(controller, _letter())
    task = asyncio.create_task(device.watch_paper())

    await asyncio.sleep(0.05)  # 센서가 종이를 본다
    device._paper_sensor.is_active = False  # 종이를 꺼냄
    now[0] += 0.1
    await asyncio.sleep(0.05)  # 안 보이기 시작한 시각을 잰다
    now[0] += 1.0
    await asyncio.sleep(0.05)  # 1초 넘게 안 보임 → 꺼냄
    task.cancel()

    assert ("read", {"source": "sensor"}) in sender.sent


async def test_arcade_reply_right_after_paper_taken_out_is_sent(mailbox):
    # 종이를 꺼내자마자(센서 읽음) 아케이드 버튼을 눌러도 답장이 가고 부저가 울린다.
    controller, device, sender, log, _ = mailbox
    await _print(controller, _letter())
    await device.paper_removed()
    log.clear()

    await device.press("thanks")

    assert ("quick_reply", {"reply": "thanks"}) in sender.sent
    assert ("beep", 1) in log


def test_sound_name_for_sender():
    assert sound_name_for_sender("도윤") == "letter_from_도윤"
    assert sound_name_for_sender("BSSM 1") == "letter_from_BSSM1"
    assert sound_name_for_sender("../x") == "letter_from_x"
    assert sound_name_for_sender("") == ""
    assert sound_name_for_sender(None) == ""


async def test_letter_from_sender_sound_when_file_exists(mailbox):
    controller, device, sender, log, now = mailbox
    device._sounds = FakeSounds(log, files={"letter_from_도윤"})

    await _print(controller, _letter())

    assert log == [("flag", "up"), ("led", "on"), ("beep", 2), ("sound", "letter_from_도윤")]


class FakeVoiceCache:
    def __init__(self, log):
        self.log = log

    def prefetch(self, sound_name, data):
        self.log.append(("prefetch", sound_name, data.get("sender_voice_url")))

    async def wait(self, sound_name, timeout):
        self.log.append(("wait", sound_name))


async def test_sender_voice_prefetched_before_print_and_awaited(mailbox):
    controller, device, sender, log, now = mailbox
    device._voice_cache = FakeVoiceCache(log)
    letter = {**_letter(), "sender_voice_url": "/api/voices/abc"}

    await _print(controller, letter)

    assert log[0] == ("prefetch", "letter_from_도윤", "/api/voices/abc")
    assert ("wait", "letter_from_도윤") in log
    # 파일이 없으면 기본 안내음
    assert log[-1] == ("sound", "letter_arrived")


def test_prompt_player_finds_cache_folder(tmp_path):
    (tmp_path / "cache").mkdir()
    (tmp_path / "cache" / "letter_from_도윤.wav").write_bytes(b"x")
    player = hardware.PromptPlayer(folder=tmp_path, device="")

    assert player.find("letter_from_도윤") == tmp_path / "cache" / "letter_from_도윤.wav"
    assert player.find("") is None


async def test_arcade_reply_without_letter_plays_no_letter_only(mailbox):
    controller, device, sender, log, _ = mailbox

    result = await device.press("thanks")

    assert result == "no_letter"
    assert sender.sent == []
    # 부저·깃발·LED 없이 안내음만
    assert log == [("sound", "no_letter")]


async def test_announces_before_printing_and_watches_paper_after(mailbox):
    controller, device, sender, log, _ = mailbox

    await controller._enqueue_letter(_letter())
    await _announced()

    # 인쇄를 시작하기 전인데 벌써 알렸다
    assert log == [("flag", "up"), ("led", "on"), ("beep", 2), ("sound", "letter_arrived")]
    assert sender.sent == []
    assert device.paper_watcher.armed is False

    log.clear()
    await controller._print_with_retry(await controller._queue.get())
    assert log == []
    assert device.paper_watcher.armed is True


async def test_failed_letter_is_not_announced_again(mailbox):
    controller, device, sender, log, _ = mailbox
    letter = _letter()
    await controller._enqueue_letter(letter)
    await _announced()
    controller._waiting_ids.discard(1)
    controller._failed_letters[1] = await controller._queue.get()
    log.clear()

    await controller.retry_failed_letters()
    await _announced()

    assert log == []


async def test_reply_before_voice_keeps_reply_sound(mailbox):
    controller, device, sender, log, _ = mailbox

    class SlowVoiceCache(FakeVoiceCache):
        async def wait(self, sound_name, timeout):
            await device.press("love")

    device._voice_cache = SlowVoiceCache(log)
    await controller._enqueue_letter(_letter())
    await _announced()

    sounds = [entry for entry in log if entry[0] == "sound"]
    assert sounds == [("sound", "reply_love")]
    assert log[-1] == ("flag", "down")
