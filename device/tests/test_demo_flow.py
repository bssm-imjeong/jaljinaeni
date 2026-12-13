"""프린터 없이 시연하는 흐름: 시연 편지 → 인쇄(가짜) → 화면 이미지 → 버튼 답장 → LED·소리"""

import asyncio

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from agent.controller import MailboxController
from agent.hardware import MailboxHardware, PromptPlayer
from agent.local_api import create_local_api
from agent.printer import (
    A4_HEIGHT_PX,
    A4_WIDTH_PX,
    CupsPrinter,
    FilePrinter,
    PrintResult,
    letter_to_a4_pages,
    save_a4_pdf,
)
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


def test_cups_options_parse():
    from agent.printer import DEFAULT_CUPS_OPTIONS, parse_cups_options

    assert parse_cups_options(None) == DEFAULT_CUPS_OPTIONS
    assert parse_cups_options(" media=A4 , print-darkness=80 ,") == ("media=A4", "print-darkness=80")
    printer = CupsPrinter("mac_a4", options=("media=A4",))
    assert printer._lp_command(__import__("pathlib").Path("/tmp/x.pdf")) == ["lp", "-d", "mac_a4", "-o", "media=A4", "/tmp/x.pdf"]


def test_cups_shared_mac_offline_does_not_call_lp(monkeypatch):
    """맥이 꺼져 있으면 lp를 부르지 않고 printer_offline (파이 lp는 맥이 꺼져도 성공을 돌려주므로)."""
    calls = []
    monkeypatch.setattr("agent.printer.shutil.which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr("agent.printer.host_reachable", lambda host: False)
    monkeypatch.setattr("agent.printer.subprocess.run", lambda *a, **k: calls.append(a))
    printer = CupsPrinter("mac_a4", host="imjemin-ui-MacBookAir.local")
    assert printer.is_ready() is False
    assert printer.print_image(Image.new("1", (384, 100), 1)).error_code == "printer_offline"
    assert calls == []


def test_cups_shared_mac_online_sends_pdf(monkeypatch, tmp_path):
    calls = []

    class Done:
        returncode = 0
        stdout = "request id is mac_a4-1"
        stderr = ""

    class Finished:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return Done() if cmd[0] == "lp" else Finished()

    monkeypatch.setattr("agent.printer.shutil.which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr("agent.printer.host_reachable", lambda host: True)
    monkeypatch.setattr("agent.printer.subprocess.run", fake_run)
    printer = CupsPrinter("mac_a4", keep_dir=tmp_path, host="192.168.123.10")
    assert printer.print_image(Image.new("1", (384, 100), 1)).ok
    assert calls[0][:3] == ["lp", "-d", "mac_a4"] and calls[0][-1].endswith(".pdf")
    assert len(list(tmp_path.glob("*.pdf"))) == 1


def test_host_reachable_parses_port(monkeypatch):
    from agent import printer as printer_module

    seen = []

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_connect(address, timeout):
        seen.append(address)
        return Conn()

    monkeypatch.setattr(printer_module.socket, "create_connection", fake_connect)
    assert printer_module.host_reachable("mac.local")
    assert printer_module.host_reachable("10.0.0.5:8631")
    assert seen == [("mac.local", 631), ("10.0.0.5", 8631)]


class FakeCups:
    """lp는 mac_a4-7을 돌려주고, lpstat은 정해진 횟수만큼 작업이 남아 있다고 답한다."""

    def __init__(self, pending_checks, held=False):
        self.calls = []
        self.pending_checks = pending_checks
        self.held = held

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)

        class Result:
            returncode = 0
            stderr = ""
            stdout = ""

        if cmd[0] == "lp":
            Result.stdout = "request id is mac_a4-7 (1 file(s))"
        elif cmd[0] == "lpstat" and self.pending_checks > 0:
            self.pending_checks -= 1
            Result.stdout = "mac_a4-7  ubuntu  1000  Sun Dec 13\n"
            if self.held:
                Result.stdout += "\tAlerts: job-hold-until-specified\n"
        return Result()


def _cups(monkeypatch, fake, timeout=10.0):
    now = [0.0]

    def fake_sleep(seconds):
        now[0] += seconds

    monkeypatch.setattr("agent.printer.shutil.which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr("agent.printer.host_reachable", lambda host: True)
    monkeypatch.setattr("agent.printer.subprocess.run", fake)
    return CupsPrinter("mac_a4", host="10.0.0.2", job_timeout=timeout, job_poll=2, sleep=fake_sleep, clock=lambda: now[0])


def test_cups_waits_until_job_leaves_queue(monkeypatch):
    fake = FakeCups(pending_checks=3)
    result = _cups(monkeypatch, fake).print_image(Image.new("1", (384, 100), 1))

    assert result.ok
    assert sum(1 for cmd in fake.calls if cmd[0] == "lpstat") == 4
    assert not any(cmd[0] == "cancel" for cmd in fake.calls)


def test_cups_job_stuck_too_long_is_cancelled_and_fails(monkeypatch):
    fake = FakeCups(pending_checks=1000)
    result = _cups(monkeypatch, fake, timeout=10).print_image(Image.new("1", (384, 100), 1))

    assert result == PrintResult.failure("printer_offline")
    assert ["cancel", "mac_a4-7"] in fake.calls
    assert ["lpstat", "-l", "-W", "not-completed", "-o", "mac_a4"] in fake.calls


def test_cups_held_job_is_cancelled_and_fails(monkeypatch):
    fake = FakeCups(pending_checks=1000, held=True)
    result = _cups(monkeypatch, fake).print_image(Image.new("1", (384, 100), 1))

    assert result == PrintResult.failure("printer_offline")
    assert ["cancel", "mac_a4-7"] in fake.calls


def test_cups_lpstat_error_is_not_treated_as_printed(monkeypatch):
    class Broken(FakeCups):
        def __call__(self, cmd, **kwargs):
            result = super().__call__(cmd, **kwargs)
            if cmd[0] == "lpstat":
                result.returncode = 1
                result.stdout = ""
            return result

    fake = Broken(pending_checks=0)
    result = _cups(monkeypatch, fake, timeout=6).print_image(Image.new("1", (384, 100), 1))

    assert result == PrintResult.failure("printer_offline")


def test_other_jobs_in_queue_do_not_block(monkeypatch):
    class OtherJob(FakeCups):
        def __call__(self, cmd, **kwargs):
            result = super().__call__(cmd, **kwargs)
            if cmd[0] == "lpstat":
                result.stdout = "mac_a4-70  ubuntu  1000  Sun Dec 13\n\tAlerts: job-hold-until-specified\n"
            return result

    result = _cups(monkeypatch, OtherJob(pending_checks=0)).print_image(Image.new("1", (384, 100), 1))

    assert result.ok


def test_roll_paper_page_is_as_long_as_the_letter(tmp_path):
    from agent.printer import ROLL_MARGIN_PX, letter_to_roll_pages, roll_media_option, save_letter_pdf

    short = Image.new("1", (384, 100), 1)
    [page] = letter_to_roll_pages(short)
    assert page.size == (A4_WIDTH_PX, 400 + ROLL_MARGIN_PX * 2)  # 4배로 키운 편지 + 위아래 여백

    a4_letter = Image.new("1", (A4_WIDTH_PX, 1000), 1)
    [page] = letter_to_roll_pages(a4_letter)
    assert page.height == 1000 + ROLL_MARGIN_PX * 2

    assert roll_media_option(1181) == "media=Custom.210x100mm"
    pages, media = save_letter_pdf(short, tmp_path / "roll.pdf", "roll")
    assert pages == 1 and media.startswith("media=Custom.210x")
    assert save_letter_pdf(short, tmp_path / "a4.pdf", "a4") == (1, None)


def test_roll_paper_replaces_a4_media_option(monkeypatch):
    fake = FakeCups(pending_checks=0)
    printer = _cups(monkeypatch, fake)
    printer.paper = "roll"

    assert printer.print_image(Image.new("1", (384, 100), 1)).ok
    lp = next(cmd for cmd in fake.calls if cmd[0] == "lp")
    options = [lp[index + 1] for index, value in enumerate(lp) if value == "-o"]
    assert "media=A4" not in options and "fit-to-page" not in options
    assert any(option.startswith("media=Custom.210x") for option in options)
