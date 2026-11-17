"""인쇄 이미지 샘플을 PNG로 저장한다. 프린터 없이 모양을 확인할 때 쓴다.

    cd device
    python -m scripts.render_sample            # out/ 에 저장
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

from agent.render import PrintableLetter, render_letter

SAMPLES = {
    "text": PrintableLetter(
        type="text",
        sender_name="도윤",
        content="할머니 잘 지내세요? 주말에 갈게요.\n날이 추워졌으니 감기 조심하세요 ❤️ 사랑해요!",
        created_at=datetime(2026, 11, 18, 9, 30, tzinfo=timezone.utc),
    ),
    "quick": PrintableLetter(
        type="quick",
        sender_name="할머니 우체통",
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


if __name__ == "__main__":
    main()
