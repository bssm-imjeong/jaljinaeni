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
import shutil
import socket
import subprocess
import tempfile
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


CUPS_PORT = 631
HOST_CHECK_TIMEOUT = 2.0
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
    ) -> None:
        self._printer_name = printer_name
        self._keep_dir = keep_dir  # 보낸 PDF를 남겨 둘 폴더 (확인용)
        self._host = host  # 프린터를 공유하는 컴퓨터 (비우면 확인 안 함)
        self._options = options
        # 맥에 닿는지 마지막으로 본 결과. 바뀔 때만 로그를 남긴다 (화면이 몇 초마다 물어봐서 로그가 넘친다)
        self._host_was_reachable: bool | None = None

    def _lp_command(self, path: Path) -> list[str]:
        cmd = ["lp"]
        if self._printer_name:
            cmd += ["-d", self._printer_name]
        for option in self._options:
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
            pages = save_a4_pdf(image, path)
            if self._keep_dir:
                self._keep_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy(path, self._keep_dir / path.name)
            try:
                done = subprocess.run(self._lp_command(path), capture_output=True, text=True, timeout=30)
            except (OSError, subprocess.TimeoutExpired) as error:
                logger.error("lp failed: %s", error)
                return PrintResult.failure("printer_offline")
        if done.returncode != 0:
            logger.error("lp failed: %s", done.stderr.strip())
            return PrintResult.failure("printer_offline")
        logger.info("sent %d page(s) to cups: %s", pages, done.stdout.strip())
        return PrintResult.success()
