"""우체통 에이전트 시작점

    cd device && python -m agent
"""

from __future__ import annotations

import asyncio
import logging

from agent.config import DEVICE_DIR, Config, load_config
from agent.controller import MailboxController
from agent.printer import EscposPrinter, MockPrinter, Printer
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
    connection = ServerConnection(
        url=config.device_ws_url,
        on_event=controller.handle_server_event,
        printer_ok=controller.printer_ok,
        heartbeat_interval=config.heartbeat_interval,
        reconnect_max_delay=config.reconnect_max_delay,
        offline_buffer_size=config.offline_buffer_size,
    )
    controller.attach_sender(connection.send)

    await asyncio.gather(connection.run_forever(), controller.run_print_worker())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("stopped")
