import pytest
from fastapi.testclient import TestClient

from agent.controller import MailboxController
from agent.local_api import create_local_api
from agent.printer import PrintResult


class FakePrinter:
    def __init__(self, results=None):
        self.results = list(results or [])

    def is_ready(self):
        return True

    def print_image(self, image):
        return self.results.pop(0) if self.results else PrintResult.success()


class FakeSender:
    """ServerConnection.send 흉내. connected=False면 모아 두고 False를 돌려준다."""

    def __init__(self, connected=True):
        self.connected = connected
        self.sent = []

    async def __call__(self, event, data, buffer_if_offline=False):
        self.sent.append((event, data, buffer_if_offline))
        return self.connected


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


ORIGIN = "https://jal.imjemin.co.kr"


@pytest.fixture
def setup():
    sender, clock = FakeSender(), FakeClock()
    controller = MailboxController(FakePrinter(), clock=clock)
    controller.attach_sender(sender)
    app = create_local_api(controller, "mailbox-a", is_connected=lambda: sender.connected, allowed_origins=(ORIGIN,))
    return TestClient(app), controller, sender, clock


def _unread(controller, letter_id):
    controller._remember_unread(
        {"id": letter_id, "type": "text", "sender_name": "도윤", "content": "잘 지내세요?", "created_at": "2026-11-24T08:00:00Z"}
    )


def test_health(setup):
    client, *_ = setup
    assert client.get("/").json() == {"ok": True, "device_id": "mailbox-a"}


def test_status_shows_unread_letters(setup):
    client, controller, _, _ = setup
    _unread(controller, 12)

    body = client.get("/status").json()

    assert body["device_id"] == "mailbox-a"
    assert body["connected"] is True
    assert body["printer_ok"] is True
    assert [letter["id"] for letter in body["unread_letters"]] == [12]
    assert body["unread_letters"][0]["sender_name"] == "도윤"


def test_quick_reply_sends_event_and_clears_unread(setup):
    client, controller, sender, _ = setup
    _unread(controller, 12)

    response = client.post("/quick-reply", json={"reply": "love"})

    assert response.json() == {"result": "sent"}
    assert sender.sent == [("quick_reply", {"reply": "love"}, True)]
    assert client.get("/status").json()["unread_letters"] == []


def test_quick_reply_rejects_unknown_reply(setup):
    client, _, sender, _ = setup

    response = client.post("/quick-reply", json={"reply": "banana"})

    assert response.status_code == 422
    assert sender.sent == []


def test_read_sends_button_source(setup):
    client, controller, sender, _ = setup
    _unread(controller, 12)

    assert client.post("/read").json() == {"result": "sent"}
    assert sender.sent == [("read", {"source": "button"}, True)]
    assert controller.unread_letters == []


def test_presses_within_three_seconds_are_ignored(setup):
    client, controller, sender, clock = setup
    _unread(controller, 1)

    assert client.post("/quick-reply", json={"reply": "thanks"}).json() == {"result": "sent"}
    clock.now += 2.9
    assert client.post("/quick-reply", json={"reply": "love"}).json() == {"result": "ignored"}
    clock.now += 0.2
    _unread(controller, 2)
    assert client.post("/quick-reply", json={"reply": "miss"}).json() == {"result": "sent"}

    assert [data for _, data, _ in sender.sent] == [{"reply": "thanks"}, {"reply": "miss"}]


def test_reply_right_after_read_is_not_ignored(setup):
    # 종이를 꺼내(센서 읽음) 바로 답장 버튼을 눌러도 답장은 간다. 답장과 읽음은 따로 센다.
    client, controller, sender, clock = setup
    _unread(controller, 1)

    assert client.post("/read").json() == {"result": "sent"}
    clock.now += 0.5
    assert client.post("/quick-reply", json={"reply": "love"}).json() == {"result": "sent"}
    clock.now += 0.5
    assert client.post("/read").json() == {"result": "ignored"}

    assert [event for event, _, _ in sender.sent] == ["read", "quick_reply"]


def test_offline_press_is_queued(setup):
    client, controller, sender, _ = setup
    sender.connected = False
    _unread(controller, 1)

    assert client.post("/quick-reply", json={"reply": "love"}).json() == {"result": "queued"}
    assert client.get("/status").json()["connected"] is False
    assert sender.sent == [("quick_reply", {"reply": "love"}, True)]


def test_cors_allows_kiosk_origin_only(setup):
    client, *_ = setup

    allowed = client.get("/status", headers={"Origin": ORIGIN})
    other = client.get("/status", headers={"Origin": "https://evil.example"})

    assert allowed.headers["access-control-allow-origin"] == ORIGIN
    assert "access-control-allow-origin" not in other.headers


async def test_printed_letter_becomes_unread():
    sender = FakeSender()
    controller = MailboxController(FakePrinter())
    controller.attach_sender(sender)
    await controller._enqueue_letter(
        {"id": 3, "type": "quick", "sender_name": "할머니 우체통", "content": "사랑해", "created_at": "2026-11-24T08:00:00Z"}
    )
    data = await controller._queue.get()

    await controller._print_with_retry(data)

    assert [letter["content"] for letter in controller.unread_letters] == ["사랑해"]


def test_status_remembers_last_quick_reply(setup):
    client, controller, *_ = setup
    assert client.get("/status").json()["last_quick_reply"] is None
    _unread(controller, 1)

    client.post("/quick-reply", json={"reply": "miss"})

    last = client.get("/status").json()["last_quick_reply"]
    assert last["reply"] == "miss"
    assert last["pressed_at"].endswith("Z")


def _letter_data(letter_id):
    return {"id": letter_id, "type": "text", "sender_name": "도윤", "content": "안녕", "created_at": "2026-11-24T08:00:00Z"}


async def test_failed_letter_waits_until_paper_retry():
    printer = FakePrinter([PrintResult.failure("paper_out")] * 3)
    controller = MailboxController(printer, retry_delay=0)
    controller.attach_sender(FakeSender())
    await controller._enqueue_letter(_letter_data(8))
    await controller._print_with_retry(await controller._queue.get())
    controller._waiting_ids.discard(8)

    assert controller.print_failed is True
    assert controller.waiting_letter_count == 1
    # 인쇄를 못 해도 편지는 받았다. 화면은 "종이가 다 떨어졌어요"를 먼저 보여준다
    assert [letter["id"] for letter in controller.unread_letters] == [8]

    assert await controller.retry_failed_letters() == 1
    assert controller.print_failed is False
    await controller._print_with_retry(await controller._queue.get())

    assert controller.print_failed is False
    assert [letter["id"] for letter in controller.unread_letters] == [8]


def test_printer_retry_endpoint(setup):
    client, *_ = setup
    assert client.post("/printer/retry").json() == {"retried": 0}
    body = client.get("/status").json()
    assert body["print_failed"] is False
    assert body["waiting_letter_count"] == 0


def test_reply_without_letter_is_not_sent(setup):
    client, controller, sender, clock = setup

    assert client.post("/quick-reply", json={"reply": "thanks"}).json() == {"result": "no_letter"}
    assert sender.sent == []
    assert client.get("/status").json()["last_quick_reply"] is None

    # 편지가 오면 바로(쿨다운 없이) 보낼 수 있고, 답장한 뒤에는 다시 no_letter
    _unread(controller, 1)
    assert client.post("/quick-reply", json={"reply": "thanks"}).json() == {"result": "sent"}
    clock.now += 3.1
    assert client.post("/quick-reply", json={"reply": "love"}).json() == {"result": "no_letter"}
    assert [data for _, data, _ in sender.sent] == [{"reply": "thanks"}]


def test_reply_after_reading_is_still_sent(setup):
    # 종이를 꺼내 읽은 뒤에도 답장 안 한 편지라 답장은 간다
    client, controller, sender, clock = setup
    _unread(controller, 1)
    client.post("/read")
    clock.now += 0.5

    assert client.post("/quick-reply", json={"reply": "miss"}).json() == {"result": "sent"}


def test_device_info_restores_unread_after_restart(setup):
    client, controller, sender, _ = setup
    import asyncio

    asyncio.run(controller.handle_server_event(
        "device_info", {"name": "x", "residents": [], "unread_letters": [_letter_data(7)]}
    ))

    assert [letter["id"] for letter in client.get("/status").json()["unread_letters"]] == [7]
    assert client.post("/quick-reply", json={"reply": "thanks"}).json() == {"result": "sent"}
