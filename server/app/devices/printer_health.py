"""우체통 프린터(맥 공유 프린터) 끊김 알림.

우체통이 보내는 printer_status에서 `reachable: false`(맥 631 포트에 안 닿음)나 `ok: false`(설정 실패)가
PRINTER_ALERT_MINUTES 넘게 이어지면 device_errors에 `printer_unreachable`로 한 번 남긴다.
관리자 페이지(/admin)는 지금 끊긴 프린터를 맨 위에 보여준다.

상태는 서버 메모리에만 둔다. 서버가 다시 켜지면 우체통이 hello 뒤에 printer_status를 다시 보낸다.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.admin import service as admin_service
from app.core.config import settings
from app.core.database import utc_now

logger = logging.getLogger(__name__)

PRINTER_UNREACHABLE_CODE = "printer_unreachable"


@dataclass
class PrinterProblem:
    device_id: str
    since: datetime
    host: str | None
    error: str | None
    reported: bool = False


_problems: dict[str, PrinterProblem] = {}


def _has_problem(status: dict[str, Any]) -> bool:
    return status.get("reachable") is False or status.get("ok") is False


def update(device_id: str, status: dict[str, Any], now: datetime | None = None) -> None:
    """printer_status를 받을 때마다 부른다. 끊김이 시작되면 시각을 적고, 돌아오면 지운다."""
    if not _has_problem(status):
        if _problems.pop(device_id, None) is not None:
            logger.info("device %s printer is back", device_id)
        return
    host = status.get("host") if isinstance(status.get("host"), str) else None
    error = status.get("error") if isinstance(status.get("error"), str) else None
    problem = _problems.get(device_id)
    if problem is None:
        _problems[device_id] = PrinterProblem(device_id=device_id, since=now or utc_now(), host=host, error=error)
        logger.warning("device %s printer problem started (host=%s)", device_id, host)
    else:
        problem.host, problem.error = host, error


def forget(device_id: str) -> None:
    """우체통 연결이 끊기면 프린터 상태는 모른다 (우체통 끊김 알림이 따로 있다)."""
    _problems.pop(device_id, None)


def list_problems() -> list[PrinterProblem]:
    return sorted(_problems.values(), key=lambda problem: problem.since)


def check(db: Session, now: datetime | None = None) -> int:
    """PRINTER_ALERT_MINUTES 넘게 끊긴 프린터를 device_errors에 한 번씩 남긴다. 남긴 개수를 돌려준다."""
    now = now or utc_now()
    threshold = timedelta(minutes=settings.PRINTER_ALERT_MINUTES)
    recorded = 0
    for problem in list(_problems.values()):
        if problem.reported or now - problem.since < threshold:
            continue
        minutes = int((now - problem.since).total_seconds() // 60)
        reason = problem.error or f"맥 {problem.host or '?'} 631 포트에 안 닿음"
        admin_service.record_device_error(
            db,
            problem.device_id,
            {"code": PRINTER_UNREACHABLE_CODE, "detail": f"프린터 {minutes}분째 안 됨: {reason}"},
        )
        problem.reported = True
        recorded += 1
        logger.error("device %s printer unreachable for %d minutes", problem.device_id, minutes)
    return recorded


def clear() -> None:
    """테스트용"""
    _problems.clear()
