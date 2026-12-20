"""시연 모드: 켜면 편지를 짝이 아니라 QR을 찍은 그 우체통에서 인쇄한다 (docs/SPEC.md F1).

관리자 화면에서 켜고 끄면 DEMO_MODE_FILE에 저장한다. 파일이 있으면 .env의 PRINT_AT_SCANNED_MAILBOX보다 우선한다.
루트 compose.yaml의 admin 볼륨(data/admin)에 있어서 컨테이너를 다시 만들어도 남는다.
"""

import json
import logging
import os
import threading
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)

_lock = threading.Lock()


def is_enabled() -> bool:
    path = Path(settings.DEMO_MODE_FILE)
    try:
        enabled = json.loads(path.read_text(encoding="utf-8"))["enabled"]
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be true or false")
        return enabled
    except FileNotFoundError:
        pass
    except (OSError, ValueError, KeyError, TypeError):
        # 설정 파일이 깨져도 편지는 보낼 수 있어야 한다.
        logger.exception("시연 모드 파일을 읽지 못해 .env 값을 써요 (%s)", path)
    return settings.PRINT_AT_SCANNED_MAILBOX


def set_enabled(enabled: bool) -> None:
    """파일에 저장한다. 중간에 꺼져도 반쯤 써지지 않게 임시 파일을 바꿔 끼운다."""
    path = Path(settings.DEMO_MODE_FILE)
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_suffix(path.suffix + ".tmp")
        temp_path.write_text(json.dumps({"enabled": enabled}), encoding="utf-8")
        os.replace(temp_path, path)
    logger.info("시연 모드를 %s", "켰어요" if enabled else "껐어요")
