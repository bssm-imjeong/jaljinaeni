"""안부 알림 검사를 주기적으로 돌린다.

새 라이브러리 없이 asyncio 작업 하나로 돌린다. 서버가 켜질 때 시작하고 꺼질 때 멈춘다 (app/main.py lifespan).
DB 작업은 동기 코드라서 이벤트 루프를 막지 않게 스레드에서 실행한다.
"""

import asyncio
import logging

from app.alerts import service
from app.devices import printer_health
from app.core.config import settings
from app.core.database import SessionLocal

logger = logging.getLogger(__name__)


def run_check_once() -> None:
    with SessionLocal() as db:
        service.check_alerts(db)
        printer_health.check(db)


async def run_alert_scheduler() -> None:
    interval = settings.ALERT_CHECK_SECONDS
    logger.info("alert scheduler started (every %d seconds)", interval)
    while True:
        try:
            await asyncio.to_thread(run_check_once)
        except Exception:
            # 한 번 실패해도 다음 검사는 계속한다.
            logger.exception("alert check failed")
        await asyncio.sleep(interval)
