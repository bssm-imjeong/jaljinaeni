"""프린터 단독 테스트 (docs/DEVICE.md 4장 "도착하면 할 일")

    cd device
    .venv/bin/python -m scripts.test_print            # .env 의 PRINTER_VID/PID 로
    .venv/bin/python -m scripts.test_print --text     # 영어 한 줄만 (이미지 전에 먼저)
"""

from __future__ import annotations

import argparse
import logging
from datetime import datetime, timezone

from agent.config import DEVICE_DIR
from agent.printer import EscposPrinter
from agent.render import PrintableLetter, render_letter

logging.basicConfig(level=logging.INFO)


def main() -> None:
    import os

    from dotenv import load_dotenv

    parser = argparse.ArgumentParser()
    parser.add_argument("--text", action="store_true", help="print one English line without image")
    args = parser.parse_args()

    load_dotenv(DEVICE_DIR / ".env")
    vendor_id = int(os.getenv("PRINTER_VID", "0"), 0)
    product_id = int(os.getenv("PRINTER_PID", "0"), 0)
    device_file = os.getenv("PRINTER_DEVICE_FILE") or None
    printer = EscposPrinter(vendor_id, product_id, device_file)
    print("printer ready:", printer.is_ready())

    if args.text:
        printer_device = printer._open()
        printer_device.textln("Jaljinaeni printer test OK")
        printer_device.ln(4)
        printer_device.close()
        return

    letter = PrintableLetter(
        type="text",
        sender_name="잘지내니",
        content="프린터 테스트예요.\n한글이 잘 보이면 성공!",
        created_at=datetime.now(timezone.utc),
    )
    print("result:", printer.print_image(render_letter(letter)))


if __name__ == "__main__":
    main()
