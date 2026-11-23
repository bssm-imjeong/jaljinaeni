import asyncio
import json
from itertools import islice

import pytest
from websockets.asyncio.server import serve

from agent.ws_client import ServerConnection, backoff_delays


class FakeServer:
    """메시지를 기록하고, 필요하면 우체통에게 이벤트를 보내는 테스트용 서버"""

    def __init__(self):
        self.received: list[dict] = []
        self.connections = []
        self.to_send: list[dict] = []
        self.got_message = asyncio.Event()

    async def handler(self, websocket):
        self.connections.append(websocket)
        for message in self.to_send:
            await websocket.send(json.dumps(message))
        async for raw in websocket:
            self.received.append(json.loads(raw))
            self.got_message.set()

    async def wait_for(self, predicate, timeout=3):
        async def _wait():
            while not predicate():
                self.got_message.clear()
                await self.got_message.wait()

        await asyncio.wait_for(_wait(), timeout)

    def events(self):
        return [message["event"] for message in self.received]


@pytest.fixture
async def fake_server():
    server = FakeServer()
    async with serve(server.handler, "127.0.0.1", 0) as ws_server:
        port = ws_server.sockets[0].getsockname()[1]
        server.url = f"ws://127.0.0.1:{port}/ws/device/mailbox-a"
        yield server


async def _noop(event, data):
    pass


def test_backoff_doubles_up_to_max():
    assert list(islice(backoff_delays(30), 7)) == [1, 2, 4, 8, 16, 30, 30]


async def test_sends_hello_first_then_heartbeats(fake_server):
    connection = ServerConnection(fake_server.url, _noop, printer_ok=lambda: False, heartbeat_interval=0.05)
    task = asyncio.create_task(connection.run_forever())
    try:
        await fake_server.wait_for(lambda: fake_server.events().count("heartbeat") >= 2)
    finally:
        task.cancel()
    assert fake_server.received[0] == {"event": "hello", "data": {"version": "0.1.0", "printer_ok": False}}
    assert set(fake_server.events()[1:]) == {"heartbeat"}


async def test_passes_server_events_to_handler(fake_server):
    fake_server.to_send = [
        {"event": "new_letter", "data": {"id": 1}},
        {"event": "new_letter", "data": {"id": 2}},
    ]
    seen = []
    done = asyncio.Event()

    async def on_event(event, data):
        seen.append((event, data["id"]))
        if len(seen) == 2:
            done.set()

    task = asyncio.create_task(ServerConnection(fake_server.url, on_event).run_forever())
    try:
        await asyncio.wait_for(done.wait(), 3)
    finally:
        task.cancel()
    assert seen == [("new_letter", 1), ("new_letter", 2)]


async def test_reconnects_and_says_hello_again_after_server_closes(fake_server):
    connection = ServerConnection(fake_server.url, _noop, reconnect_max_delay=0.05)
    task = asyncio.create_task(connection.run_forever())
    try:
        await fake_server.wait_for(lambda: fake_server.events().count("hello") == 1)
        await fake_server.connections[0].close()
        await fake_server.wait_for(lambda: fake_server.events().count("hello") == 2, timeout=5)
    finally:
        task.cancel()
    assert len(fake_server.connections) == 2


async def test_buffers_events_while_offline_and_flushes_after_hello(fake_server):
    connection = ServerConnection(fake_server.url, _noop, offline_buffer_size=2)
    assert await connection.send("quick_reply", {"reply": "thanks"}, buffer_if_offline=True) is False
    assert await connection.send("quick_reply", {"reply": "love"}, buffer_if_offline=True) is False
    assert await connection.send("quick_reply", {"reply": "miss"}, buffer_if_offline=True) is False
    assert await connection.send("read", {"source": "sensor"}) is False  # 버퍼에 안 넣는 이벤트

    task = asyncio.create_task(connection.run_forever())
    try:
        await fake_server.wait_for(lambda: len(fake_server.received) >= 3)
        assert await connection.send("printed", {"letter_id": 1}) is True
        await fake_server.wait_for(lambda: len(fake_server.received) >= 4)
    finally:
        task.cancel()
    # 가득 차면 오래된 것(thanks)부터 버린다.
    assert fake_server.received == [
        {"event": "hello", "data": {"version": "0.1.0", "printer_ok": True}},
        {"event": "quick_reply", "data": {"reply": "love"}},
        {"event": "quick_reply", "data": {"reply": "miss"}},
        {"event": "printed", "data": {"letter_id": 1}},
    ]


async def test_waits_max_delay_when_replaced_by_same_device_id(fake_server):
    connection = ServerConnection(fake_server.url, _noop, reconnect_max_delay=2)
    task = asyncio.create_task(connection.run_forever())
    try:
        await fake_server.wait_for(lambda: fake_server.events().count("hello") == 1)
        await fake_server.connections[0].close(code=4000)
        await asyncio.sleep(1.4)
        assert fake_server.events().count("hello") == 1  # 첫 대기 1초가 아니라 최대값(2초)을 기다린다
        await fake_server.wait_for(lambda: fake_server.events().count("hello") == 2, timeout=3)
    finally:
        task.cancel()
