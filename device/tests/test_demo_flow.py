"""프린터 없이 시연하는 흐름: 시연 편지 → 인쇄(가짜) → 화면 이미지 → 버튼 답장 → LED·소리"""

import asyncio

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from agent.controller import MailboxController
from agent.hardware import MailboxHardware, PromptPlayer
from agent.local_api import create_local_api
from agent.printer import A4_HEIGHT_PX, A4_WIDTH_PX, CupsPrinter, FilePrinter, letter_to_a4_pages, save_a4_pdf
from tests.test_local_api import FakeClock, FakePrinter, FakeSender

ORIGIN = "https://jal.imjemin.co.kr"


class RecordingSounds(PromptPlayer):
    def __init__(self):
        super().__init__(device="")
        self.played = []

    def play(self, name):
        self.played.append(name)
        return True


async def _drain(controller):
    worker = asyncio.create_task(controller.run_print_worker())
    await asyncio.sleep(0.2)
    worker.cancel()


@pytest.mark.asyncio
async def test_demo_letter_prints_without_telling_server_and_shows_image():
    sender, clock = FakeSender(), FakeClock()
    controller = MailboxController(FakePrinter(), clock=clock)
    controller.attach_sender(sender)
    sounds = RecordingSounds()
    hardware = MailboxHardware(controller, use_gpio=False, sounds=sounds)
    hardware.attach()
    client = TestClient(create_local_api(controller, "mailbox-a", lambda: True, (ORIGIN,)))

    letter_id = client.post("/demo/letter", json={"sender_name": "BSSM2", "content": "잘 지내?"}).json()["id"]
    await _drain(controller)

    status = client.get("/status").json()
    assert [letter["id"] for letter in status["unread_letters"]] == [letter_id]
    assert status["printer_mode"] == "file"
    image = client.get(f"/letters/{letter_id}/image")
    assert image.status_code == 200 and image.headers["content-type"] == "image/png"
    assert sender.sent == []  # 시연 편지는 printed를 보내지 않는다
    assert sounds.played == ["letter_arrived"]

    assert await hardware.press("love") == "sent"
    assert sender.sent[-1][0] == "quick_reply"
    assert sounds.played[-1] == "reply_love"
    assert controller.has_unread is False


def test_missing_image_is_404():
    controller = MailboxController(FakePrinter())
    client = TestClient(create_local_api(controller, "mailbox-a", lambda: True, (ORIGIN,)))
    assert client.get("/letters/1/image").status_code == 404


def test_a4_pages_split_long_letter(tmp_path):
    long_letter = Image.new("1", (384, 2000), 1)
    pages = letter_to_a4_pages(long_letter)
    assert len(pages) == 3
    assert all(page.size == (A4_WIDTH_PX, A4_HEIGHT_PX) for page in pages)
    assert save_a4_pdf(long_letter, tmp_path / "a.pdf") == 3
    assert (tmp_path / "a.pdf").read_bytes().startswith(b"%PDF")


def test_cups_command_and_missing_lp(monkeypatch):
    printer = CupsPrinter("lab_printer")
    assert printer._lp_command(__import__("pathlib").Path("/tmp/x.pdf"))[:3] == ["lp", "-d", "lab_printer"]
    monkeypatch.setattr("agent.printer.shutil.which", lambda name: None)
    assert printer.is_ready() is False
    assert printer.print_image(Image.new("1", (384, 100), 1)).error_code == "printer_offline"


def test_file_printer_saves_png(tmp_path):
    assert FilePrinter(tmp_path).print_image(Image.new("1", (384, 100), 1)).ok
    assert len(list(tmp_path.glob("*.png"))) == 1
