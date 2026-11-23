"""감열 프린터 출력 (docs/DEVICE.md 4장)

밖에는 `Printer.print_image(img) -> PrintResult`와 `Printer.is_ready()`만 내놓는다.
연결 방식(USB / /dev/usb/lp0 / 블루투스)이 바뀌어도 다른 코드는 고치지 않게 하기 위해서다.
python-escpos는 블로킹 호출이라 에이전트에서는 asyncio.to_thread로 부른다.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from PIL import Image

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


class MockPrinter:
    """MOCK_HARDWARE=1: 인쇄 대신 PNG로 저장하고 로그만 찍는다."""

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
