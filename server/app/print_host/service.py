"""맥 공유 프린터 주소 자동 맞추기.

학교에 가면 맥 IP가 바뀐다. 맥에서 도는 스크립트(device/scripts/mac_print_host.sh)가 자기 주소를
PUT /api/print-host 로 알려 주면, PRINT_HOST_DEVICES에 있는 우체통 중 다른 주소를 쓰는 우체통에
printer_command를 보낸다. 우체통이 늦게 연결돼도 printer_status를 받을 때 다시 맞춘다.

알려 준 주소는 서버 메모리에만 둔다. 맥 스크립트가 몇 분마다 다시 알려 주므로 서버를 다시 켜도 곧 채워진다.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.config import settings
from app.core.database import utc_now
from app.devices.connection_manager import connection_manager, printer_status

logger = logging.getLogger(__name__)

# 같은 우체통에 같은 주소로 다시 보내기 전에 기다리는 시간. 설정이 계속 실패할 때 명령이 쏟아지지 않게 한다.
RESEND_AFTER = timedelta(minutes=5)


@dataclass(frozen=True)
class PrintHost:
    host: str
    queue: str
    reported_at: datetime


_current: PrintHost | None = None
# 우체통 → (보낸 host, queue, 보낸 시각)
_last_sent: dict[str, tuple[str, str, datetime]] = {}


def current() -> PrintHost | None:
    return _current


def report(host: str, queue: str) -> PrintHost:
    global _current
    if _current is None or (_current.host, _current.queue) != (host, queue):
        logger.info("print host changed to %s (queue=%s)", host, queue)
    _current = PrintHost(host=host, queue=queue, reported_at=utc_now())
    return _current


def _needs_update(device_id: str, now: datetime) -> bool:
    if _current is None or not connection_manager.is_connected(device_id):
        return False
    status = printer_status.get(device_id) or {}
    if status.get("mode") == "cups" and status.get("ok") is not False:
        if (status.get("host"), status.get("queue")) == (_current.host, _current.queue):
            return False
    last = _last_sent.get(device_id)
    if last is not None and (last[0], last[1]) == (_current.host, _current.queue) and now - last[2] < RESEND_AFTER:
        return False
    return True


async def sync_device(device_id: str) -> bool:
    """이 우체통이 맥 주소를 다르게 쓰고 있으면 printer_command를 보낸다. 보냈으면 True."""
    if device_id not in settings.print_host_device_ids:
        return False
    now = utc_now()
    if not _needs_update(device_id, now):
        return False
    assert _current is not None
    sent = await connection_manager.send_event(
        device_id, "printer_command", {"mode": "cups", "host": _current.host, "queue": _current.queue}
    )
    if sent:
        _last_sent[device_id] = (_current.host, _current.queue, now)
        logger.info("sent print host %s to device %s", _current.host, device_id)
    return sent


async def sync_all() -> list[str]:
    """PRINT_HOST_DEVICES 전부 맞춘다. printer_command를 보낸 우체통 ID를 돌려준다."""
    updated: list[str] = []
    for device_id in sorted(settings.print_host_device_ids):
        if await sync_device(device_id):
            updated.append(device_id)
    return updated


def clear() -> None:
    """테스트용"""
    global _current
    _current = None
    _last_sent.clear()
