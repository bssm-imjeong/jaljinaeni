"""관리자 화면의 [테스트] 버튼 (docs/API.md self_test_command).

전원을 켠 뒤 우체통이 바로 쓸 수 있는 상태인지 한 번에 본다. 편지가 왔을 때와 똑같이
화면·깃발·LED·부저·안내음을 움직이고 테스트 종이를 한 장 인쇄한 다음, 조금 뒤 원래대로 돌려놓는다.

- 테스트 편지는 서버에 저장되지 않는다. 답장도 보낼 수 없고, 실패해도 나중에 다시 인쇄하지 않는다.
- 항목이 끝날 때마다 self_test_status를 보낸다. 관리자 화면이 그 값을 보여준다.
- 깃발·LED·부저·버튼은 핀을 열었는지까지만 알 수 있다. 실제로 움직였는지는 사람이 본다.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from agent.controller import MailboxController, SendEvent, _utc_now_iso
from agent.hardware import MailboxHardware

logger = logging.getLogger(__name__)

# 서버 편지 id(1부터), 시연 편지 id(9억부터)와 겹치지 않는 값. 한 번에 하나만 돌아서 고정이어도 된다
TEST_LETTER_ID = 999_999_999
TEST_LETTER_TEXT = "테스트 인쇄예요. 이 종이가 나오면 프린터가 잘 되는 거예요."
# 테스트가 끝난 뒤 깃발과 화면을 확인할 시간(초). 지나면 원래대로 돌린다
SHOW_SECONDS = 5.0

STEP_NAMES = ("screen", "printer", "sound", "flag", "led", "buzzer", "buttons")


class SelfTest:
    def __init__(
        self,
        controller: MailboxController,
        hardware: MailboxHardware,
        show_seconds: float = SHOW_SECONDS,
    ) -> None:
        self._controller = controller
        self._hardware = hardware
        self._show_seconds = show_seconds
        self._running = False

    async def run(self, test_id: Any, send: SendEvent) -> None:
        if self._running:
            logger.info("self test already running; ignored")
            return
        self._running = True
        try:
            await self._run(test_id, send)
        finally:
            self._running = False

    async def _run(self, test_id: Any, send: SendEvent) -> None:
        steps: dict[str, dict[str, Any]] = {
            name: {"name": name, "state": "running", "detail": None} for name in STEP_NAMES
        }
        finished = False

        async def report() -> None:
            await send(
                "self_test_status",
                {"test_id": test_id, "running": not finished, "steps": [dict(step) for step in steps.values()]},
            )

        def done(name: str, ok: bool, detail: str | None = None) -> None:
            steps[name] = {"name": name, "state": "ok" if ok else "failed", "detail": None if ok else detail}

        async def check_printer() -> None:
            try:
                error_code = await self._controller.print_test_letter(letter)
            except Exception:
                logger.exception("self test print failed")
                error_code = "print_failed"
            done("printer", error_code is None, error_code)
            await report()

        async def check_sound() -> None:
            try:
                played = await self._hardware.announce_test_letter(letter)
            except Exception:
                logger.exception("self test sound failed")
                played = False
            done("sound", played, "sound_failed")
            await report()

        logger.info("self test started")
        letter = {
            "id": TEST_LETTER_ID,
            "type": "text",
            "sender_name": "",
            "content": TEST_LETTER_TEXT,
            "created_at": _utc_now_iso(),
            "demo": True,
        }
        done("screen", self._controller.screen_open, "screen_closed")
        for name, connected in self._hardware.connected_parts().items():
            done(name, connected, "not_connected")
        await report()

        self._controller.show_test_letter(letter)
        try:
            await asyncio.gather(check_printer(), check_sound())
            await asyncio.sleep(self._show_seconds)
        finally:
            self._controller.hide_letter(TEST_LETTER_ID)
            await self._hardware.settle_after_test()
        finished = True
        await report()
        failed = [name for name, step in steps.items() if step["state"] != "ok"]
        logger.info("self test finished (failed: %s)", ", ".join(failed) or "none")
