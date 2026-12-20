"""관리자 페이지에서 프린터 바꾸기 (docs/API.md printer_command / printer_status)

학교에 가면 맥 IP가 바뀐다. 파이에 ssh로 들어가지 않고 관리자 화면(/admin/printer)에서 맥 주소를 고치면
- 서버가 `printer_command {mode, host, queue}`를 보낸다.
- 여기서 CUPS 큐(mac_a4)를 `lpadmin`으로 다시 등록하고, 인쇄에 쓰는 프린터를 바꿔 끼운다.
- 설정은 device/data/printer.json에 저장해서 에이전트를 다시 켜도 유지된다 (.env보다 우선).
- 결과를 `printer_status`로 서버에 알린다. 실패하면 이전 프린터를 그대로 쓴다.

인쇄 크기(`print_layout_command {layout}`)도 여기서 바꾼다. receipt(58mm 감열지 모양) / a4(A4 한 장 꽉 차게).
device/data/print_layout.json에 저장해서 다시 켜도 유지된다 (.env PRINT_LAYOUT보다 우선).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import subprocess
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent.printer import DEFAULT_PAPER, PAPER_NARROW_57, PAPERS, CupsPrinter, FilePrinter, Printer, host_reachable
from agent.render import DEFAULT_PRINT_LAYOUT, PRINT_LAYOUTS

logger = logging.getLogger(__name__)

# 서버(admin/schemas.py)와 같은 규칙. lpadmin 인자로 들어가므로 여기서도 한 번 더 검사한다.
HOST_PATTERN = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
QUEUE_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,127}$")

# 파이에 등록하는 CUPS 큐 이름 (scripts/setup_printer.sh --mac 과 같다)
CUPS_QUEUE_NAME = "mac_a4"
LPADMIN_TIMEOUT_SECONDS = 20
# 맥에 닿는지 확인하는 간격(초). 바뀌면 printer_status를 보내 서버가 끊김 알림을 만든다
REACHABILITY_WATCH_SECONDS = 30

SendEvent = Callable[..., Awaitable[bool]]
Runner = Callable[..., subprocess.CompletedProcess]


def validate_host_and_queue(host: Any, queue: Any) -> tuple[str, str]:
    if not isinstance(host, str) or not HOST_PATTERN.fullmatch(host):
        raise ValueError("맥 주소 형식이 틀렸어요")
    if not isinstance(queue, str) or not QUEUE_PATTERN.fullmatch(queue):
        raise ValueError("큐 이름 형식이 틀렸어요")
    return host, queue


def lpadmin_args(host: str, queue: str, name: str = CUPS_QUEUE_NAME) -> list[str]:
    host, queue = validate_host_and_queue(host, queue)
    return [
        "lpadmin",
        "-p", name,
        "-E",
        "-v", f"ipp://{host}:631/printers/{queue}",
        "-m", "raw",
        "-o", "printer-error-policy=retry-job",
        "-o", "media-default=A4",
    ]


def apply_cups_queue(host: str, queue: str, name: str = CUPS_QUEUE_NAME, run: Runner = subprocess.run) -> None:
    """파이 CUPS에 맥 공유 프린터 큐를 (다시) 등록한다. 실패하면 RuntimeError.

    shell을 쓰지 않고 인자 리스트로만 부른다. lpadmin 그룹이 아니어서 거절되면
    sudoers(/etc/sudoers.d/jaljinaeni-lpadmin)에 허락된 `sudo -n lpadmin`으로 한 번 더 해 본다.
    """
    args = lpadmin_args(host, queue, name)
    result = _run(run, args)
    if result.returncode != 0:
        logger.warning("lpadmin failed (%s); retrying with sudo -n", result.returncode)
        result = _run(run, ["sudo", "-n", *args])
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[:200]
        raise RuntimeError(f"lpadmin 실패: {detail or result.returncode}")


def _run(run: Runner, args: list[str]) -> subprocess.CompletedProcess:
    try:
        return run(args, capture_output=True, text=True, timeout=LPADMIN_TIMEOUT_SECONDS, check=False)
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(args, returncode=-1, stdout="", stderr=str(error))


def load_printer_settings(path: Path) -> dict[str, Any] | None:
    """저장한 프린터 설정. 없거나 깨졌으면 None (.env 설정을 쓴다)."""
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.warning("cannot read %s; using .env printer settings", path)
        return None
    if not isinstance(data, dict) or data.get("mode") not in ("cups", "file"):
        logger.warning("%s has unknown mode; using .env printer settings", path)
        return None
    if data["mode"] == "cups":
        try:
            validate_host_and_queue(data.get("host"), data.get("queue"))
        except ValueError:
            logger.warning("%s has invalid host or queue; using .env printer settings", path)
            return None
    return data


def _read_layout_file(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.warning("cannot read %s; using .env print layout", path)
        return None
    return data if isinstance(data, dict) else None


# 폭을 나누기 전에 파이에 저장해 둔 값. 그대로 두면 A4로 돌아가므로 57mm로 읽는다.
LEGACY_PAPERS = {"narrow": PAPER_NARROW_57}


def load_print_layout(path: Path) -> str | None:
    """저장한 인쇄 크기. 없거나 깨졌으면 None (.env PRINT_LAYOUT을 쓴다)."""
    data = _read_layout_file(path)
    layout = data.get("layout") if data else None
    if data is not None and layout not in PRINT_LAYOUTS:
        logger.warning("%s has unknown layout; using .env print layout", path)
        return None
    return layout


def load_print_paper(path: Path) -> str | None:
    """저장한 용지(PAPERS). 없으면 None (.env PRINT_PAPER를 쓴다)."""
    data = _read_layout_file(path)
    paper = data.get("paper") if data else None
    paper = LEGACY_PAPERS.get(paper, paper) if isinstance(paper, str) else None
    return paper if paper in PAPERS else None


def save_printer_settings(path: Path, settings: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(settings, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


class PrinterSetup:
    """관리자 printer_command를 처리하고 printer_status를 만든다."""

    def __init__(
        self,
        replace_printer: Callable[[Printer], None],
        settings_path: Path,
        output_dir: Path,
        mode: str,
        host: str | None = None,
        queue: str | None = None,
        cups_options: tuple[str, ...] | None = None,
        run: Runner = subprocess.run,
        reachable: Callable[[str], bool] = host_reachable,
        layout: str = DEFAULT_PRINT_LAYOUT,
        set_layout: Callable[[str], None] | None = None,
        layout_path: Path | None = None,
        paper: str = DEFAULT_PAPER,
    ) -> None:
        self._replace_printer = replace_printer
        self._settings_path = settings_path
        self._output_dir = output_dir
        self._cups_options = cups_options
        self._run = run
        self._reachable = reachable
        self.mode = mode
        self._host = host
        self._queue = queue
        self._ok = True
        self._error: str | None = None
        self.layout = layout
        self._set_layout = set_layout
        # 마지막으로 서버에 알린 reachable
        self._last_reachable: bool | None = None
        self._layout_path = layout_path
        self.paper = paper

    @property
    def host(self) -> str | None:
        return self._host

    async def handle_command(self, data: dict[str, Any], send: SendEvent) -> None:
        mode = data.get("mode")
        try:
            if mode == "cups":
                host, queue = validate_host_and_queue(data.get("host"), data.get("queue"))
                await asyncio.to_thread(apply_cups_queue, host, queue, CUPS_QUEUE_NAME, self._run)
                printer: Printer = self._make_cups_printer(host)
                settings: dict[str, Any] = {"mode": "cups", "name": CUPS_QUEUE_NAME, "host": host, "queue": queue}
            elif mode == "file":
                host, queue = None, None
                printer = FilePrinter(self._output_dir)
                settings = {"mode": "file"}
            else:
                raise ValueError("인쇄 방식은 cups 또는 file이에요")
            save_printer_settings(self._settings_path, settings)
        except (ValueError, RuntimeError, OSError) as error:
            # 이전 프린터를 그대로 쓴다.
            logger.error("printer_command failed: %s", error)
            self._ok = False
            self._error = str(error)
        else:
            self._replace_printer(printer)
            self.mode, self._host, self._queue = mode, host, queue
            self._ok = True
            self._error = None
            logger.info("printer changed to %s (host=%s, queue=%s)", mode, host, queue)
        await send("printer_status", await self.status())

    async def handle_layout_command(self, data: dict[str, Any], send: SendEvent) -> None:
        """관리자 print_layout_command {layout, paper?}. 다음 편지부터 바뀐 크기·용지로 인쇄한다.

        paper가 없으면 지금 용지를 그대로 둔다. 결과는 printer_status로 알린다.
        """
        layout = data.get("layout")
        paper = data.get("paper") or self.paper
        try:
            if layout not in PRINT_LAYOUTS:
                raise ValueError("인쇄 크기는 receipt 또는 a4예요")
            if paper not in PAPERS:
                raise ValueError(f"용지는 {', '.join(PAPERS)} 중 하나예요")
            if self._layout_path is not None:
                save_printer_settings(self._layout_path, {"layout": layout, "paper": paper})
        except (ValueError, OSError) as error:
            logger.error("print_layout_command failed: %s", error)
            self._ok = False
            self._error = str(error)
        else:
            if self._set_layout is not None:
                self._set_layout(layout)
            self.layout = layout
            if paper != self.paper:
                self.paper = paper
                # 맥 공유 프린터면 용지를 바꾼 프린터로 바꿔 끼운다. 그 밖은 다시 켤 때 적용된다.
                if self.mode == "cups" and self._host:
                    self._replace_printer(self._make_cups_printer(self._host))
            self._ok = True
            self._error = None
            logger.info("print layout changed to %s (paper=%s)", layout, paper)
        await send("printer_status", await self.status())

    async def status(self) -> dict[str, Any]:
        reachable = await asyncio.to_thread(self._reachable, self._host) if self._host else None
        self._last_reachable = reachable
        return {
            "mode": self.mode,
            "host": self._host,
            "queue": self._queue,
            "layout": self.layout,
            "paper": self.paper,
            "ok": self._ok,
            "reachable": reachable,
            "error": self._error,
            "updated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }

    async def send_status(self, send: SendEvent) -> None:
        await send("printer_status", await self.status())

    async def watch_reachability(self, send: SendEvent, interval: float = REACHABILITY_WATCH_SECONDS) -> None:
        """interval마다 맥에 닿는지 보고, 바뀌었을 때만 printer_status를 보낸다 (서버의 프린터 끊김 알림)."""
        while True:
            await asyncio.sleep(interval)
            if not self._host:
                continue
            try:
                reachable = await asyncio.to_thread(self._reachable, self._host)
            except Exception:
                logger.exception("cannot check print host")
                continue
            if reachable != self._last_reachable:
                await self.send_status(send)

    def _make_cups_printer(self, host: str) -> CupsPrinter:
        if self._cups_options is None:
            return CupsPrinter(CUPS_QUEUE_NAME, keep_dir=self._output_dir, host=host, paper=self.paper)
        return CupsPrinter(
            CUPS_QUEUE_NAME, keep_dir=self._output_dir, host=host, options=self._cups_options, paper=self.paper
        )
