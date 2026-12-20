"""관리자 [테스트] 버튼 (agent/self_test.py)"""

import pytest

from agent import hardware
from agent.controller import PRESS_NO_LETTER, MailboxController
from agent.hardware import MailboxHardware
from agent.printer import PrintResult
from agent.self_test import STEP_NAMES, SelfTest
from tests.test_hardware import FakeBuzzer, FakeFlag, FakeLed, FakeSounds, Recorder


class Printer:
    def __init__(self, result):
        self.result = result
        self.printed = 0

    def is_ready(self):
        return True

    def print_image(self, image):
        self.printed += 1
        return self.result


class Sounds(FakeSounds):
    def __init__(self, log, ok=True):
        super().__init__(log)
        self.ok = ok

    async def finished_ok(self):
        return self.ok


def _mailbox(monkeypatch, result=None, sound_ok=True, parts=True):
    monkeypatch.setattr(hardware, "BUZZER_TO_VOICE_DELAY", 0)
    log = []
    printer = Printer(result or PrintResult.success())
    controller = MailboxController(printer, retry_delay=0)
    sender = Recorder()
    controller.attach_sender(sender)
    device = MailboxHardware(controller, use_gpio=False, sounds=Sounds(log, sound_ok))
    controller.on_pressed = device._on_pressed
    if parts:
        device._led, device._flag, device._buzzer = FakeLed(log), FakeFlag(log), FakeBuzzer(log)
        device._buttons = [object()] * 3
    return controller, device, printer, sender, log


def _last(sender):
    return [data for event, data in sender.sent if event == "self_test_status"][-1]


async def test_all_ok_prints_once_and_goes_back_to_empty(monkeypatch):
    controller, device, printer, sender, log = _mailbox(monkeypatch)
    controller.note_screen_poll()

    await SelfTest(controller, device, show_seconds=0).run("t1", sender)

    status = _last(sender)
    assert status["test_id"] == "t1"
    assert status["running"] is False
    assert {step["name"]: step["state"] for step in status["steps"]} == dict.fromkeys(STEP_NAMES, "ok")
    assert printer.printed == 1
    assert log == [
        ("flag", "up"), ("led", "on"), ("beep", 2), ("sound", "letter_arrived"), ("led", "off"), ("flag", "down"),
    ]
    assert controller.unread_letters == []
    # 테스트 편지는 서버에 printed, read, error를 보내지 않는다
    assert {event for event, _ in sender.sent} == {"self_test_status"}


async def test_failures_are_reported_and_not_retried(monkeypatch):
    controller, device, printer, sender, _ = _mailbox(
        monkeypatch, result=PrintResult.failure("printer_offline"), sound_ok=False, parts=False
    )

    await SelfTest(controller, device, show_seconds=0).run("t1", sender)

    details = {step["name"]: step["detail"] for step in _last(sender)["steps"]}
    assert details == {
        "screen": "screen_closed",
        "printer": "printer_offline",
        "sound": "sound_failed",
        "flag": "not_connected",
        "led": "not_connected",
        "buzzer": "not_connected",
        "buttons": "not_connected",
    }
    assert printer.printed == 1
    assert controller.gave_up_letter_count == 0
    assert controller.print_failed is False


async def test_reply_during_test_is_not_sent_to_family(monkeypatch):
    controller, device, _, sender, _ = _mailbox(monkeypatch)
    results = []

    async def send(event, data, buffer_if_offline=False):
        if controller.has_unread and not results:
            results.append(await device.press("love"))
        return await sender(event, data)

    await SelfTest(controller, device, show_seconds=0).run("t1", send)

    assert results == [PRESS_NO_LETTER]
    assert "quick_reply" not in [event for event, _ in sender.sent]


async def test_real_letter_stays_after_test(monkeypatch):
    controller, device, _, sender, log = _mailbox(monkeypatch)
    letter = {"id": 1, "type": "text", "sender_name": "도윤", "content": "안녕", "created_at": "2026-12-07T00:00:00Z"}
    await controller._enqueue_letter(letter)

    await SelfTest(controller, device, show_seconds=0).run("t1", sender)

    assert [item["id"] for item in controller.unread_letters] == [1]
    assert ("flag", "down") not in log


@pytest.mark.parametrize(("command", "ok"), [("true", True), ("false", False)])
async def test_sound_failure_is_detected_from_exit_code(tmp_path, monkeypatch, command, ok):
    (tmp_path / "letter_arrived.mp3").write_bytes(b"x")
    player = hardware.PromptPlayer(folder=tmp_path, device="")
    monkeypatch.setattr(player, "command", lambda path: [command])

    assert player.play("letter_arrived") is True
    assert await player.finished_ok() is ok
