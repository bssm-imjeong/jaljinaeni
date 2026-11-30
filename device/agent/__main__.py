"""우체통 에이전트 시작점

    cd device && python -m agent
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import uvicorn

from agent.config import DEVICE_DIR, Config, load_config
from agent.controller import MailboxController
from agent.local_api import create_local_api
from agent.printer import EscposPrinter, MockPrinter, Printer
from agent.sound import SoundPlayer, run_sound_command
from agent.ws_client import ServerConnection

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("agent")


def create_printer(config: Config) -> Printer:
    if config.mock_hardware:
        return MockPrinter(DEVICE_DIR / "out")
    return EscposPrinter(config.printer_vendor_id, config.printer_product_id, config.printer_device_file)


async def main() -> None:
    config = load_config()
    logger.info("starting agent for %s (mock_hardware=%s)", config.device_id, config.mock_hardware)

    controller = MailboxController(create_printer(config))
    sound = SoundPlayer()
    background_tasks: set[asyncio.Task[None]] = set()

    async def on_server_event(event: str, data: dict[str, Any]) -> None:
        if event == "sound_command":
            # 유튜브 받기는 오래 걸려서 받는 루프를 막지 않게 따로 돌린다
            task = asyncio.create_task(run_sound_command(sound, data, connection.send))
            background_tasks.add(task)
            task.add_done_callback(background_tasks.discard)
            return
        await controller.handle_server_event(event, data)

    connection = ServerConnection(
        url=config.device_ws_url,
        on_event=on_server_event,
        printer_ok=controller.printer_ok,
        heartbeat_interval=config.heartbeat_interval,
        reconnect_max_delay=config.reconnect_max_delay,
        offline_buffer_size=config.offline_buffer_size,
    )
    controller.attach_sender(connection.send)

    local_api = create_local_api(
        controller,
        device_id=config.device_id,
        is_connected=connection.connected.is_set,
        allowed_origins=config.local_api_allowed_origins,
        sound=sound,
    )
    local_api_server = uvicorn.Server(
        uvicorn.Config(
            local_api,
            host=config.local_api_host,
            port=config.local_api_port,
            log_level="warning",
            access_log=False,
        )
    )
    logger.info("local api on http://%s:%d", config.local_api_host, config.local_api_port)

    await asyncio.gather(
        connection.run_forever(),
        controller.run_print_worker(),
        local_api_server.serve(),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("stopped")
