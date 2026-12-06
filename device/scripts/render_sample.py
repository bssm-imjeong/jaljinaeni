"""인쇄 이미지 샘플을 PNG로 저장한다. 프린터 없이 모양을 확인할 때 쓴다.

    cd device
    python -m scripts.render_sample            # out/ 에 저장 (감열지 PNG + 실습실 프린터용 A4 PDF)
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

from agent.printer import save_a4_pdf
from agent.render import PrintableLetter, render_letter

SAMPLES = {
    "text": PrintableLetter(
        type="text",
        sender_name="BSSM2",
        content="잘 지내니? 요즘 기숙사 밥은 어때?\n날이 추워졌으니 감기 조심해 ❤️ 주말에 보자!",
        created_at=datetime(2026, 11, 18, 9, 30, tzinfo=timezone.utc),
    ),
    "quick": PrintableLetter(
        type="quick",
        sender_name="BSSM1",
        content="사랑해",
        created_at=datetime(2026, 11, 18, 6, 0, tzinfo=timezone.utc),
    ),
}


def main() -> None:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("out")
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, letter in SAMPLES.items():
        image = render_letter(letter)
        path = out_dir / f"sample_{name}.png"
        image.save(path)
        print(f"saved {path} ({image.width}x{image.height}, mode={image.mode})")
        pdf = out_dir / f"sample_{name}_a4.pdf"
        print(f"saved {pdf} ({save_a4_pdf(image, pdf)} page)")


if __name__ == "__main__":
    main()
