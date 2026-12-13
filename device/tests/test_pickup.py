"""공공장소 우체통: 기다리는 편지 수, 받기 QR, 확인 뒤 인쇄 (docs/SPEC.md F11)"""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from agent.controller import MailboxController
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
        self.sent.append((event, data, buffer_if_offline))
        return self.connected


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def _iso(delta_seconds):
    return (datetime.now(timezone.utc) + timedelta(seconds=delta_seconds)).isoformat().replace("+00:00", "Z")


def _setup(connected=True):
    clock, sender = FakeClock(), FakeSender(connected)
    controller = MailboxController(FakePrinter(), clock=clock)
    controller.attach_sender(sender)
    app = create_local_api(controller, "mailbox-b", is_connected=lambda: sender.connected, allowed_origins=())
    return TestClient(app), controller, sender, clock


async def test_letters_waiting_shows_count_without_letter_content():
    client, controller, _, _ = _setup()

    await controller.handle_server_event("letters_waiting", {"count": 2})
    status = client.get("/status").json()

    assert status["pickup_waiting_count"] == 2
    assert status["unread_letters"] == []
    assert status["pickup_url"] is None


async def test_invalid_waiting_count_is_ignored():
    _, controller, _, _ = _setup()
    await controller.handle_server_event("letters_waiting", {"count": 3})

    await controller.handle_server_event("letters_waiting", {"count": "many"})
    await controller.handle_server_event("letters_waiting", {"count": -1})

    assert controller.pickup_waiting_count == 3


def test_pickup_button_sends_pickup_start():
    client, _, sender, _ = _setup()

    assert client.post("/pickup").json() == {"requested": True}
    assert sender.sent == [("pickup_start", {}, False)]


def test_pickup_button_offline_is_not_buffered():
    client, _, sender, _ = _setup(connected=False)

    assert client.post("/pickup").json() == {"requested": False}
    # 받기 QR은 바로 써야 하는 것이라 모아 두지 않는다
    assert sender.sent == [("pickup_start", {}, False)]


async def test_pickup_code_is_shown_until_it_expires():
    client, controller, _, _ = _setup()
    url = "https://jal.imjemin.co.kr/pickup/abc"

    await controller.handle_server_event("pickup_code", {"url": url, "expires_at": _iso(120)})
    assert controller.pickup_url == url
    assert client.get("/pickup-qr").headers["content-type"] == "image/png"

    await controller.handle_server_event("pickup_code", {"url": url, "expires_at": _iso(-1)})
    assert controller.pickup_url is None
    assert controller.pickup_expires_at is None
    assert client.get("/pickup-qr").status_code == 404


async def test_invalid_pickup_code_is_ignored():
    _, controller, _, _ = _setup()

    await controller.handle_server_event("pickup_code", {"url": "javascript:alert(1)", "expires_at": _iso(120)})
    await controller.handle_server_event("pickup_code", {"url": "https://x/pickup/a"})

    assert controller.pickup_url is None


async def test_pickup_ok_clears_qr_and_shows_user_for_a_while():
    _, controller, _, clock = _setup()
    await controller.handle_server_event("letters_waiting", {"count": 1})
    await controller.handle_server_event("pickup_code", {"url": "https://x/pickup/a", "expires_at": _iso(120)})

    await controller.handle_server_event("pickup_ok", {"user_name": "할머니"})

    assert controller.pickup_url is None
    assert controller.pickup_user_name == "할머니"
    clock.now += 31
    assert controller.pickup_user_name is None


async def test_zero_waiting_clears_qr():
    _, controller, _, _ = _setup()
    await controller.handle_server_event("pickup_code", {"url": "https://x/pickup/a", "expires_at": _iso(120)})

    await controller.handle_server_event("letters_waiting", {"count": 0})

    assert controller.pickup_url is None
