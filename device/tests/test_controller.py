import asyncio

import pytest

from agent.controller import MailboxController
from agent.printer import PrintResult
from agent.render import FontNotFoundError


class FakePrinter:
    def __init__(self, results=None):
        self.results = list(results or [])
        self.printed = []

    def is_ready(self):
        return True

    def print_image(self, image):
        self.printed.append(image)
        return self.results.pop(0) if self.results else PrintResult.success()


class Recorder:
    def __init__(self):
        self.sent = []

    async def __call__(self, event, data):
        self.sent.append((event, data))
        return True


def _letter(letter_id, letter_type="text"):
    return {
        "id": letter_id,
        "type": letter_type,
        "sender_name": "도윤",
        "content": "잘 지내세요?",
        "created_at": "2026-11-18T09:30:00Z",
    }


@pytest.fixture
async def running():
    tasks = []

    async def start(controller):
        tasks.append(asyncio.create_task(controller.run_print_worker()))

    yield start
    for task in tasks:
        task.cancel()


async def _drain(controller):
    await asyncio.wait_for(controller._queue.join(), 3)


async def test_prints_letters_in_order_and_sends_printed(running):
    printer, sender = FakePrinter(), Recorder()
    controller = MailboxController(printer)
    controller.attach_sender(sender)
    await running(controller)

    await controller.handle_server_event("new_letter", _letter(1))
    await controller.handle_server_event("new_letter", _letter(2, "quick"))
    await _drain(controller)

    assert len(printer.printed) == 2
    assert all(image.mode == "1" and image.width == 384 for image in printer.printed)
    assert sender.sent == [("printed", {"letter_id": 1}), ("printed", {"letter_id": 2})]


async def test_retries_then_succeeds_with_error_events(running):
    printer = FakePrinter([PrintResult.failure("printer_offline"), PrintResult.success()])
    sender = Recorder()
    controller = MailboxController(printer, retry_delay=0)
    controller.attach_sender(sender)
    await running(controller)

    await controller.handle_server_event("new_letter", _letter(7))
    await _drain(controller)

    assert sender.sent == [
        ("error", {"code": "printer_offline", "letter_id": 7, "attempts": 1, "gave_up": False}),
        ("printed", {"letter_id": 7}),
    ]


async def test_gives_up_after_three_failures_without_printed(running):
    printer = FakePrinter([PrintResult.failure("print_failed")] * 3)
    sender = Recorder()
    controller = MailboxController(printer, retry_delay=0)
    controller.attach_sender(sender)
    await running(controller)

    await controller.handle_server_event("new_letter", _letter(3))
    await _drain(controller)

    assert [event for event, _ in sender.sent] == ["error", "error", "error"]
    # 마지막 오류에만 gave_up을 붙여서 서버가 관리자 페이지용으로 저장한다.
    assert [data["gave_up"] for _, data in sender.sent] == [False, False, True]
    assert [data["attempts"] for _, data in sender.sent] == [1, 2, 3]
    assert len(printer.printed) == 3


async def test_duplicate_new_letter_is_not_printed_twice(running):
    printer, sender = FakePrinter(), Recorder()
    controller = MailboxController(printer)
    controller.attach_sender(sender)

    # 아직 큐에 있을 때 같은 편지가 또 오면 무시
    await controller.handle_server_event("new_letter", _letter(5))
    await controller.handle_server_event("new_letter", _letter(5))
    await running(controller)
    await _drain(controller)
    # 이미 찍은 편지가 재연결 때 또 오면 다시 찍지 않고 printed만 보낸다
    await controller.handle_server_event("new_letter", _letter(5))

    assert len(printer.printed) == 1
    assert sender.sent == [("printed", {"letter_id": 5}), ("printed", {"letter_id": 5})]


async def test_failed_letter_can_be_received_again_later(running):
    printer = FakePrinter([PrintResult.failure("print_failed")] * 3)
    sender = Recorder()
    controller = MailboxController(printer, retry_delay=0)
    controller.attach_sender(sender)
    await running(controller)

    await controller.handle_server_event("new_letter", _letter(9))
    await _drain(controller)
    await controller.handle_server_event("new_letter", _letter(9))  # 재연결 hello 뒤 다시 옴
    await _drain(controller)

    assert len(printer.printed) == 4
    assert sender.sent[-1] == ("printed", {"letter_id": 9})


async def test_invalid_letter_id_is_ignored(running):
    printer, sender = FakePrinter(), Recorder()
    controller = MailboxController(printer)
    controller.attach_sender(sender)
    await controller.handle_server_event("new_letter", {"content": "id 없음"})
    assert controller._queue.empty()


async def test_render_failure_is_retried_and_reported(running, monkeypatch):
    from agent import controller as controller_module

    calls = []

    def broken_render(letter, layout="receipt"):
        calls.append(letter)
        raise FontNotFoundError("No Korean font found")

    monkeypatch.setattr(controller_module, "render_letter", broken_render)
    printer, sender = FakePrinter(), Recorder()
    controller = MailboxController(printer, retry_delay=0)
    controller.attach_sender(sender)
    await running(controller)

    await controller.handle_server_event("new_letter", _letter(4))
    await _drain(controller)

    assert len(calls) == 3
    assert printer.printed == []
    assert controller.print_failed is True
    assert controller.print_error_code == "render_failed"
    assert controller.gave_up_letter_count == 1
    last_event, last_data = sender.sent[-1]
    assert last_event == "error"
    assert last_data["code"] == "render_failed"
    assert last_data["gave_up"] is True
    assert last_data["detail"] == "FontNotFoundError: No Korean font found"
    # 편지 본문은 오류 설명에 들어가지 않는다.
    assert "잘 지내세요" not in last_data["detail"]


async def test_render_recovers_after_retry_button(running, monkeypatch):
    from agent import controller as controller_module

    real_render = controller_module.render_letter
    broken = {"on": True}

    def flaky_render(letter, layout="receipt"):
        if broken["on"]:
            raise FontNotFoundError("missing")
        return real_render(letter, layout)

    monkeypatch.setattr(controller_module, "render_letter", flaky_render)
    printer, sender = FakePrinter(), Recorder()
    controller = MailboxController(printer, retry_delay=0)
    controller.attach_sender(sender)
    await running(controller)

    await controller.handle_server_event("new_letter", _letter(6))
    await _drain(controller)
    broken["on"] = False  # 폰트를 넣었다
    assert await controller.retry_failed_letters() == 1
    await _drain(controller)

    assert len(printer.printed) == 1
    assert controller.print_failed is False
    assert controller.print_error_code is None
    assert controller.gave_up_letter_count == 0
    assert sender.sent[-1] == ("printed", {"letter_id": 6})


class SleepyPrinter(FakePrinter):
    """맥이 잠든 동안은 printer_offline, 깨어나면 성공"""

    def __init__(self):
        super().__init__()
        self.awake = False

    def is_ready(self):
        return self.awake

    def print_image(self, image):
        if not self.awake:
            return PrintResult.failure("printer_offline")
        return super().print_image(image)


async def test_failed_letter_prints_by_itself_when_printer_comes_back(running):
    printer, sender = SleepyPrinter(), Recorder()
    controller = MailboxController(printer, retry_delay=0)
    controller.attach_sender(sender)
    await running(controller)
    watcher = asyncio.create_task(controller.watch_printer(interval=0.01))
    try:
        await controller.handle_server_event(
            "new_letter",
            {"id": 7, "type": "text", "sender_name": "도윤", "content": "안녕", "created_at": "2026-11-18T09:30:00Z"},
        )
        await _drain(controller)
        assert controller.gave_up_letter_count == 1
        await asyncio.sleep(0.05)
        assert printer.printed == []  # 잠든 동안은 다시 넣지 않는다

        printer.awake = True
        for _ in range(100):
            if printer.printed:
                break
            await asyncio.sleep(0.01)
        await _drain(controller)
    finally:
        watcher.cancel()

    assert len(printer.printed) == 1
    assert controller.gave_up_letter_count == 0
    assert ("printed", {"letter_id": 7}) in sender.sent
