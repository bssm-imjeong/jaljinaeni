"""우체통 WebSocket (docs/API.md WebSocket)

메시지는 양쪽 모두 {"event": "이름", "data": {...}} 형식이다.
접속할 때 `Authorization: Bearer {장치 토큰}` 헤더를 본다 (docs/SPEC.md F8).
"""

import hashlib
import hmac
import logging
from datetime import timezone
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from app.admin import service as admin_service
from app.core.config import settings
from app.core.database import SessionLocal
from app.devices import printer_health
from app.devices import service as device_service
from app.devices.connection_manager import connection_manager, printer_status, self_test_status, sound_status
from app.letters import delivery
from app.letters import service as letter_service
from app.pickup import service as pickup_service
from app.print_host import service as print_host_service

logger = logging.getLogger(__name__)

router = APIRouter()

EventHandler = Callable[[str, dict[str, Any]], Awaitable[None]]


async def handle_hello(device_id: str, data: dict[str, Any]) -> None:
    logger.info(
        "device %s hello (version=%s, printer_ok=%s)",
        device_id,
        data.get("version"),
        data.get("printer_ok"),
    )
    _touch_last_seen(device_id)
    with SessionLocal() as db:
        # 우체통 화면의 "누가 보내세요?"가 어르신 이름을 쓴다. 안 인쇄된 편지보다 먼저 보낸다.
        await connection_manager.send_event(device_id, "device_info", device_service.device_info_data(db, device_id))
        resent = await delivery.resend_unprinted_letters(db, device_id)
    if resent:
        logger.info("resent %d unprinted letters to device %s", resent, device_id)


async def handle_heartbeat(device_id: str, data: dict[str, Any]) -> None:
    _touch_last_seen(device_id)


def _touch_last_seen(device_id: str) -> None:
    with SessionLocal() as db:
        device_service.touch_last_seen(db, device_id)


async def handle_printed(device_id: str, data: dict[str, Any]) -> None:
    letter_id = data.get("letter_id")
    if not isinstance(letter_id, int) or isinstance(letter_id, bool):
        logger.warning("device %s sent printed without valid letter_id", device_id)
        return
    with SessionLocal() as db:
        delivery.mark_printed(db, device_id, letter_id)
    # 공공장소 우체통은 기다리는 편지 수를 다시 알려 준다 (화면 "편지 N통이 기다려요").
    if pickup_service.is_pickup_device(device_id):
        await delivery.notify_waiting(device_id)


# read 이벤트의 source: 종이를 꺼낸 걸 센서가 알아챘는지, 어르신이 버튼을 눌렀는지
READ_SOURCES = ("sensor", "button")


async def handle_read(device_id: str, data: dict[str, Any]) -> None:
    source = data.get("source")
    if source not in READ_SOURCES:
        # source가 이상해도 어르신이 편지를 꺼낸 건 맞으니 읽음 처리는 한다.
        logger.warning("device %s sent read with unknown source %r", device_id, source)
    with SessionLocal() as db:
        read_letters = delivery.mark_received_letters_read(db, device_id)
    logger.info("device %s read (source=%s, letters=%d)", device_id, source, len(read_letters))


async def handle_quick_reply(device_id: str, data: dict[str, Any]) -> None:
    reply = data.get("reply")
    # 문자열이 아니면(리스트 등) dict 조회에서 TypeError가 나므로 먼저 거른다.
    if not isinstance(reply, str) or reply not in letter_service.QUICK_REPLY_TEXTS:
        # 어떤 문구를 보낼지 모르면 답장을 만들지 않는다. 우체통 프로그램 오류이므로 로그로 남긴다.
        logger.warning("device %s sent quick_reply with unknown reply %r", device_id, reply)
        return
    resident_id = data.get("resident_id")
    if resident_id is not None and (not isinstance(resident_id, int) or isinstance(resident_id, bool)):
        # 이상한 값이면 그 값만 버리고 답장은 보낸다. 어르신이 누른 답장이 사라지면 안 된다.
        logger.warning("device %s sent quick_reply with invalid resident_id %r", device_id, resident_id)
        resident_id = None
    with SessionLocal() as db:
        letter = letter_service.create_quick_reply(db, device_id, reply, resident_id)
        # 답장 버튼을 눌렀다는 건 편지를 읽었다는 뜻이다 (docs/API.md).
        read_letters = delivery.mark_received_letters_read(db, device_id)
        logger.info(
            "device %s quick_reply %s saved as letter %s (letters read=%d)",
            device_id,
            reply,
            letter.id,
            len(read_letters),
        )
        # DB 저장을 먼저 끝낸 뒤 가족 우체통(짝)이 있으면 보낸다. 꺼져 있으면 다음 hello 때 보내진다.
        # 짝이 없어도 가족 웹 편지함에는 뜬다.
        if letter.to_device is not None:
            await delivery.deliver_letter(letter)


async def handle_error(device_id: str, data: dict[str, Any]) -> None:
    """인쇄 실패 등. 우체통이 3번 다시 해도 안 돼서 포기했으면(gave_up) 관리자 페이지용으로 저장한다.

    printed_at은 채우지 않으므로 다음 hello 때 다시 보내진다.
    """
    gave_up = data.get("gave_up") is True
    logger.warning(
        "device %s error %s (letter=%s, attempts=%s, gave_up=%s)",
        device_id,
        data.get("code"),
        data.get("letter_id"),
        data.get("attempts"),
        gave_up,
    )
    if not gave_up:
        return
    with SessionLocal() as db:
        device_error = admin_service.record_device_error(db, device_id, data)
    logger.error("saved device error %s from device %s", device_error.id, device_id)


async def handle_sound_status(device_id: str, data: dict[str, Any]) -> None:
    """스피커 소리 테스트 상태. 관리자 소리 테스트 화면이 GET으로 읽어 간다."""
    sound_status[device_id] = data


async def handle_printer_status(device_id: str, data: dict[str, Any]) -> None:
    """프린터 설정 결과. 관리자 프린터 설정 화면이 GET으로 읽어 간다."""
    printer_status[device_id] = data
    printer_health.update(device_id, data)
    # 맥이 알려 준 주소와 다르면 맞춘다 (늦게 연결된 우체통, 옛 주소를 쓰는 우체통)
    await print_host_service.sync_device(device_id)
    logger.info(
        "device %s printer_status (mode=%s, ok=%s, reachable=%s)",
        device_id,
        data.get("mode"),
        data.get("ok"),
        data.get("reachable"),
    )


async def handle_self_test_status(device_id: str, data: dict[str, Any]) -> None:
    """관리자 [테스트] 진행 상태. 관리자 화면이 GET으로 읽어 간다."""
    self_test_status[device_id] = data


async def handle_pickup_start(device_id: str, data: dict[str, Any]) -> None:
    """공공장소 우체통 화면의 [편지 받기]. 받기 QR(1회용 코드)을 만들어 보낸다 (docs/SPEC.md F11)."""
    if not pickup_service.is_pickup_device(device_id):
        logger.warning("device %s sent pickup_start but is not a pickup device; ignored", device_id)
        return
    pickup_code = pickup_service.create_code(device_id)
    expires_at = pickup_code.expires_at.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    # 코드 값은 로그에 남기지 않는다. 찍으면 누구든 로그인 화면까지 갈 수 있다.
    logger.info("device %s pickup code created (expires %s)", device_id, expires_at)
    await connection_manager.send_event(
        device_id,
        "pickup_code",
        {"url": pickup_service.pickup_url(pickup_code), "expires_at": expires_at},
    )


EVENT_HANDLERS: dict[str, EventHandler] = {
    "hello": handle_hello,
    "heartbeat": handle_heartbeat,
    "printed": handle_printed,
    "read": handle_read,
    "quick_reply": handle_quick_reply,
    "error": handle_error,
    "sound_status": handle_sound_status,
    "printer_status": handle_printer_status,
    "self_test_status": handle_self_test_status,
    "pickup_start": handle_pickup_start,
}


def device_token_ok(device_id: str, authorization: str | None) -> bool:
    """장치 토큰 확인 (docs/SPEC.md F8). DEVICE_TOKEN_HASHES가 비어 있으면 검사하지 않는다 (개발용).

    토큰은 sha256으로 바꿔 서버에 둔 값과 hmac.compare_digest로 비교한다. 토큰 값은 로그에 남기지 않는다.
    """
    token_hashes = settings.device_token_hash_map
    if not token_hashes:
        logger.warning("DEVICE_TOKEN_HASHES is empty; device %s connects without token check", device_id)
        return True
    expected = token_hashes.get(device_id)
    if expected is None:
        return False
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return False
    actual = hashlib.sha256(token.strip().encode()).hexdigest()
    return hmac.compare_digest(actual, expected)


def _device_exists(device_id: str) -> bool:
    with SessionLocal() as db:
        return device_service.get_device(db, device_id) is not None


@router.websocket("/ws/device/{device_id}")
async def device_websocket(websocket: WebSocket, device_id: str) -> None:
    if not _device_exists(device_id):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="unknown device")
        return
    if not device_token_ok(device_id, websocket.headers.get("authorization")):
        logger.warning("device %s rejected: missing or wrong device token", device_id)
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="invalid device token")
        return

    await websocket.accept()
    await connection_manager.register(device_id, websocket)
    logger.info("device %s connected", device_id)

    try:
        while True:
            message = await websocket.receive_json()
            await _dispatch(device_id, message)
    except WebSocketDisconnect:
        logger.info("device %s disconnected", device_id)
    finally:
        connection_manager.unregister(device_id, websocket)
        if not connection_manager.is_connected(device_id):
            printer_health.forget(device_id)


async def _dispatch(device_id: str, message: Any) -> None:
    if not isinstance(message, dict) or not isinstance(message.get("event"), str):
        logger.warning("device %s sent malformed message", device_id)
        return

    event = message["event"]
    data = message.get("data") or {}
    handler = EVENT_HANDLERS.get(event)
    if handler is None:
        logger.warning("device %s sent unknown event %s", device_id, event)
        return
    if not isinstance(data, dict):
        logger.warning("device %s sent %s with non-object data", device_id, event)
        return

    try:
        await handler(device_id, data)
    except Exception:
        # 이벤트 하나가 실패해도 연결은 유지한다. 우체통은 다음 hello 때 다시 받는다.
        logger.exception("failed to handle %s from device %s", event, device_id)
