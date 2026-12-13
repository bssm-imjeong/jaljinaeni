"""서버 WebSocket 연결 (docs/DEVICE.md 7장, docs/API.md WebSocket)

- 우체통이 서버에 먼저 붙는다. 붙으면 `hello`, 그 뒤 30초마다 `heartbeat`.
- 끊기면 1초, 2초, 4초 … 최대 30초 간격으로 계속 다시 붙는다.
- 연결이 없을 때 보낸 버튼 답장 같은 이벤트는 최대 10개까지 모아 뒀다가 붙으면 보낸다.
- 장치 토큰이 있으면 `Authorization: Bearer {토큰}` 헤더로 보낸다 (docs/SPEC.md F8). 토큰은 로그에 남기지 않는다.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any

from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosed, InvalidStatus, InvalidURI

from agent import __version__

logger = logging.getLogger(__name__)

# 서버가 같은 DEVICE_ID의 새 연결 때문에 이 연결을 끊을 때 쓰는 코드 (server connection_manager.py)
CLOSE_REPLACED = 4000

EventHandler = Callable[[str, dict[str, Any]], Awaitable[None]]
PrinterStatus = Callable[[], bool]


def backoff_delays(max_delay: float):
    """1, 2, 4, 8, 16, 30, 30, ... (초)"""
    delay = 1.0
    while True:
        yield min(delay, max_delay)
        delay *= 2


class ServerConnection:
    def __init__(
        self,
        url: str,
        on_event: EventHandler,
        printer_ok: PrinterStatus = lambda: True,
        heartbeat_interval: float = 30,
        reconnect_max_delay: float = 30,
        offline_buffer_size: int = 10,
        on_connected: Callable[[], Awaitable[None]] | None = None,
        device_token: str | None = None,
    ) -> None:
        # hello를 보낸 뒤 부른다 (프린터 상태 알리기 등)
        self._on_connected = on_connected
        self._url = url
        self._headers = {"Authorization": f"Bearer {device_token}"} if device_token else None
        self._on_event = on_event
        self._printer_ok = printer_ok
        self._heartbeat_interval = heartbeat_interval
        self._reconnect_max_delay = reconnect_max_delay
        self._offline_buffer: deque[dict[str, Any]] = deque(maxlen=offline_buffer_size)
        self._websocket: ClientConnection | None = None
        self._send_lock = asyncio.Lock()
        self.connected = asyncio.Event()

    async def run_forever(self) -> None:
        delays = backoff_delays(self._reconnect_max_delay)
        while True:
            try:
                async with connect(
                    self._url,
                    additional_headers=self._headers,
                    open_timeout=10,
                    ping_interval=20,
                    ping_timeout=20,
                ) as websocket:
                    delays = backoff_delays(self._reconnect_max_delay)  # 붙으면 대기 시간을 처음부터
                    await self._run_session(websocket)
            except asyncio.CancelledError:
                raise
            except InvalidURI:
                logger.error("invalid SERVER_WS_URL: %s", self._url)
                raise
            except InvalidStatus as error:
                status_code = error.response.status_code
                logger.error("server rejected connection: HTTP %s", status_code)
                if status_code == 403:
                    # 서버가 accept 전에 1008로 닫으면 HTTP 403이 온다: 토큰이 없거나 틀렸거나, DEVICE_ID가 없다.
                    logger.error("check DEVICE_TOKEN and DEVICE_ID in device/.env (server DEVICE_TOKEN_HASHES)")
            except ConnectionClosed as error:
                code = error.rcvd.code if error.rcvd else None
                logger.warning("connection closed (code=%s)", code)
                if code == CLOSE_REPLACED:
                    # 같은 DEVICE_ID로 다른 에이전트가 붙어 있다. 바로 다시 붙으면 서로 계속 끊으므로 오래 기다린다.
                    logger.error("another agent connected with the same DEVICE_ID; check device/.env")
                    delays = iter(lambda: self._reconnect_max_delay, None)
            except (OSError, asyncio.TimeoutError) as error:
                logger.warning("cannot reach server: %s", error)

            delay = next(delays)
            logger.info("reconnecting in %.0fs", delay)
            await asyncio.sleep(delay)

    async def _run_session(self, websocket: ClientConnection) -> None:
        self._websocket = websocket
        try:
            await self._send_now("hello", {"version": __version__, "printer_ok": self._printer_ok()})
            self.connected.set()
            logger.info("connected to %s", self._url)
            await self._flush_offline_buffer()
            if self._on_connected is not None:
                try:
                    await self._on_connected()
                except Exception:
                    logger.exception("on_connected failed")
            heartbeat = asyncio.create_task(self._heartbeat_loop())
            try:
                await self._receive_loop(websocket)
            finally:
                heartbeat.cancel()
        finally:
            self.connected.clear()
            self._websocket = None

    async def _heartbeat_loop(self) -> None:
        while True:
            await asyncio.sleep(self._heartbeat_interval)
            await self._send_now("heartbeat", {})

    async def _receive_loop(self, websocket: ClientConnection) -> None:
        async for raw in websocket:
            try:
                message = json.loads(raw)
                event, data = message["event"], message.get("data") or {}
            except (ValueError, TypeError, KeyError):
                logger.warning("ignoring malformed message from server")
                continue
            try:
                await self._on_event(event, data)
            except Exception:
                # 이벤트 처리가 실패해도 연결은 유지한다.
                logger.exception("failed to handle server event %s", event)

    async def _send_now(self, event: str, data: dict[str, Any]) -> None:
        if self._websocket is None:
            raise ConnectionError("not connected")
        async with self._send_lock:
            await self._websocket.send(json.dumps({"event": event, "data": data}, ensure_ascii=False))

    async def _flush_offline_buffer(self) -> None:
        while self._offline_buffer:
            message = self._offline_buffer[0]
            await self._send_now(message["event"], message["data"])
            self._offline_buffer.popleft()

    async def send(self, event: str, data: dict[str, Any], buffer_if_offline: bool = False) -> bool:
        """서버로 이벤트를 보낸다. 보냈으면 True.

        buffer_if_offline=True면 연결이 없을 때 모아 뒀다가 다시 붙으면 보낸다 (가득 차면 오래된 것부터 버림).
        """
        if self._websocket is not None:
            try:
                await self._send_now(event, data)
                return True
            except (ConnectionClosed, ConnectionError):
                logger.warning("send %s failed; connection lost", event)
        if buffer_if_offline:
            self._offline_buffer.append({"event": event, "data": data})
            logger.info("offline; buffered %s (%d waiting)", event, len(self._offline_buffer))
        return False
