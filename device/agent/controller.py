"""서버 이벤트를 우체통 동작으로 잇는다 (docs/DEVICE.md 3장).

new_letter를 받으면:
1. 큐에 넣고 한 번에 하나씩 인쇄한다 (인쇄 중 새 편지가 와도 순서대로).
2. render.py로 이미지를 만들고 printer로 인쇄한다.
3. 성공하면 `printed`를 보낸다.
4. 실패하면 `error`를 보내고 30초 뒤 다시 한다. 3번 실패하면 그 편지는 멈춘다.
   서버에는 printed_at이 비어 있으므로 다음 재연결(hello) 때 다시 받는다.

깃발, LED, 소리는 아직 없다. 인쇄가 끝나면 `on_letter_printed`를 부르니 거기에 붙이면 된다.
"""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from typing import Any

from agent.printer import Printer, PrintResult
from agent.render import PrintableLetter, render_letter

logger = logging.getLogger(__name__)

SendEvent = Callable[[str, dict[str, Any]], Awaitable[bool]]

PRINT_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 30
# 서버가 printed를 못 받고 재연결 때 같은 편지를 다시 보내면 또 찍지 않고 printed만 다시 보낸다.
REMEMBERED_PRINTED_LETTERS = 50


async def _no_op_send(event: str, data: dict[str, Any]) -> bool:
    return False


class MailboxController:
    def __init__(
        self,
        printer: Printer,
        retry_delay: float = RETRY_DELAY_SECONDS,
        print_attempts: int = PRINT_ATTEMPTS,
    ) -> None:
        self._printer = printer
        self._retry_delay = retry_delay
        self._print_attempts = print_attempts
        self._send: SendEvent = _no_op_send
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._waiting_ids: set[int] = set()
        self._printed_ids: OrderedDict[int, None] = OrderedDict()
        self.on_letter_printed: Callable[[dict[str, Any]], Awaitable[None]] | None = None

    def attach_sender(self, send: SendEvent) -> None:
        self._send = send

    def printer_ok(self) -> bool:
        return self._printer.is_ready()

    async def handle_server_event(self, event: str, data: dict[str, Any]) -> None:
        if event == "new_letter":
            await self._enqueue_letter(data)
            return
        logger.warning("unknown server event %s", event)

    async def _enqueue_letter(self, data: dict[str, Any]) -> None:
        letter_id = data.get("id")
        if not isinstance(letter_id, int):
            logger.warning("new_letter without valid id; ignored")
            return
        if letter_id in self._printed_ids:
            logger.info("letter %s already printed; resending printed", letter_id)
            await self._send("printed", {"letter_id": letter_id})
            return
        if letter_id in self._waiting_ids:
            logger.info("letter %s already queued", letter_id)
            return
        self._waiting_ids.add(letter_id)
        # 편지 본문은 로그에 남기지 않는다.
        logger.info("queued letter %s (type=%s)", letter_id, data.get("type"))
        await self._queue.put(data)

    async def run_print_worker(self) -> None:
        while True:
            data = await self._queue.get()
            try:
                await self._print_with_retry(data)
            except Exception:
                logger.exception("unexpected error while printing letter %s", data.get("id"))
            finally:
                self._waiting_ids.discard(data["id"])
                self._queue.task_done()

    async def _print_with_retry(self, data: dict[str, Any]) -> None:
        letter_id = data["id"]
        try:
            image = render_letter(PrintableLetter.from_event_data(data))
        except Exception:
            # 이미지가 안 만들어지는 편지는 다시 해도 같으므로 바로 알린다.
            logger.exception("cannot render letter %s", letter_id)
            await self._send("error", {"code": "print_failed", "letter_id": letter_id})
            return

        for attempt in range(1, self._print_attempts + 1):
            result: PrintResult = await asyncio.to_thread(self._printer.print_image, image)
            if result.ok:
                self._remember_printed(letter_id)
                logger.info("printed letter %s", letter_id)
                await self._send("printed", {"letter_id": letter_id})
                if self.on_letter_printed is not None:
                    await self.on_letter_printed(data)
                return

            logger.warning("print attempt %d/%d failed for letter %s: %s",
                           attempt, self._print_attempts, letter_id, result.error_code)
            await self._send("error", {"code": result.error_code, "letter_id": letter_id})
            if attempt < self._print_attempts:
                await asyncio.sleep(self._retry_delay)

        logger.error("giving up letter %s after %d attempts; will retry on reconnect", letter_id, self._print_attempts)

    def _remember_printed(self, letter_id: int) -> None:
        self._printed_ids[letter_id] = None
        while len(self._printed_ids) > REMEMBERED_PRINTED_LETTERS:
            self._printed_ids.popitem(last=False)
