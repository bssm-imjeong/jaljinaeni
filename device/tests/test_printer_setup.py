"""관리자 페이지 프린터 설정: printer_command → lpadmin → 프린터 교체 → printer_status"""

import json
import subprocess

import pytest

from agent.config import _apply_saved_print_layout, _apply_saved_printer_settings, load_config
from agent.printer import CupsPrinter, FilePrinter
from agent.printer_setup import PrinterSetup, load_print_layout, load_print_paper, lpadmin_args, load_printer_settings


class FakeRun:
    def __init__(self, returncodes=(0,)):
        self.calls = []
        self._returncodes = list(returncodes)

    def __call__(self, args, **kwargs):
        self.calls.append(args)
        code = self._returncodes.pop(0) if self._returncodes else 0
        return subprocess.CompletedProcess(args, code, stdout="", stderr="lpadmin: Forbidden" if code else "")


class Sent:
    def __init__(self):
        self.events = []

    async def __call__(self, event, data, buffer_if_offline=False):
        self.events.append((event, data))
        return True


def _setup(tmp_path, run):
    replaced = []
    setup = PrinterSetup(
        replace_printer=replaced.append,
        settings_path=tmp_path / "data" / "printer.json",
        output_dir=tmp_path / "out",
        mode="file",
        run=run,
        reachable=lambda host: host == "192.168.0.12",
    )
    return setup, replaced


CUPS = {"mode": "cups", "host": "192.168.0.12", "queue": "YXQ_HM_24_28_2"}


def test_lpadmin_args_use_list_without_shell():
    assert lpadmin_args("192.168.0.12", "YXQ_HM_24_28_2") == [
        "lpadmin", "-p", "mac_a4", "-E",
        "-v", "ipp://192.168.0.12:631/printers/YXQ_HM_24_28_2",
        "-m", "raw",
        "-o", "printer-error-policy=retry-job",
        "-o", "media-default=A4",
    ]


@pytest.mark.parametrize("host,queue", [("a;rm -rf /", "q"), ("$(reboot)", "q"), ("192.168.0.12", "q --evil"), (None, "q")])
async def test_bad_host_or_queue_is_rejected_without_lpadmin(tmp_path, host, queue):
    run, sent = FakeRun(), Sent()
    setup, replaced = _setup(tmp_path, run)

    await setup.handle_command({"mode": "cups", "host": host, "queue": queue}, sent)

    assert run.calls == []
    assert replaced == []
    event, status = sent.events[-1]
    assert event == "printer_status"
    assert status["ok"] is False and status["mode"] == "file"


async def test_success_swaps_printer_and_saves_settings(tmp_path):
    run, sent = FakeRun(), Sent()
    setup, replaced = _setup(tmp_path, run)

    await setup.handle_command(CUPS, sent)

    assert run.calls[0][0] == "lpadmin"
    assert len(replaced) == 1 and isinstance(replaced[0], CupsPrinter)
    saved = json.loads((tmp_path / "data" / "printer.json").read_text())
    assert saved == {"mode": "cups", "name": "mac_a4", "host": "192.168.0.12", "queue": "YXQ_HM_24_28_2"}
    _, status = sent.events[-1]
    assert status["ok"] is True and status["reachable"] is True and status["error"] is None
    assert status["host"] == "192.168.0.12" and status["updated_at"].endswith("Z")


async def test_lpadmin_retries_with_sudo(tmp_path):
    run, sent = FakeRun(returncodes=(1, 0)), Sent()
    setup, replaced = _setup(tmp_path, run)

    await setup.handle_command(CUPS, sent)

    assert run.calls[1][:3] == ["sudo", "-n", "lpadmin"]
    assert len(replaced) == 1


async def test_lpadmin_failure_keeps_old_printer(tmp_path):
    run, sent = FakeRun(returncodes=(1, 1)), Sent()
    setup, replaced = _setup(tmp_path, run)

    await setup.handle_command(CUPS, sent)

    assert replaced == []
    assert not (tmp_path / "data" / "printer.json").exists()
    _, status = sent.events[-1]
    assert status["ok"] is False and "Forbidden" in status["error"]
    assert setup.mode == "file"


async def test_file_mode_swaps_to_file_printer(tmp_path):
    run, sent = FakeRun(), Sent()
    setup, replaced = _setup(tmp_path, run)

    await setup.handle_command({"mode": "file"}, sent)

    assert run.calls == []
    assert isinstance(replaced[0], FilePrinter)
    assert sent.events[-1][1]["reachable"] is None


def test_saved_settings_override_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVICE_ID", "mailbox-a")
    monkeypatch.setenv("SERVER_WS_URL", "ws://localhost:8000/ws/device")
    monkeypatch.setenv("PRINTER_MODE", "file")
    path = tmp_path / "printer.json"
    path.write_text(json.dumps({"mode": "cups", "name": "mac_a4", "host": "10.0.0.5", "queue": "Q1"}))

    config = _apply_saved_printer_settings(load_config(), path)

    assert config.printer_mode == "cups"
    assert (config.printer_cups_name, config.printer_cups_host, config.printer_cups_queue) == ("mac_a4", "10.0.0.5", "Q1")


def test_broken_saved_settings_are_ignored(tmp_path):
    path = tmp_path / "printer.json"
    path.write_text(json.dumps({"mode": "cups", "host": "a;b", "queue": "Q"}))
    assert load_printer_settings(path) is None
    path.write_text("not json")
    assert load_printer_settings(path) is None


def _layout_setup(tmp_path):
    layouts = []
    setup = PrinterSetup(
        replace_printer=lambda printer: None,
        settings_path=tmp_path / "data" / "printer.json",
        output_dir=tmp_path / "out",
        mode="file",
        reachable=lambda host: False,
        set_layout=layouts.append,
        layout_path=tmp_path / "data" / "print_layout.json",
    )
    return setup, layouts


async def test_layout_command_changes_layout_saves_and_reports(tmp_path):
    setup, layouts = _layout_setup(tmp_path)
    sent = Sent()

    await setup.handle_layout_command({"layout": "a4"}, sent)

    assert layouts == ["a4"]
    assert load_print_layout(tmp_path / "data" / "print_layout.json") == "a4"
    event, status = sent.events[-1]
    assert event == "printer_status"
    assert status["layout"] == "a4" and status["ok"] is True


async def test_unknown_layout_command_keeps_previous_layout(tmp_path):
    setup, layouts = _layout_setup(tmp_path)
    sent = Sent()

    await setup.handle_layout_command({"layout": "poster"}, sent)

    assert layouts == []
    assert not (tmp_path / "data" / "print_layout.json").exists()
    status = sent.events[-1][1]
    assert status["layout"] == "receipt" and status["ok"] is False


def test_saved_layout_overrides_env(tmp_path, monkeypatch):
    path = tmp_path / "print_layout.json"
    path.write_text(json.dumps({"layout": "a4"}), encoding="utf-8")
    monkeypatch.setenv("DEVICE_ID", "mailbox-a")
    monkeypatch.setenv("SERVER_WS_URL", "ws://localhost:8000/ws/device")
    monkeypatch.setenv("PRINT_LAYOUT", "receipt")
    config = _apply_saved_print_layout(load_config(), path)
    assert config.print_layout == "a4"


def test_broken_layout_file_is_ignored(tmp_path):
    path = tmp_path / "print_layout.json"
    path.write_text("{broken", encoding="utf-8")
    assert load_print_layout(path) is None


async def test_reachability_change_sends_status_once(tmp_path):
    import asyncio

    state = {"up": True}
    setup = PrinterSetup(
        replace_printer=lambda printer: None,
        settings_path=tmp_path / "printer.json",
        output_dir=tmp_path / "out",
        mode="cups",
        host="10.0.0.2",
        queue="Q",
        reachable=lambda host: state["up"],
    )
    sent = Sent()
    await setup.send_status(sent)  # hello 직후처럼 한 번 알림
    watcher = asyncio.create_task(setup.watch_reachability(sent, interval=0.01))
    try:
        await asyncio.sleep(0.05)
        assert len(sent.events) == 1  # 그대로면 더 안 보낸다
        state["up"] = False
        await asyncio.sleep(0.05)
    finally:
        watcher.cancel()

    assert len(sent.events) == 2
    assert sent.events[-1][1]["reachable"] is False


async def test_paper_command_swaps_cups_printer_and_saves(tmp_path):
    replaced = []
    setup = PrinterSetup(
        replace_printer=replaced.append,
        settings_path=tmp_path / "printer.json",
        output_dir=tmp_path / "out",
        mode="cups",
        host="10.0.0.2",
        queue="Q",
        reachable=lambda host: True,
        layout_path=tmp_path / "print_layout.json",
    )
    sent = Sent()

    await setup.handle_layout_command({"layout": "a4", "paper": "roll"}, sent)

    assert isinstance(replaced[-1], CupsPrinter) and replaced[-1].paper == "roll"
    assert load_print_paper(tmp_path / "print_layout.json") == "roll"
    assert sent.events[-1][1]["paper"] == "roll"

    # paper 없이 크기만 바꾸면 용지는 그대로
    await setup.handle_layout_command({"layout": "receipt"}, sent)
    assert setup.paper == "roll" and len(replaced) == 1


async def test_bad_paper_is_rejected(tmp_path):
    setup, _ = _layout_setup(tmp_path)
    sent = Sent()

    await setup.handle_layout_command({"layout": "a4", "paper": "letter"}, sent)

    assert sent.events[-1][1]["ok"] is False
    assert setup.paper == "a4"
