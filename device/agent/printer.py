"""감열 프린터 출력 (docs/DEVICE.md 4장)

밖에는 `Printer.print_image(img) -> PrintResult`와 `Printer.is_ready()`만 내놓는다.
연결 방식이 바뀌어도 다른 코드는 고치지 않게 하기 위해서다. .env의 PRINTER_MODE로 고른다.

- file   (기본) 인쇄 대신 PNG로 저장한다. 감열 프린터가 없을 때 시연용. 화면에는 편지 이미지가 나온다
- escpos  Bisofice 58mm USB 감열 프린터 (python-escpos, 또는 /dev/usb/lp0)
- cups    실습실 일반 프린터 (A4). 편지 이미지를 A4 PDF로 만들어 `lp`로 보낸다.
          맥이 공유한 프린터(PRINTER_CUPS_HOST)면 보내기 전에 맥이 켜져 있는지 확인한다
python-escpos는 블로킹 호출이라 에이전트에서는 asyncio.to_thread로 부른다.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import socket
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from PIL import Image

from agent.render import A4_PAGE_HEIGHT, A4_PAGE_MARGIN, A4_PAGE_WIDTH

logger = logging.getLogger(__name__)

# 종이가 슬롯 밖으로 3~4cm 나오게 더 낸다. 58mm 프린터 한 줄이 약 4mm라 9줄 정도.
TEAR_OFF_FEED_LINES = 9


@dataclass(frozen=True)
class PrintResult:
    ok: bool
    error_code: str | None = None  # docs/API.md error 코드: printer_offline, paper_out, print_failed

    @classmethod
    def success(cls) -> PrintResult:
        return cls(ok=True)

    @classmethod
    def failure(cls, error_code: str) -> PrintResult:
        return cls(ok=False, error_code=error_code)


class Printer(Protocol):
    def is_ready(self) -> bool: ...

    def print_image(self, image: Image.Image) -> PrintResult: ...


class EscposPrinter:
    """Bisofice 58mm USB 감열 프린터 (ESC/POS로 가정)

    device_file이 있으면 /dev/usb/lp0 같은 장치 파일로, 없으면 USB VID/PID로 연다.
    """

    def __init__(self, vendor_id: int, product_id: int, device_file: str | None = None) -> None:
        self._vendor_id = vendor_id
        self._product_id = product_id
        self._device_file = device_file

    def _open(self):
        # 노트북에서 MOCK_HARDWARE=1로 돌릴 때는 libusb가 없어도 되도록 여기서 import한다.
        from escpos.printer import File, Usb

        if self._device_file:
            printer = File(self._device_file)
        else:
            printer = Usb(self._vendor_id, self._product_id)
        printer.open()
        return printer

    def is_ready(self) -> bool:
        if self._device_file:
            return Path(self._device_file).exists()
        try:
            import usb.core

            return usb.core.find(idVendor=self._vendor_id, idProduct=self._product_id) is not None
        except Exception:
            logger.warning("cannot check usb printer", exc_info=True)
            return False

    def print_image(self, image: Image.Image) -> PrintResult:
        from escpos.exceptions import DeviceNotFoundError

        try:
            printer = self._open()
        except (DeviceNotFoundError, OSError) as error:
            logger.error("printer offline: %s", error)
            return PrintResult.failure("printer_offline")

        try:
            # 긴 편지는 한 번에 보내면 깨질 수 있어서 256줄씩 나눠 보낸다 (DEVICE.md "안 될 때").
            printer.image(image, fragment_height=256)
            printer.ln(TEAR_OFF_FEED_LINES)
            return PrintResult.success()
        except Exception:
            logger.exception("print failed")
            return PrintResult.failure("print_failed")
        finally:
            try:
                printer.close()
            except Exception:
                logger.debug("printer close failed", exc_info=True)


class FilePrinter:
    """PRINTER_MODE=file: 인쇄 대신 PNG로 저장하고 로그만 찍는다."""

    def __init__(self, output_dir: Path) -> None:
        self._output_dir = output_dir

    def is_ready(self) -> bool:
        return True

    def print_image(self, image: Image.Image) -> PrintResult:
        self._output_dir.mkdir(parents=True, exist_ok=True)
        path = self._output_dir / f"print_{datetime.now():%Y%m%d_%H%M%S_%f}.png"
        image.save(path)
        logger.info("mock printed %dx%d -> %s", image.width, image.height, path)
        return PrintResult.success()


# 예전 이름 (MOCK_HARDWARE=1)
MockPrinter = FilePrinter


# A4 300dpi (render.py의 a4 인쇄 크기와 같은 치수)
A4_WIDTH_PX = A4_PAGE_WIDTH
A4_HEIGHT_PX = A4_PAGE_HEIGHT
A4_DPI = 300
A4_MARGIN_PX = A4_PAGE_MARGIN  # 약 2cm
# receipt(384px) 편지를 4배로 키운다 → 1536px ≈ 13cm 폭. 감열지보다 크게 나와서 어르신이 읽기 쉽다
A4_SCALE = 4


def letter_to_a4_pages(image: Image.Image, scale: int = A4_SCALE) -> list[Image.Image]:
    """편지 이미지를 A4 페이지(흰 바탕, 가운데 정렬)들로 나눈다. 길면 여러 장.

    receipt(384px 폭)는 scale배로 키운다. a4 인쇄 크기(A4 폭 그대로)는 키우지 않고,
    한 장이면 위아래 가운데에 놓아 쪽을 꽉 채운다.
    """
    gray = image.convert("L")
    is_full_page = gray.width == A4_WIDTH_PX
    big = gray if is_full_page else gray.resize((gray.width * scale, gray.height * scale), Image.Resampling.NEAREST)
    usable_height = A4_HEIGHT_PX - A4_MARGIN_PX * 2
    pages: list[Image.Image] = []
    for top in range(0, big.height, usable_height):
        part = big.crop((0, top, big.width, min(top + usable_height, big.height)))
        page = Image.new("L", (A4_WIDTH_PX, A4_HEIGHT_PX), 255)
        page_top = A4_MARGIN_PX
        if is_full_page and big.height <= usable_height:
            page_top += (usable_height - part.height) // 2
        page.paste(part, ((A4_WIDTH_PX - part.width) // 2, page_top))
        pages.append(page)
    return pages


def save_a4_pdf(image: Image.Image, path: Path) -> int:
    """A4 PDF로 저장하고 쪽수를 돌려준다."""
    pages = letter_to_a4_pages(image)
    pages[0].save(path, "PDF", resolution=A4_DPI, save_all=True, append_images=pages[1:])
    return len(pages)


# 용지: a4(A4 낱장, 짧은 편지도 한 장 길이) / roll(A4 폭 롤지, 내용 길이만큼만 쓴다)
# / narrow57, narrow37(A4 폭 프린터 가운데에 넣은 57mm, 37mm 감열 롤)
PAPER_SHEET = "a4"
PAPER_ROLL = "roll"
PAPER_NARROW_57 = "narrow57"
PAPER_NARROW_37 = "narrow37"
NARROW_ROLL_WIDTHS_MM = {PAPER_NARROW_57: 57.0, PAPER_NARROW_37: 37.0}
PAPERS = (PAPER_SHEET, PAPER_ROLL, *NARROW_ROLL_WIDTHS_MM)
DEFAULT_PAPER = PAPER_SHEET
ROLL_MARGIN_PX = 118  # 위아래 약 1cm
# 맥 드라이버가 받는 사용자 지정 용지 최대 길이(4251pt ≈ 1499mm)보다 조금 짧게
ROLL_MAX_HEIGHT_PX = round(1490 / 25.4 * A4_DPI)
A4_WIDTH_MM = 210


def letter_to_roll_pages(image: Image.Image, scale: int = A4_SCALE) -> list[Image.Image]:
    """편지 이미지를 A4 폭 롤지 쪽으로 만든다. 길이는 내용 + 위아래 여백. 아주 길면 같은 길이로 나눈다."""
    gray = image.convert("L")
    big = gray if gray.width == A4_WIDTH_PX else gray.resize(
        (gray.width * scale, gray.height * scale), Image.Resampling.NEAREST
    )
    usable_height = ROLL_MAX_HEIGHT_PX - ROLL_MARGIN_PX * 2
    # 여러 쪽이면 용지 길이(media)를 하나로 맞춰야 해서 모든 쪽을 같은 길이로 만든다.
    page_height = min(big.height, usable_height) + ROLL_MARGIN_PX * 2
    pages: list[Image.Image] = []
    for top in range(0, big.height, usable_height):
        part = big.crop((0, top, big.width, min(top + usable_height, big.height)))
        page = Image.new("L", (A4_WIDTH_PX, page_height), 255)
        page.paste(part, ((A4_WIDTH_PX - part.width) // 2, ROLL_MARGIN_PX))
        pages.append(page)
    return pages


# 좁은 롤 가운데가 A4 폭 인쇄 헤드의 왼쪽 끝에서 몇 mm인지. 한쪽으로 치우쳐 나오면 .env NARROW_ROLL_CENTER_MM으로 고친다.
DEFAULT_NARROW_ROLL_CENTER_MM = A4_WIDTH_MM / 2
NARROW_SIDE_MARGIN_MM = 2.0  # 롤 양쪽 가장자리는 비운다 (롤이 조금 흔들려도 글자가 잘리지 않게)


def narrow_roll_center_mm(width_mm: float) -> float:
    """롤 가운데 위치(mm). 값이 잘못됐거나 롤이 A4 폭을 벗어나면 한가운데를 쓴다."""
    value = os.getenv("NARROW_ROLL_CENTER_MM", "").strip()
    if not value:
        return DEFAULT_NARROW_ROLL_CENTER_MM
    try:
        center = float(value)
    except ValueError:
        center = -1.0
    if not width_mm / 2 <= center <= A4_WIDTH_MM - width_mm / 2:
        logger.error("NARROW_ROLL_CENTER_MM=%r is not usable; using the center of the page", value)
        return DEFAULT_NARROW_ROLL_CENTER_MM
    return center


def _mm_to_px(mm: float) -> int:
    return round(mm / 25.4 * A4_DPI)


def letter_to_narrow_roll_pages(image: Image.Image, center_mm: float, width_mm: float) -> list[Image.Image]:
    """편지를 좁은 롤 폭에 맞춰 A4 폭 쪽의 롤 자리에 놓는다. 종이는 롤 자리에만 있으므로 그 밖은 비워 둔다."""
    gray = image.convert("L")
    content_width = _mm_to_px(width_mm - NARROW_SIDE_MARGIN_MM * 2)
    if gray.width != content_width:
        height = max(1, round(gray.height * content_width / gray.width))
        gray = gray.resize((content_width, height), Image.Resampling.LANCZOS)
    left = _mm_to_px(center_mm) - content_width // 2
    usable_height = ROLL_MAX_HEIGHT_PX - ROLL_MARGIN_PX * 2
    page_height = min(gray.height, usable_height) + ROLL_MARGIN_PX * 2
    pages: list[Image.Image] = []
    for top in range(0, gray.height, usable_height):
        part = gray.crop((0, top, gray.width, min(top + usable_height, gray.height)))
        page = Image.new("L", (A4_WIDTH_PX, page_height), 255)
        page.paste(part, (left, ROLL_MARGIN_PX))
        pages.append(page)
    return pages


def roll_media_option(page_height_px: int) -> str:
    """롤지 한 쪽 길이에 맞춘 CUPS 사용자 지정 용지. 예) media=Custom.210x95mm"""
    height_mm = -(-page_height_px * 254 // (A4_DPI * 10))  # 올림
    return f"media=Custom.{A4_WIDTH_MM}x{height_mm}mm"


def save_letter_pdf(image: Image.Image, path: Path, paper: str = DEFAULT_PAPER) -> tuple[int, str | None]:
    """용지에 맞춰 PDF로 저장한다. (쪽수, 롤지면 media 옵션 / 낱장이면 None)"""
    if paper in NARROW_ROLL_WIDTHS_MM:
        width_mm = NARROW_ROLL_WIDTHS_MM[paper]
        pages = letter_to_narrow_roll_pages(image, narrow_roll_center_mm(width_mm), width_mm)
    elif paper == PAPER_ROLL:
        pages = letter_to_roll_pages(image)
    else:
        return save_a4_pdf(image, path), None
    pages[0].save(path, "PDF", resolution=A4_DPI, save_all=True, append_images=pages[1:])
    return len(pages), roll_media_option(pages[0].height)


CUPS_PORT = 631
HOST_CHECK_TIMEOUT = 2.0
# lp가 돌려준 작업이 실제로 끝날 때까지 기다리는 최대 시간(초)과 확인 간격.
# 파이 큐의 ipp 백엔드는 맥에서 인쇄가 끝나야 작업을 끝내므로, 끝났으면 종이가 나온 것이다.
CUPS_JOB_TIMEOUT_SECONDS = 180.0
CUPS_JOB_POLL_SECONDS = 2.0
_JOB_ID_PATTERN = re.compile(r"request id is (\S+)")
DEFAULT_CUPS_OPTIONS = ("media=A4", "fit-to-page")


def parse_cups_options(value: str | None) -> tuple[str, ...]:
    """PRINTER_CUPS_OPTIONS="media=A4,fit-to-page" → ("media=A4", "fit-to-page"). 비우면 기본값."""
    options = tuple(item.strip() for item in (value or "").split(",") if item.strip())
    return options or DEFAULT_CUPS_OPTIONS


def host_reachable(host: str, timeout: float = HOST_CHECK_TIMEOUT) -> bool:
    """host 또는 host:port 에 TCP로 붙어 본다 (포트 없으면 CUPS 631)."""
    name, _, port = host.rpartition(":") if host.count(":") == 1 else (host, "", "")
    try:
        with socket.create_connection((name, int(port) if port else CUPS_PORT), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


class CupsPrinter:
    """PRINTER_MODE=cups: CUPS에 등록된 프린터로 `lp`를 부른다. 준비는 scripts/setup_printer.sh.

    - 실습실 프린터: USB로 꽂고 PRINTER_CUPS_NAME=lab
    - 맥이 공유한 프린터(A4 감열 HM-24-28 등): PRINTER_CUPS_HOST=맥주소. 파이의 `lp`는 맥이 꺼져 있어도
      파이 대기열에 넣고 성공을 돌려주므로, 보내기 전에 맥 631 포트를 확인하고 안 닿으면 printer_offline.
    """

    def __init__(
        self,
        printer_name: str | None = None,
        keep_dir: Path | None = None,
        host: str | None = None,
        options: tuple[str, ...] = DEFAULT_CUPS_OPTIONS,
        paper: str = DEFAULT_PAPER,
        job_timeout: float = CUPS_JOB_TIMEOUT_SECONDS,
        job_poll: float = CUPS_JOB_POLL_SECONDS,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._printer_name = printer_name
        self._keep_dir = keep_dir  # 보낸 PDF를 남겨 둘 폴더 (확인용)
        self._host = host  # 프린터를 공유하는 컴퓨터 (비우면 확인 안 함)
        self._options = options
        self.paper = paper if paper in PAPERS else DEFAULT_PAPER
        self._job_timeout = job_timeout
        self._job_poll = job_poll
        self._sleep = sleep
        self._clock = clock
        # 맥에 닿는지 마지막으로 본 결과. 바뀔 때만 로그를 남긴다 (화면이 몇 초마다 물어봐서 로그가 넘친다)
        self._host_was_reachable: bool | None = None

    def _lp_command(self, path: Path, media: str | None = None) -> list[str]:
        """media가 있으면(롤지) 용지 크기 옵션(media=, fit-to-page)을 그것으로 바꾼다."""
        cmd = ["lp"]
        if self._printer_name:
            cmd += ["-d", self._printer_name]
        options = self._options
        if media is not None:
            size_options = ("media=", "fit-to-page")
            options = (*(option for option in options if not option.startswith(size_options)), media)
        for option in options:
            cmd += ["-o", option]
        return [*cmd, str(path)]

    def _host_ok(self) -> bool:
        if not self._host:
            return True
        reachable = host_reachable(self._host)
        if reachable != self._host_was_reachable:
            if reachable:
                logger.info("print host %s is reachable", self._host)
            else:
                logger.error("print host %s is not reachable (맥이 꺼졌거나 잠들었거나 프린터 공유가 꺼짐)", self._host)
            self._host_was_reachable = reachable
        return reachable

    def is_ready(self) -> bool:
        if shutil.which("lp") is None or not self._host_ok():
            return False
        cmd = ["lpstat", "-p", self._printer_name] if self._printer_name else ["lpstat", "-d"]
        try:
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            return False
        return done.returncode == 0 and "disabled" not in done.stdout

    def print_image(self, image: Image.Image) -> PrintResult:
        if shutil.which("lp") is None:
            logger.error("lp not found (sudo apt install cups-client)")
            return PrintResult.failure("printer_offline")
        if not self._host_ok():
            return PrintResult.failure("printer_offline")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / f"letter_{datetime.now():%Y%m%d_%H%M%S}.pdf"
            pages, media = save_letter_pdf(image, path, self.paper)
            if self._keep_dir:
                self._keep_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy(path, self._keep_dir / path.name)
            try:
                done = subprocess.run(self._lp_command(path, media), capture_output=True, text=True, timeout=30)
            except (OSError, subprocess.TimeoutExpired) as error:
                logger.error("lp failed: %s", error)
                return PrintResult.failure("printer_offline")
        if done.returncode != 0:
            logger.error("lp failed: %s", done.stderr.strip())
            return PrintResult.failure("printer_offline")
        logger.info("sent %d page(s) to cups: %s", pages, done.stdout.strip())
        match = _JOB_ID_PATTERN.search(done.stdout or "")
        if match is None:
            # 작업 번호를 모르면 확인할 수 없다. 예전처럼 보냈으면 성공으로 본다.
            logger.warning("cannot find cups job id in lp output; not waiting for completion")
            return PrintResult.success()
        return self._wait_for_job(match.group(1))

    def _wait_for_job(self, job_id: str) -> PrintResult:
        """lp는 파이 대기열에 넣기만 하면 성공이라, 작업이 실제로 끝날 때까지 기다린다.

        - 대기열에서 사라지면 성공 (맥에서 인쇄가 끝남)
        - 보류(job-hold-until)되거나 job_timeout 안에 안 끝나면 작업을 지우고 printer_offline.
          지우지 않으면 나중에 맥이 깨어날 때 같은 편지가 한 번 더 나온다.
        """
        # lpstat -o 는 작업 번호를 못 받는 CUPS가 있어서 큐 이름(mac_a4-7 → mac_a4)으로 묻는다.
        destination = job_id.rsplit("-", 1)[0]
        deadline = self._clock() + self._job_timeout
        while True:
            job_lines = self._pending_job_lines(destination, job_id)
            if job_lines == []:
                logger.info("cups job %s finished", job_id)
                return PrintResult.success()
            if job_lines is not None and any("job-hold-until" in line for line in job_lines):
                logger.error("cups job %s is held; cancelling", job_id)
                self._cancel_job(job_id)
                return PrintResult.failure("printer_offline")
            if self._clock() >= deadline:
                logger.error("cups job %s did not finish in %.0fs; cancelling", job_id, self._job_timeout)
                self._cancel_job(job_id)
                return PrintResult.failure("printer_offline")
            self._sleep(self._job_poll)

    @staticmethod
    def _pending_job_lines(destination: str, job_id: str) -> list[str] | None:
        """아직 안 끝난 작업이면 그 작업의 lpstat -l 줄들, 끝났으면 [], 확인 못 하면 None."""
        try:
            done = subprocess.run(
                ["lpstat", "-l", "-W", "not-completed", "-o", destination],
                capture_output=True, text=True, timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            logger.warning("lpstat failed while waiting for %s: %s", job_id, error)
            return None
        if done.returncode != 0:
            logger.warning("lpstat failed while waiting for %s: %s", job_id, (done.stderr or "").strip())
            return None
        lines: list[str] = []
        in_job = False
        for line in (done.stdout or "").splitlines():
            if line and not line[0].isspace():
                in_job = line.split()[0] == job_id
            if in_job:
                lines.append(line)
        return lines

    def _cancel_job(self, job_id: str) -> None:
        try:
            subprocess.run(["cancel", job_id], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            logger.warning("cannot cancel cups job %s", job_id, exc_info=True)
