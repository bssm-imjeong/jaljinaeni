import asyncio

import pytest

from agent.controller import MailboxController
from agent.printer import PrintResult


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
        ("error", {"code": "printer_offline", "letter_id": 7}),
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
