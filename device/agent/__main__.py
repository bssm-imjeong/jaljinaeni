"""우체통 에이전트 시작점

    cd device && python -m agent
"""

from __future__ import annotations

import asyncio
import logging

from agent.config import load_config
from agent.controller import MailboxController
from agent.ws_client import ServerConnection

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("agent")


async def main() -> None:
    config = load_config()
    logger.info("starting agent for %s (mock_hardware=%s)", config.device_id, config.mock_hardware)

    controller = MailboxController()
    connection = ServerConnection(
        url=config.device_ws_url,
        on_event=controller.handle_server_event,
        heartbeat_interval=config.heartbeat_interval,
        reconnect_max_delay=config.reconnect_max_delay,
        offline_buffer_size=config.offline_buffer_size,
    )
    await connection.run_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("stopped")
