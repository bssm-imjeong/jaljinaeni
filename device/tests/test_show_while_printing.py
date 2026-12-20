"""편지는 인쇄가 끝나기를 기다리지 않고 화면에 바로 뜬다 (docs/DEVICE.md 3장)"""

import asyncio
import threading

from agent.controller import MailboxController
from agent.printer import PrintResult
from tests.test_local_api import FakeSender

LETTER = {"id": 5, "type": "text", "sender_name": "도윤", "content": "안녕하세요", "created_at": "2026-12-20T13:00:00Z"}


class SlowPrinter:
    """finish()를 부를 때까지 인쇄 중이다."""

    def __init__(self):
        self.started = threading.Event()
        self._finish = threading.Event()

    def is_ready(self):
        return True

    def print_image(self, image):
        self.started.set()
        self._finish.wait(5)
        return PrintResult.success()

    def finish(self):
        self._finish.set()


async def _start_printing(controller, printer):
    await controller.handle_server_event("new_letter", dict(LETTER))
    worker = asyncio.create_task(controller.run_print_worker())
    assert await asyncio.to_thread(printer.started.wait, 5)
    return worker


async def _finish_printing(controller, printer, worker):
    printer.finish()
    await controller._queue.join()
    worker.cancel()


def _setup(connected=True):
    printer, sender, arrived = SlowPrinter(), FakeSender(connected), []
    controller = MailboxController(printer)
    controller.attach_sender(sender)

    async def on_letter_printed(data):
        arrived.append(data["id"])

    controller.on_letter_printed = on_letter_printed
    return printer, sender, arrived, controller


async def test_letter_is_on_screen_while_printing():
    printer, sender, arrived, controller = _setup()

    worker = await _start_printing(controller, printer)
    assert [letter["id"] for letter in controller.unread_letters] == [5]
    assert controller.letter_image(5) is not None
    assert sender.sent == []

    await _finish_printing(controller, printer, worker)
    assert [letter["id"] for letter in controller.unread_letters] == [5]
    assert [event for event, _, _ in sender.sent] == ["printed"]
    assert arrived == [5]


async def test_read_while_printing_is_sent_again_after_printed():
    printer, sender, arrived, controller = _setup()
    worker = await _start_printing(controller, printer)

    await controller.press_read()
    await _finish_printing(controller, printer, worker)

    assert controller.unread_letters == []
    assert [event for event, _, _ in sender.sent] == ["read", "printed", "read"]
    assert arrived == []


async def test_reply_while_printing_marks_letter_read_after_printed():
    printer, sender, _, controller = _setup()
    worker = await _start_printing(controller, printer)

    await controller.press_quick_reply("love")
    await _finish_printing(controller, printer, worker)

    assert [event for event, _, _ in sender.sent] == ["quick_reply", "printed", "read"]


async def test_read_waits_for_printed_when_offline():
    printer, sender, _, controller = _setup(connected=False)
    worker = await _start_printing(controller, printer)
    await controller.press_read()
    await _finish_printing(controller, printer, worker)
    sender.sent.clear()

    # 다시 붙으면 서버가 printed를 못 받은 편지를 또 보낸다
    sender.connected = True
    await controller.handle_server_event("new_letter", dict(LETTER))

    assert [event for event, _, _ in sender.sent] == ["printed", "read"]
    assert controller.unread_letters == []


async def test_taking_out_earlier_paper_keeps_printing_letter_on_screen():
    printer, sender, arrived, controller = _setup()
    controller._remember_unread({**LETTER, "id": 4})
    controller._remember_printed(4)
    worker = await _start_printing(controller, printer)

    await controller.press_read(source="sensor")
    assert [letter["id"] for letter in controller.unread_letters] == [5]

    await _finish_printing(controller, printer, worker)
    assert [event for event, _, _ in sender.sent] == ["read", "printed"]
    assert arrived == [5]
