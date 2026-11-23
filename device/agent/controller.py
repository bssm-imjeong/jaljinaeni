"""서버 이벤트를 우체통 동작으로 잇는다 (docs/DEVICE.md 3장).

JAL-10에서는 연결 확인용으로 받은 이벤트를 로그로만 남긴다. 인쇄는 JAL-11에서 붙인다.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class MailboxController:
    async def handle_server_event(self, event: str, data: dict[str, Any]) -> None:
        if event == "new_letter":
            # 편지 본문은 로그에 남기지 않는다.
            logger.info("received letter %s (type=%s)", data.get("id"), data.get("type"))
            return
        logger.warning("unknown server event %s", event)
