"""어르신이 여럿일 때 답장 버튼 뒤 "누가 보내세요?" (docs/SPEC.md, docs/API.md quick_reply.resident_id)"""

import asyncio

import pytest
from fastapi.testclient import TestClient

from agent.controller import PRESS_CHOOSING, PRESS_QUEUED, PRESS_SENT, MailboxController
from agent.local_api import create_local_api
from agent.printer import PrintResult


class FakePrinter:
    def is_ready(self):
        return True

    def print_image(self, image):
        return PrintResult.success()


class FakeSender:
    def __init__(self, connected=True):
        self.connected = connected
        self.sent = []

    async def __call__(self, event, data, buffer_if_offline=False):
        self.sent.append((event, data))
        return self.connected


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


GRANDMA, GRANDPA = 1, 2
TWO_RESIDENTS = {"name": "할머니 우체통", "residents": [{"id": GRANDMA, "name": "할머니"}, {"id": GRANDPA, "name": "할아버지"}]}


def _controller(reply_choose_seconds=10.0):
    clock = FakeClock()
    controller = MailboxController(FakePrinter(), clock=clock, reply_choose_seconds=reply_choose_seconds)
    sender = FakeSender()
    controller.attach_sender(sender)
    pressed = []

    async def on_pressed(label):
        pressed.append(label)

    controller.on_pressed = on_pressed
    # 답장 버튼은 답장할 편지가 있어야 보낸다 (SPEC F4)
    controller._remember_unread({"id": 1, "type": "text", "sender_name": "도윤", "content": "안녕", "created_at": "2026-11-24T08:00:00Z"})
    return controller, sender, clock, pressed


async def test_device_info_sets_residents_and_skips_bad_entries():
    controller, *_ = _controller()

    await controller.handle_server_event(
        "device_info",
        {"residents": [{"id": 1, "name": "할머니"}, {"id": "2", "name": "할아버지"}, {"id": True, "name": "x"}, "oops"]},
    )

    assert controller.residents == [{"id": 1, "name": "할머니"}]


async def test_two_residents_wait_for_choice_then_send_with_resident():
    controller, sender, clock, pressed = _controller()
    await controller.handle_server_event("device_info", TWO_RESIDENTS)

    result = await controller.press_quick_reply("love")

    assert result == PRESS_CHOOSING
    assert sender.sent == []
    # 고르는 동안에도 부저·소리는 바로 난다
    assert pressed == ["quick_reply:love"]
    assert controller.pending_reply == {"reply": "love", "seconds_left": 10}
    clock.now += 4
    assert controller.pending_reply["seconds_left"] == 6

    assert await controller.choose_reply_sender(GRANDPA) == PRESS_SENT
    assert sender.sent == [("quick_reply", {"reply": "love", "resident_id": GRANDPA})]
    assert controller.pending_reply is None


async def test_choosing_nobody_sends_without_resident():
    controller, sender, *_ = _controller()
    await controller.handle_server_event("device_info", TWO_RESIDENTS)
    await controller.press_quick_reply("thanks")

    await controller.choose_reply_sender(None)

    assert sender.sent == [("quick_reply", {"reply": "thanks"})]


async def test_sends_without_resident_after_timeout():
    controller, sender, *_ = _controller(reply_choose_seconds=0.01)
    await controller.handle_server_event("device_info", TWO_RESIDENTS)
    await controller.press_quick_reply("miss")

    await asyncio.sleep(0.05)

    assert sender.sent == [("quick_reply", {"reply": "miss"})]
    assert controller.pending_reply is None
    with pytest.raises(LookupError):
        await controller.choose_reply_sender(GRANDMA)


async def test_one_resident_is_not_asked():
    controller, sender, *_ = _controller()
    await controller.handle_server_event("device_info", {"residents": [{"id": GRANDMA, "name": "할머니"}]})

    assert await controller.press_quick_reply("love") == PRESS_SENT
    assert sender.sent == [("quick_reply", {"reply": "love", "resident_id": GRANDMA})]


async def test_without_device_info_sends_right_away():
    controller, sender, *_ = _controller()

    assert await controller.press_quick_reply("love") == PRESS_SENT
    assert sender.sent == [("quick_reply", {"reply": "love"})]


async def test_new_press_while_choosing_sends_previous_reply_first():
    controller, sender, clock, _ = _controller()
    await controller.handle_server_event("device_info", TWO_RESIDENTS)
    await controller.press_quick_reply("thanks")
    clock.now += 5

    assert await controller.press_quick_reply("love") == PRESS_CHOOSING

    assert sender.sent == [("quick_reply", {"reply": "thanks"})]
    assert controller.pending_reply["reply"] == "love"


async def test_unknown_resident_is_rejected_and_reply_still_waits():
    controller, sender, *_ = _controller()
    await controller.handle_server_event("device_info", TWO_RESIDENTS)
    await controller.press_quick_reply("love")

    with pytest.raises(ValueError):
        await controller.choose_reply_sender(99)

    assert sender.sent == []
    assert controller.pending_reply is not None


async def test_offline_choice_is_queued():
    controller, sender, *_ = _controller()
    sender.connected = False
    await controller.handle_server_event("device_info", TWO_RESIDENTS)
    await controller.press_quick_reply("love")

    assert await controller.choose_reply_sender(GRANDMA) == PRESS_QUEUED


# ---------- 로컬 API (키오스크 화면) ----------


def test_local_api_choosing_flow():
    controller, sender, _, _ = _controller()
    app = create_local_api(controller, "mailbox-a", is_connected=lambda: True, allowed_origins=())

    # with 블록 안에서 이벤트 루프 하나를 계속 쓴다 (10초 타이머 태스크가 요청마다 사라지지 않게)
    with TestClient(app) as client:
        client.portal.call(controller.handle_server_event, "device_info", TWO_RESIDENTS)

        status = client.get("/status").json()
        assert status["residents"] == [{"id": GRANDMA, "name": "할머니"}, {"id": GRANDPA, "name": "할아버지"}]
        assert status["pending_reply"] is None

        assert client.post("/quick-reply", json={"reply": "love"}).json() == {"result": "choosing"}
        assert client.get("/status").json()["pending_reply"] == {"reply": "love", "seconds_left": 10}

        assert client.post("/quick-reply/sender", json={"resident_id": 99}).status_code == 400
        assert client.post("/quick-reply/sender", json={"resident_id": GRANDMA}).json() == {"result": "sent"}
        assert sender.sent == [("quick_reply", {"reply": "love", "resident_id": GRANDMA})]

        # 이미 보냈으면 409
        assert client.post("/quick-reply/sender", json={"resident_id": GRANDMA}).status_code == 409
