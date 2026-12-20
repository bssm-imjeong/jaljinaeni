import logging
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)

# 같은 ID로 새 연결이 와서 이전 연결을 끊을 때 쓰는 닫기 코드
CLOSE_REPLACED = 4000


class ConnectionManager:
    """연결된 우체통 WebSocket을 device_id별로 하나씩 들고 있는다."""

    def __init__(self) -> None:
        self._connections: dict[str, WebSocket] = {}

    async def register(self, device_id: str, websocket: WebSocket) -> None:
        previous = self._connections.get(device_id)
        self._connections[device_id] = websocket
        if previous is not None and previous is not websocket:
            logger.info("device %s reconnected; closing previous connection", device_id)
            try:
                await previous.close(code=CLOSE_REPLACED)
            except RuntimeError:
                # 이미 닫힌 연결이면 할 일이 없다.
                pass

    def unregister(self, device_id: str, websocket: WebSocket) -> None:
        # 새 연결로 교체된 뒤 이전 연결이 끝난 경우에는 새 연결을 지우면 안 된다.
        if self._connections.get(device_id) is websocket:
            del self._connections[device_id]

    def is_connected(self, device_id: str) -> bool:
        return device_id in self._connections

    async def send_event(self, device_id: str, event: str, data: dict[str, Any]) -> bool:
        """우체통에 이벤트를 보낸다. 연결이 없거나 보내다 실패하면 False."""
        websocket = self._connections.get(device_id)
        if websocket is None:
            return False
        try:
            await websocket.send_json({"event": event, "data": data})
        except Exception:
            logger.warning("failed to send %s to device %s", event, device_id, exc_info=True)
            self.unregister(device_id, websocket)
            return False
        return True


connection_manager = ConnectionManager()

# 스피커 소리 테스트: 우체통이 마지막으로 보낸 sound_status (메모리에만 둔다, 재시작하면 비움)
sound_status: dict[str, dict[str, Any]] = {}

# 프린터 설정 (관리자 /admin/printer): 우체통이 마지막으로 보낸 printer_status (메모리에만 둔다)
printer_status: dict[str, dict[str, Any]] = {}

# 우체통 테스트 (관리자 /admin [테스트]): 우체통이 마지막으로 보낸 self_test_status (메모리에만 둔다)
self_test_status: dict[str, dict[str, Any]] = {}
