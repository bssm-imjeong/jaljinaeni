"""서버 이벤트를 우체통 동작으로 잇는다 (docs/DEVICE.md 3장).

new_letter를 받으면:
1. 화면에 바로 띄우고(`unread_letters`), 큐에 넣어 한 번에 하나씩 인쇄한다 (인쇄 중 새 편지가 와도 순서대로).
2. render.py로 이미지를 만들고 printer로 인쇄한다.
3. 성공하면 `printed`를 보낸다.
4. 실패하면 `error`를 보내고 30초 뒤 다시 한다. 3번 실패하면 그 편지는 멈춘다.
   서버에는 printed_at이 비어 있으므로 다음 재연결(hello) 때 다시 받는다.

LED, 소리, 아케이드 버튼은 hardware.py가 붙인다. 편지를 받으면 바로 `on_letter_received`(깃발·LED·소리),
인쇄가 끝나면 `on_letter_printed`(종이 센서), 버튼이 눌려
서버로 보내지면 `on_pressed`를 부른다. 인쇄한 편지 이미지(PNG)는 `letter_image(id)`로 화면에 보여준다.

화면 버튼(로컬 API, local_api.py)이 누르면:
- `press_quick_reply`: `quick_reply`를 보낸다. 서버가 읽음 처리도 같이 하므로 `read`는 따로 보내지 않는다.
- `press_read`: `read`(`source: button`)를 보낸다.
- 둘 다 3초 안에 다시 누르면 무시하고, 연결이 없으면 모아 뒀다가 다시 붙으면 보낸다 (ws_client.py).
- 누르면 "편지 있음" 상태(`unread_letters`)를 비운다.
- 인쇄가 끝나기 전에 누르면 서버는 아직 인쇄 안 된 그 편지를 읽음으로 바꾸지 않는다.
  그래서 인쇄가 끝나 `printed`를 보낸 다음 `read`를 한 번 더 보낸다.

어르신이 2명 이상이면 (서버가 hello 뒤에 `device_info`로 알려 준다) 답장 버튼을 눌러도 바로 보내지 않는다.
화면에 "누가 보내세요?"가 뜨고(`pending_reply`), 이름을 고르면(`choose_reply_sender`) `resident_id`를 붙여 보낸다.
10초 안에 안 고르면 `resident_id` 없이 보낸다 (서버가 우체통 이름으로 보낸다). 고르는 동안에도 부저·소리는 바로 난다.

이미지 만들기나 인쇄가 실패하면 `print_failed`와 `print_error_code`가 켜지고, 3번 다 실패한 편지는
`failed_letters`에 남는다. 화면의 "종이 넣었어요" / "다시 해 보기"(`retry_failed_letters`)를 누르면 다시 큐에 넣는다.
버튼을 안 눌러도 `watch_printer`가 프린터가 다시 준비되면(맥이 깨어나면 등) 알아서 다시 넣는다.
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
from agent.render import DEFAULT_PRINT_LAYOUT, PrintableLetter, PrintLayout, render_letter

logger = logging.getLogger(__name__)

# send(event, data, buffer_if_offline=False) -> 보냈으면 True (ws_client.ServerConnection.send)
SendEvent = Callable[..., Awaitable[bool]]

PRINT_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 30
# 멈춘 편지가 있을 때 프린터가 다시 준비됐는지 보는 간격(초)
PRINTER_WATCH_SECONDS = 15
# 서버가 printed를 못 받고 재연결 때 같은 편지를 다시 보내면 또 찍지 않고 printed만 다시 보낸다.
REMEMBERED_PRINTED_LETTERS = 50
# 같은 종류의 버튼(답장끼리, 읽음끼리)을 연속으로 눌러도 이 시간(초)에 한 번만 보낸다 (docs/DEVICE.md 3장).
# 답장과 읽음은 따로 센다. 종이를 꺼내(센서 읽음) 바로 답장 버튼을 눌러도 답장이 무시되면 안 된다.
BUTTON_COOLDOWN_SECONDS = 3
# 화면에 보여줄 안 읽은 편지 최대 개수
REMEMBERED_UNREAD_LETTERS = 10

# 버튼 답장 코드 (docs/API.md 빠른 답장 문구)
QUICK_REPLIES = ("thanks", "love", "miss")

# 버튼을 눌렀을 때 결과
PRESS_SENT = "sent"  # 서버로 보냈다
PRESS_QUEUED = "queued"  # 연결이 없어서 모아 뒀다. 다시 붙으면 보낸다
PRESS_IGNORED = "ignored"  # 3초 안에 또 눌러서 무시했다
PRESS_CHOOSING = "choosing"  # 어르신이 여럿이라 화면에서 누가 보내는지 고르는 중이다
PRESS_NO_LETTER = "no_letter"  # 안 읽은 편지가 없어서 답장을 보내지 않았다 (docs/SPEC.md F4)

# 받기 QR로 확인된 뒤 "○○님 편지를 인쇄해요"를 보여주는 시간(초)
PICKUP_USER_SHOW_SECONDS = 30

# "누가 보내세요?"를 기다리는 시간(초). 지나면 고르지 않은 채로 보낸다 (docs/SPEC.md)
REPLY_CHOOSE_SECONDS = 10

# 화면이 2초마다 로컬 API를 부른다. 이만큼(초) 안 불렀으면 화면이 안 떠 있는 것이다
SCREEN_OPEN_SECONDS = 10


# 편지를 이미지로 만들지 못했다 (폰트 없음 등). 인쇄 오류 코드는 printer.py
ERROR_RENDER_FAILED = "render_failed"
# 관리자 페이지에 보낼 오류 설명 최대 길이
ERROR_DETAIL_MAX_LENGTH = 500


def _describe_error(error: Exception) -> str:
    """예외 이름과 메시지. 편지 본문은 넣지 않는다."""
    return f"{type(error).__name__}: {error}"[:ERROR_DETAIL_MAX_LENGTH]


def _parse_utc(value: str) -> datetime:
    """"2026-12-13T09:00:00Z" → aware datetime. 형식이 틀리면 아주 옛날(=만료)로 본다."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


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
        reply_choose_seconds: float = REPLY_CHOOSE_SECONDS,
        print_layout: PrintLayout = DEFAULT_PRINT_LAYOUT,
    ) -> None:
        self._printer = printer
        # 인쇄 크기 (receipt / a4). 관리자 페이지에서 바꾸면 다음 편지부터 쓴다
        self._print_layout: PrintLayout = print_layout
        self._retry_delay = retry_delay
        self._print_attempts = print_attempts
        self._send: SendEvent = _no_op_send
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._waiting_ids: set[int] = set()
        # 편지와 테스트 종이가 한 번에 하나씩 인쇄되게 한다
        self._print_lock = asyncio.Lock()
        # 화면이 마지막으로 상태를 물어본 시각 (local_api /status)
        self._screen_seen_at: float | None = None
        self._printed_ids: OrderedDict[int, None] = OrderedDict()
        self.on_letter_printed: Callable[[dict[str, Any]], Awaitable[None]] | None = None
        # 새 편지를 받아 화면에 띄울 때 (인쇄 전). 깃발·LED·소리로 알린다. 인쇄를 막지 않게 바로 돌아와야 한다
        self.on_letter_received: Callable[[dict[str, Any]], None] | None = None
        # 버튼(아케이드·화면)이 눌려서 보냈거나 모아 뒀을 때. 인자는 "quick_reply:love" / "read"
        self.on_pressed: Callable[[str], Awaitable[None]] | None = None
        # 인쇄한 편지 이미지 PNG (화면 미리보기용). 최근 것만 둔다
        self._letter_images: OrderedDict[int, bytes] = OrderedDict()
        self._button_cooldown = button_cooldown
        self._clock = clock
        # 종류(quick_reply / read)별 마지막으로 받아들인 누름 시각
        self._last_press_at: dict[str, float] = {}
        # 도착했지만 아직 안 읽은 편지 (화면 표시용). 인쇄를 기다리지 않고 받자마자 넣는다.
        # 에이전트를 다시 켜면 비어 있다.
        self._unread_letters: list[dict[str, Any]] = []
        # 인쇄가 끝나기 전에 화면에서 읽거나 답장한 편지. 인쇄 뒤 서버에 읽음을 다시 알린다.
        self._read_before_print: set[int] = set()
        # 아직 답장하지 않은 편지가 있는지. 편지를 받으면 켜고 답장을 보내면 끈다. 읽음(종이 꺼냄)으로는 끄지 않는다.
        # 꺼져 있으면 답장 버튼은 보내지 않는다 (PRESS_NO_LETTER).
        self._has_letter_to_reply = False
        # 마지막으로 보낸 버튼 답장 {"reply", "pressed_at"} (화면의 "지난 답장")
        self._last_quick_reply: dict[str, str] | None = None
        # 마지막 인쇄 시도가 실패했는지 (화면의 "종이가 다 떨어졌어요")
        self._print_failed = False
        # 마지막 실패의 오류 코드 (render_failed, paper_out, ...). 화면 문구를 고른다.
        self._print_error_code: str | None = None
        # 3번 다 실패해서 멈춘 편지. "종이 넣었어요"를 누르면 다시 인쇄한다.
        self._failed_letters: OrderedDict[int, dict[str, Any]] = OrderedDict()
        # 이 우체통의 어르신 [{"id", "name"}] (서버 device_info). 받기 전에는 비어 있고, 그때는 묻지 않는다.
        self._residents: list[dict[str, Any]] = []
        # 공공장소 우체통 (docs/SPEC.md F11). 서버에서 기다리는 편지 수, 받기 QR 주소·만료 시각(ISO, Z)
        self._pickup_waiting_count = 0
        self._pickup_url: str | None = None
        self._pickup_expires_at: str | None = None
        # 받기 QR로 확인된 사람 이름. 화면에 "○○님 편지를 인쇄해요"를 잠깐 띄운다
        self._pickup_user_name: str | None = None
        self._pickup_user_shown_until = 0.0
        self._reply_choose_seconds = reply_choose_seconds
        # 누가 보내는지 고르는 중인 답장 {"reply", "deadline"}. 없으면 None
        self._pending_reply: dict[str, Any] | None = None
        self._pending_reply_task: asyncio.Task[None] | None = None

    def attach_sender(self, send: SendEvent) -> None:
        self._send = send

    def printer_ok(self) -> bool:
        return self._printer.is_ready()

    def replace_printer(self, printer: Printer) -> None:
        """관리자 페이지에서 프린터를 바꿨다. 지금 인쇄 중인 편지는 이전 프린터로 끝나고, 다음 편지부터 새 프린터를 쓴다."""
        self._printer = printer

    def set_print_layout(self, layout: PrintLayout) -> None:
        """관리자 페이지에서 인쇄 크기를 바꿨다. 지금 인쇄 중인 편지는 이전 크기로 끝난다."""
        self._print_layout = layout

    async def handle_server_event(self, event: str, data: dict[str, Any]) -> None:
        if event == "new_letter":
            await self._enqueue_letter(data)
            return
        if event == "device_info":
            self._set_residents(data.get("residents"))
            self._restore_unread(data.get("unread_letters"))
            return
        if event == "letters_waiting":
            self._set_pickup_waiting_count(data.get("count"))
            return
        if event == "pickup_code":
            self._set_pickup_code(data.get("url"), data.get("expires_at"))
            return
        if event == "pickup_ok":
            self._pickup_url = None
            self._pickup_expires_at = None
            user_name = data.get("user_name")
            self._pickup_user_name = user_name if isinstance(user_name, str) and user_name else None
            self._pickup_user_shown_until = self._clock() + PICKUP_USER_SHOW_SECONDS
            logger.info("pickup confirmed; letters will be printed")
            return
        logger.warning("unknown server event %s", event)

    # ---- 공공장소 우체통 (docs/SPEC.md F11) ----

    def _set_pickup_waiting_count(self, count: Any) -> None:
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            logger.warning("letters_waiting with invalid count; ignored")
            return
        self._pickup_waiting_count = count
        if count == 0:
            # 받을 편지가 없으면 QR도 필요 없다.
            self._pickup_url = None
            self._pickup_expires_at = None
        logger.info("%d letters waiting for pickup", count)

    def _set_pickup_code(self, url: Any, expires_at: Any) -> None:
        if not isinstance(url, str) or not url.startswith(("https://", "http://")) or not isinstance(expires_at, str):
            logger.warning("pickup_code with invalid url or expires_at; ignored")
            return
        # 주소에 1회용 코드가 들어 있어서 로그에 남기지 않는다.
        self._pickup_url = url
        self._pickup_expires_at = expires_at
        logger.info("pickup code received (expires %s)", expires_at)

    async def start_pickup(self) -> bool:
        """화면의 [편지 받기]. 서버에 받기 QR을 달라고 한다. 연결이 없으면 False (모아 두지 않는다)."""
        return await self._send("pickup_start", {})

    @property
    def pickup_waiting_count(self) -> int:
        return self._pickup_waiting_count

    @property
    def pickup_url(self) -> str | None:
        """받기 QR 주소. 만료됐으면 None"""
        if self._pickup_url is None or self._pickup_expires_at is None:
            return None
        if _parse_utc(self._pickup_expires_at) <= datetime.now(timezone.utc):
            return None
        return self._pickup_url

    @property
    def pickup_expires_at(self) -> str | None:
        return self._pickup_expires_at if self.pickup_url is not None else None

    @property
    def pickup_user_name(self) -> str | None:
        if self._pickup_user_name is None or self._clock() >= self._pickup_user_shown_until:
            return None
        return self._pickup_user_name

    def _set_residents(self, residents: Any) -> None:
        if not isinstance(residents, list):
            logger.warning("device_info without residents list; ignored")
            return
        self._residents = [
            {"id": resident["id"], "name": resident["name"]}
            for resident in residents
            if isinstance(resident, dict)
            and isinstance(resident.get("id"), int)
            and not isinstance(resident.get("id"), bool)
            and isinstance(resident.get("name"), str)
        ]
        logger.info("device_info: %d residents", len(self._residents))

    def _restore_unread(self, letters: Any) -> None:
        """에이전트를 다시 켜면 "편지 있음"이 비어 있다. 서버가 아는 인쇄됐지만 안 읽은 편지로 채운다."""
        if not isinstance(letters, list) or self._unread_letters:
            return
        for letter in letters:
            if isinstance(letter, dict) and isinstance(letter.get("id"), int):
                self._remember_unread(letter)
        if self._unread_letters:
            logger.info("restored %d unread letters from server", len(self._unread_letters))

    @property
    def residents(self) -> list[dict[str, Any]]:
        """이 우체통의 어르신. 화면 순서다."""
        return [dict(resident) for resident in self._residents]

    async def _enqueue_letter(self, data: dict[str, Any]) -> None:
        letter_id = data.get("id")
        if not isinstance(letter_id, int):
            logger.warning("new_letter without valid id; ignored")
            return
        if letter_id in self._printed_ids:
            logger.info("letter %s already printed; resending printed", letter_id)
            await self._report_printed(letter_id)
            return
        if letter_id in self._waiting_ids:
            logger.info("letter %s already queued", letter_id)
            return
        self._waiting_ids.add(letter_id)
        # 편지 본문은 로그에 남기지 않는다.
        logger.info("queued letter %s (type=%s)", letter_id, data.get("type"))
        # 인쇄(약 8초)를 기다리지 않고 화면에 바로 띄우고 소리로 알린다.
        # 이미 읽은 편지나 이미 알린 편지를 다시 인쇄하는 거면(종이를 넣은 뒤 등) 또 알리지 않는다.
        if letter_id not in self._read_before_print and self._remember_unread(data):
            if self.on_letter_received is not None:
                self.on_letter_received(data)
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
                logger.info("printed letter %s", letter_id)
                # 시연 편지(local_api /demo/letter)는 서버에 없는 편지라 알리지 않는다
                already_read = letter_id in self._read_before_print
                if data.get("demo"):
                    self._read_before_print.discard(letter_id)
                else:
                    await self._report_printed(letter_id)
                # 인쇄되는 동안 이미 읽었으면 종이를 꺼내는지 볼 필요가 없다
                if self.on_letter_printed is not None and not already_read:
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
        logger.error("giving up letter %s after %d attempts; will retry when printer is ready", letter_id, self._print_attempts)

    async def _report_printed(self, letter_id: int) -> None:
        """`printed`를 보낸다. 인쇄가 끝나기 전에 읽은 편지면 이어서 `read`도 보낸다.

        연결이 끊겨 printed를 못 보냈으면 read도 미룬다. 다시 붙으면 서버가 같은 편지를 또 보내서 여기로 온다.
        """
        sent = await self._send("printed", {"letter_id": letter_id})
        if sent and letter_id in self._read_before_print:
            self._read_before_print.discard(letter_id)
            await self._send("read", {"source": "button"}, buffer_if_offline=True)

    async def watch_printer(self, interval: float = PRINTER_WATCH_SECONDS) -> None:
        """멈춘 편지가 있으면 interval마다 프린터를 확인하고, 준비되면 다시 인쇄한다.

        맥이 잠들었다 깨어나거나 프린터를 다시 켰을 때 버튼을 누르지 않아도 바로 나오게 하기 위해서다.
        """
        while True:
            await asyncio.sleep(interval)
            if not self._failed_letters:
                continue
            try:
                ready = await asyncio.to_thread(self._printer.is_ready)
            except Exception:
                logger.exception("cannot check printer")
                continue
            if ready:
                logger.info("printer is ready again")
                await self.retry_failed_letters()

    async def _render_and_print(self, data: dict[str, Any]) -> tuple[str | None, str | None]:
        """성공하면 (None, None), 실패하면 (오류 코드, 설명)"""
        try:
            # 이미지를 만드는 동안에도 화면(local_api)이 바로 바뀌게 다른 스레드에서 한다
            image = await asyncio.to_thread(render_letter, PrintableLetter.from_event_data(data), self._print_layout)
        except Exception as error:
            logger.exception("cannot render letter %s", data["id"])
            return ERROR_RENDER_FAILED, _describe_error(error)

        self._remember_image(data["id"], image)
        async with self._print_lock:
            result: PrintResult = await asyncio.to_thread(self._printer.print_image, image)
        if result.ok:
            return None, None
        return result.error_code, None

    # ---- 관리자 테스트 (self_test.py) ----

    def note_screen_poll(self) -> None:
        self._screen_seen_at = self._clock()

    @property
    def screen_open(self) -> bool:
        return self._screen_seen_at is not None and self._clock() - self._screen_seen_at < SCREEN_OPEN_SECONDS

    def show_test_letter(self, data: dict[str, Any]) -> None:
        """테스트 편지를 화면에 띄운다. 답장 버튼을 눌러도 가족에게 답장이 가지 않게 답장할 편지로 세지 않는다."""
        had_letter_to_reply = self._has_letter_to_reply
        self._remember_unread(data)
        self._has_letter_to_reply = had_letter_to_reply

    async def print_test_letter(self, data: dict[str, Any]) -> str | None:
        """테스트 종이를 한 번만 인쇄한다. 성공하면 None, 실패하면 오류 코드. 실패해도 다시 하거나 남겨 두지 않는다."""
        error_code, _ = await self._render_and_print(data)
        return error_code

    def hide_letter(self, letter_id: int) -> None:
        """서버에 읽음을 보내지 않고 화면에서만 내린다."""
        self._unread_letters = [letter for letter in self._unread_letters if letter["id"] != letter_id]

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

    def _remember_unread(self, data: dict[str, Any]) -> bool:
        """화면에 띄울 편지로 넣는다. 이미 떠 있는 편지면 False"""
        self._has_letter_to_reply = True
        if any(letter["id"] == data["id"] for letter in self._unread_letters):
            return False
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
        return True

    def _clear_unread(self, only_printed: bool = False) -> None:
        """읽음·답장을 눌렀다. 아직 인쇄가 안 끝난 편지는 따로 기억해 둔다.

        only_printed: 종이를 꺼낸 것이면 인쇄된 편지만 읽은 것이다. 아직 인쇄 중인 편지는 화면에 남긴다.
        """
        not_printed = (self._waiting_ids | self._failed_letters.keys()) - self._printed_ids.keys()
        if only_printed:
            self._unread_letters = [letter for letter in self._unread_letters if letter["id"] in not_printed]
            return
        self._read_before_print |= not_printed
        self._unread_letters.clear()

    @property
    def unread_letters(self) -> list[dict[str, Any]]:
        """도착했고 아직 안 읽은 편지 (인쇄 중인 편지도 있다). 오래된 순서다."""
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
        """답장 버튼 (아케이드·화면). PRESS_SENT / PRESS_QUEUED / PRESS_IGNORED / PRESS_CHOOSING / PRESS_NO_LETTER 를 돌려준다.

        답장할 편지(받은 뒤 아직 답장 안 한 편지)가 없으면 보내지 않고 PRESS_NO_LETTER
        ("아직 온 편지가 없어요" 안내음). 쿨다운과 지난 답장은 그대로다.

        어르신이 2명 이상이면 PRESS_CHOOSING을 돌려주고, 화면에서 고르거나 10초가 지나면 보낸다.
        어르신이 1명이면 묻지 않고 그 사람으로 보낸다.
        """
        if reply not in QUICK_REPLIES:
            raise ValueError(f"unknown quick reply: {reply!r}")
        # 방금 답장한 뒤 튄 누름이면 "편지 없음" 안내음이 답장 안내음을 끊지 않게 먼저 무시한다
        if self._in_cooldown("quick_reply"):
            logger.info("button quick_reply ignored (pressed again within %.0fs)", self._button_cooldown)
            return PRESS_IGNORED
        if not self._has_letter_to_reply and self._pending_reply is None:
            logger.info("button quick_reply ignored (no letter to reply to)")
            await self._notify_pressed(PRESS_NO_LETTER)
            return PRESS_NO_LETTER
        if not self._accept_press("quick_reply"):
            return PRESS_IGNORED
        self._has_letter_to_reply = False
        # 앞 답장을 아직 고르는 중이었으면 그 답장은 고르지 않은 채로 먼저 보낸다. 눌린 답장이 사라지면 안 된다.
        await self._send_pending_reply(resident_id=None)
        self._last_quick_reply = {"reply": reply, "pressed_at": _utc_now_iso()}
        label = f"quick_reply:{reply}"

        if len(self._residents) >= 2:
            self._clear_unread()
            self._pending_reply = {"reply": reply, "deadline": self._clock() + self._reply_choose_seconds}
            self._pending_reply_task = asyncio.create_task(self._send_pending_reply_after_timeout())
            logger.info("button quick_reply waiting for sender choice (%d residents)", len(self._residents))
            await self._notify_pressed(label)
            return PRESS_CHOOSING

        data: dict[str, Any] = {"reply": reply}
        if len(self._residents) == 1:
            data["resident_id"] = self._residents[0]["id"]
        return await self._send_press("quick_reply", data, label)

    @property
    def pending_reply(self) -> dict[str, Any] | None:
        """누가 보내는지 고르는 중인 답장 {"reply", "seconds_left"}. 없으면 None"""
        if self._pending_reply is None:
            return None
        seconds_left = max(0, round(self._pending_reply["deadline"] - self._clock()))
        return {"reply": self._pending_reply["reply"], "seconds_left": seconds_left}

    async def choose_reply_sender(self, resident_id: int | None) -> str:
        """"누가 보내세요?"에서 고른 어르신으로 답장을 보낸다. PRESS_SENT / PRESS_QUEUED 를 돌려준다.

        고르는 중인 답장이 없으면(이미 10초가 지나 보냄) LookupError, 이 우체통의 어르신이 아니면 ValueError.
        """
        if self._pending_reply is None:
            raise LookupError("no reply is waiting for a sender")
        if resident_id is not None and all(resident["id"] != resident_id for resident in self._residents):
            raise ValueError(f"unknown resident: {resident_id!r}")
        result = await self._send_pending_reply(resident_id)
        # 위에서 고르는 중인 답장이 있는 걸 확인했으니 None일 수 없다.
        return result or PRESS_QUEUED

    async def _send_pending_reply_after_timeout(self) -> None:
        await asyncio.sleep(self._reply_choose_seconds)
        logger.info("no sender chosen in %.0fs; sending reply without resident", self._reply_choose_seconds)
        # 이 태스크 안에서 자기 자신을 취소하지 않게 먼저 비운다.
        self._pending_reply_task = None
        await self._send_pending_reply(resident_id=None)

    async def _send_pending_reply(self, resident_id: int | None) -> str | None:
        """고르는 중인 답장을 보낸다. 없으면 None"""
        pending = self._pending_reply
        if pending is None:
            return None
        self._pending_reply = None
        if self._pending_reply_task is not None:
            self._pending_reply_task.cancel()
            self._pending_reply_task = None
        data: dict[str, Any] = {"reply": pending["reply"]}
        if resident_id is not None:
            data["resident_id"] = resident_id
        sent = await self._send("quick_reply", data, buffer_if_offline=True)
        logger.info("button quick_reply %s (resident chosen: %s)", "sent" if sent else "queued (offline)", resident_id is not None)
        return PRESS_SENT if sent else PRESS_QUEUED

    async def press_read(self, source: str = "button") -> str:
        """읽음을 보낸다. 화면의 "다 읽었어요" 버튼은 button, 종이를 꺼낸 것을 센서가 알아채면 sensor.

        PRESS_SENT / PRESS_QUEUED / PRESS_IGNORED 를 돌려준다.
        """
        if not self._accept_press("read"):
            return PRESS_IGNORED
        return await self._send_press("read", {"source": source}, label="read")

    def _in_cooldown(self, event: str) -> bool:
        last = self._last_press_at.get(event)
        return last is not None and self._clock() - last < self._button_cooldown

    def _accept_press(self, event: str) -> bool:
        """같은 종류(event)를 3초 안에 또 누르면 False"""
        now = self._clock()
        last = self._last_press_at.get(event)
        if last is not None and now - last < self._button_cooldown:
            logger.info("button %s ignored (pressed again within %.0fs)", event, self._button_cooldown)
            return False
        self._last_press_at[event] = now
        return True

    async def _send_press(self, event: str, data: dict[str, Any], label: str) -> str:
        # 답장이나 읽음 버튼을 누르면 서버가 이 우체통이 받은 편지를 모두 읽음으로 바꾼다.
        self._clear_unread(only_printed=data.get("source") == "sensor")
        sent = await self._send(event, data, buffer_if_offline=True)
        logger.info("button %s %s", event, "sent" if sent else "queued (offline)")
        await self._notify_pressed(label)
        return PRESS_SENT if sent else PRESS_QUEUED

    async def _notify_pressed(self, label: str) -> None:
        if self.on_pressed is None:
            return
        try:
            await self.on_pressed(label)
        except Exception:
            logger.exception("on_pressed failed")
