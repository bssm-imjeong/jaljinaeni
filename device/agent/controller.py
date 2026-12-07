"""서버 이벤트를 우체통 동작으로 잇는다 (docs/DEVICE.md 3장).

new_letter를 받으면:
1. 큐에 넣고 한 번에 하나씩 인쇄한다 (인쇄 중 새 편지가 와도 순서대로).
2. render.py로 이미지를 만들고 printer로 인쇄한다.
3. 성공하면 `printed`를 보낸다.
4. 실패하면 `error`를 보내고 30초 뒤 다시 한다. 3번 실패하면 그 편지는 멈춘다.
   서버에는 printed_at이 비어 있으므로 다음 재연결(hello) 때 다시 받는다.

LED, 소리, 아케이드 버튼은 hardware.py가 붙인다. 인쇄가 끝나면 `on_letter_printed`, 버튼이 눌려
서버로 보내지면 `on_pressed`를 부른다. 인쇄한 편지 이미지(PNG)는 `letter_image(id)`로 화면에 보여준다.

화면 버튼(로컬 API, local_api.py)이 누르면:
- `press_quick_reply`: `quick_reply`를 보낸다. 서버가 읽음 처리도 같이 하므로 `read`는 따로 보내지 않는다.
- `press_read`: `read`(`source: button`)를 보낸다.
- 둘 다 3초 안에 다시 누르면 무시하고, 연결이 없으면 모아 뒀다가 다시 붙으면 보낸다 (ws_client.py).
- 누르면 "편지 있음" 상태(`unread_letters`)를 비운다.

이미지 만들기나 인쇄가 실패하면 `print_failed`와 `print_error_code`가 켜지고, 3번 다 실패한 편지는
`failed_letters`에 남는다. 화면의 "종이 넣었어요" / "다시 해 보기"(`retry_failed_letters`)를 누르면 다시 큐에 넣는다.
"""

from __future__ import annotations

import asyncio
import io
import logging
import time
from collections import OrderedDict
from datetime import datetime, timezone
from collections.abc import Awaitable, Callable
from typing import Any

from agent.printer import Printer, PrintResult
from agent.render import PrintableLetter, render_letter

logger = logging.getLogger(__name__)

# send(event, data, buffer_if_offline=False) -> 보냈으면 True (ws_client.ServerConnection.send)
SendEvent = Callable[..., Awaitable[bool]]

PRINT_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 30
# 서버가 printed를 못 받고 재연결 때 같은 편지를 다시 보내면 또 찍지 않고 printed만 다시 보낸다.
REMEMBERED_PRINTED_LETTERS = 50
# 버튼을 연속으로 눌러도 이 시간(초)에 한 번만 보낸다 (docs/DEVICE.md 3장)
BUTTON_COOLDOWN_SECONDS = 3
# 화면에 보여줄 안 읽은 편지 최대 개수
REMEMBERED_UNREAD_LETTERS = 10

# 버튼 답장 코드 (docs/API.md 빠른 답장 문구)
QUICK_REPLIES = ("thanks", "love", "miss")

# 버튼을 눌렀을 때 결과
PRESS_SENT = "sent"  # 서버로 보냈다
PRESS_QUEUED = "queued"  # 연결이 없어서 모아 뒀다. 다시 붙으면 보낸다
PRESS_IGNORED = "ignored"  # 3초 안에 또 눌러서 무시했다


# 편지를 이미지로 만들지 못했다 (폰트 없음 등). 인쇄 오류 코드는 printer.py
ERROR_RENDER_FAILED = "render_failed"
# 관리자 페이지에 보낼 오류 설명 최대 길이
ERROR_DETAIL_MAX_LENGTH = 500


def _describe_error(error: Exception) -> str:
    """예외 이름과 메시지. 편지 본문은 넣지 않는다."""
    return f"{type(error).__name__}: {error}"[:ERROR_DETAIL_MAX_LENGTH]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


async def _no_op_send(event: str, data: dict[str, Any], buffer_if_offline: bool = False) -> bool:
    return False


class MailboxController:
    def __init__(
        self,
        printer: Printer,
        retry_delay: float = RETRY_DELAY_SECONDS,
        print_attempts: int = PRINT_ATTEMPTS,
        button_cooldown: float = BUTTON_COOLDOWN_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._printer = printer
        self._retry_delay = retry_delay
        self._print_attempts = print_attempts
        self._send: SendEvent = _no_op_send
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._waiting_ids: set[int] = set()
        self._printed_ids: OrderedDict[int, None] = OrderedDict()
        self.on_letter_printed: Callable[[dict[str, Any]], Awaitable[None]] | None = None
        # 버튼(아케이드·화면)이 눌려서 보냈거나 모아 뒀을 때. 인자는 "quick_reply:love" / "read"
        self.on_pressed: Callable[[str], Awaitable[None]] | None = None
        # 인쇄한 편지 이미지 PNG (화면 미리보기용). 최근 것만 둔다
        self._letter_images: OrderedDict[int, bytes] = OrderedDict()
        self._button_cooldown = button_cooldown
        self._clock = clock
        self._last_press_at: float | None = None
        # 인쇄했지만 아직 안 읽은 편지 (화면 표시용). 에이전트를 다시 켜면 비어 있다.
        self._unread_letters: list[dict[str, Any]] = []
        # 마지막으로 보낸 버튼 답장 {"reply", "pressed_at"} (화면의 "지난 답장")
        self._last_quick_reply: dict[str, str] | None = None
        # 마지막 인쇄 시도가 실패했는지 (화면의 "종이가 다 떨어졌어요")
        self._print_failed = False
        # 마지막 실패의 오류 코드 (render_failed, paper_out, ...). 화면 문구를 고른다.
        self._print_error_code: str | None = None
        # 3번 다 실패해서 멈춘 편지. "종이 넣었어요"를 누르면 다시 인쇄한다.
        self._failed_letters: OrderedDict[int, dict[str, Any]] = OrderedDict()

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
        """이미지 만들기와 인쇄를 묶어서 최대 3번 한다.

        실패할 때마다 `error`를 보내고, 마지막 실패에는 `gave_up: true`를 붙인다.
        서버는 gave_up인 오류를 관리자 페이지용으로 저장한다.
        이미지 만들기 실패(폰트 없음 등)도 다시 시도한다. 그사이 폰트를 넣으면 될 수 있다.
        """
        letter_id = data["id"]
        for attempt in range(1, self._print_attempts + 1):
            error_code, detail = await self._render_and_print(data)
            if error_code is None:
                self._print_failed = False
                self._print_error_code = None
                self._failed_letters.pop(letter_id, None)
                self._remember_printed(letter_id)
                self._remember_unread(data)
                logger.info("printed letter %s", letter_id)
                # 시연 편지(local_api /demo/letter)는 서버에 없는 편지라 알리지 않는다
                if not data.get("demo"):
                    await self._send("printed", {"letter_id": letter_id})
                if self.on_letter_printed is not None:
                    await self.on_letter_printed(data)
                return

            self._print_failed = True
            self._print_error_code = error_code
            gave_up = attempt == self._print_attempts
            logger.warning("print attempt %d/%d failed for letter %s: %s",
                           attempt, self._print_attempts, letter_id, error_code)
            error_data: dict[str, Any] = {
                "code": error_code,
                "letter_id": letter_id,
                "attempts": attempt,
                "gave_up": gave_up,
            }
            if detail:
                error_data["detail"] = detail
            if not data.get("demo"):
                await self._send("error", error_data)
            if not gave_up:
                await asyncio.sleep(self._retry_delay)

        self._failed_letters[letter_id] = data
        logger.error("giving up letter %s after %d attempts; will retry on reconnect", letter_id, self._print_attempts)

    async def _render_and_print(self, data: dict[str, Any]) -> tuple[str | None, str | None]:
        """성공하면 (None, None), 실패하면 (오류 코드, 설명)"""
        try:
            image = render_letter(PrintableLetter.from_event_data(data))
        except Exception as error:
            logger.exception("cannot render letter %s", data["id"])
            return ERROR_RENDER_FAILED, _describe_error(error)

        result: PrintResult = await asyncio.to_thread(self._printer.print_image, image)
        if result.ok:
            self._remember_image(data["id"], image)
            return None, None
        return result.error_code, None

    def _remember_printed(self, letter_id: int) -> None:
        self._printed_ids[letter_id] = None
        while len(self._printed_ids) > REMEMBERED_PRINTED_LETTERS:
            self._printed_ids.popitem(last=False)

    def _remember_image(self, letter_id: int, image: Any) -> None:
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        self._letter_images[letter_id] = buffer.getvalue()
        while len(self._letter_images) > REMEMBERED_UNREAD_LETTERS:
            self._letter_images.popitem(last=False)

    def letter_image(self, letter_id: int) -> bytes | None:
        """인쇄한 편지 이미지 PNG. 없으면 None"""
        return self._letter_images.get(letter_id)

    @property
    def has_unread(self) -> bool:
        return bool(self._unread_letters)

    def _remember_unread(self, data: dict[str, Any]) -> None:
        self._unread_letters.append(
            {
                "id": data["id"],
                "type": data.get("type", "text"),
                "sender_name": data.get("sender_name") or "",
                "content": data.get("content", ""),
                "created_at": data.get("created_at"),
            }
        )
        del self._unread_letters[:-REMEMBERED_UNREAD_LETTERS]

    @property
    def unread_letters(self) -> list[dict[str, Any]]:
        """인쇄됐고 아직 안 읽은 편지. 오래된 순서다."""
        return list(self._unread_letters)

    @property
    def last_quick_reply(self) -> dict[str, str] | None:
        return dict(self._last_quick_reply) if self._last_quick_reply else None

    @property
    def print_failed(self) -> bool:
        return self._print_failed

    @property
    def print_error_code(self) -> str | None:
        return self._print_error_code

    @property
    def gave_up_letter_count(self) -> int:
        """3번 다 실패해서 멈춘 편지 수. 0보다 크면 화면에 "다시 해 보기" 버튼을 보여준다."""
        return len(self._failed_letters)

    @property
    def waiting_letter_count(self) -> int:
        """인쇄를 기다리는 편지 수 (큐에 있는 것 + 실패해서 멈춘 것)"""
        return len(self._waiting_ids) + len(self._failed_letters)

    async def retry_failed_letters(self) -> int:
        """종이를 넣은 뒤 실패한 편지를 다시 큐에 넣는다. 다시 넣은 개수를 돌려준다."""
        letters = list(self._failed_letters.values())
        self._failed_letters.clear()
        self._print_failed = False
        self._print_error_code = None
        for data in letters:
            await self._enqueue_letter(data)
        logger.info("retrying %d failed letters", len(letters))
        return len(letters)

    async def press_quick_reply(self, reply: str) -> str:
        """화면의 답장 버튼. PRESS_SENT / PRESS_QUEUED / PRESS_IGNORED 를 돌려준다."""
        if reply not in QUICK_REPLIES:
            raise ValueError(f"unknown quick reply: {reply!r}")
        result = await self._press("quick_reply", {"reply": reply}, label=f"quick_reply:{reply}")
        if result != PRESS_IGNORED:
            self._last_quick_reply = {"reply": reply, "pressed_at": _utc_now_iso()}
        return result

    async def press_read(self, source: str = "button") -> str:
        """읽음을 보낸다. 화면의 "다 읽었어요" 버튼은 button, 종이를 꺼낸 것을 센서가 알아채면 sensor.

        PRESS_SENT / PRESS_QUEUED / PRESS_IGNORED 를 돌려준다.
        """
        return await self._press("read", {"source": source}, label="read")

    async def _press(self, event: str, data: dict[str, Any], label: str) -> str:
        now = self._clock()
        if self._last_press_at is not None and now - self._last_press_at < self._button_cooldown:
            logger.info("button %s ignored (pressed again within %.0fs)", event, self._button_cooldown)
            return PRESS_IGNORED
        self._last_press_at = now

        # 답장이나 읽음 버튼을 누르면 서버가 이 우체통이 받은 편지를 모두 읽음으로 바꾼다.
        self._unread_letters.clear()
        sent = await self._send(event, data, buffer_if_offline=True)
        logger.info("button %s %s", event, "sent" if sent else "queued (offline)")
        if self.on_pressed is not None:
            try:
                await self.on_pressed(label)
            except Exception:
                logger.exception("on_pressed failed")
        return PRESS_SENT if sent else PRESS_QUEUED
