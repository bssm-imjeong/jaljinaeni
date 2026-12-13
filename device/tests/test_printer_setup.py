"""관리자 페이지 프린터 설정: printer_command → lpadmin → 프린터 교체 → printer_status"""

import json
import subprocess

import pytest

from agent.config import _apply_saved_printer_settings, load_config
from agent.printer import CupsPrinter, FilePrinter
from agent.printer_setup import PrinterSetup, lpadmin_args, load_printer_settings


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
