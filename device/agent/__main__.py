"""우체통 에이전트 시작점

    cd device && python -m agent
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import uvicorn

from agent.config import DEVICE_DIR, PRINT_LAYOUT_PATH, PRINTER_SETTINGS_PATH, Config, load_config
from agent.controller import MailboxController
from agent.local_api import create_local_api
from agent.hardware import SOUNDS_CACHE_DIR, MailboxHardware
from agent.sender_voice import SenderVoiceCache, http_base_from_ws
from agent.printer import CupsPrinter, EscposPrinter, FilePrinter, Printer, parse_cups_options
from agent.printer_setup import PrinterSetup
from agent.self_test import SelfTest
from agent.sound import SoundPlayer, run_sound_command
from agent.ws_client import ServerConnection

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("agent")


def create_printer(config: Config) -> Printer:
    """PRINTER_MODE: file(기본, PNG 저장) / escpos(감열 프린터) / cups(실습실 A4 프린터)"""
    if config.printer_mode == "escpos":
        return EscposPrinter(config.printer_vendor_id, config.printer_product_id, config.printer_device_file)
    if config.printer_mode == "cups":
        return CupsPrinter(
            config.printer_cups_name,
            keep_dir=DEVICE_DIR / "out",
            host=config.printer_cups_host,
            options=parse_cups_options(config.printer_cups_options),
            paper=config.print_paper,
        )
    return FilePrinter(DEVICE_DIR / "out")


async def main() -> None:
    config = load_config()
    logger.info(
        "starting agent for %s (printer=%s, mock_hardware=%s)",
        config.device_id, config.printer_mode, config.mock_hardware,
    )

    controller = MailboxController(create_printer(config), print_layout=config.print_layout)
    hardware = MailboxHardware(
        controller,
        use_gpio=not config.mock_hardware,
        flag_up_angle=config.flag_up_angle,
        flag_down_angle=config.flag_down_angle,
        paper_sensor_active_low=config.paper_sensor_active_low,
        voice_cache=SenderVoiceCache(SOUNDS_CACHE_DIR, http_base_from_ws(config.server_ws_url)),
    )
    hardware.attach()
    # 관리자 페이지(/admin/printer)에서 맥 주소를 바꾸면 프린터를 바꿔 끼운다
    printer_setup = PrinterSetup(
        replace_printer=controller.replace_printer,
        settings_path=PRINTER_SETTINGS_PATH,
        output_dir=DEVICE_DIR / "out",
        mode=config.printer_mode,
        host=config.printer_cups_host,
        queue=config.printer_cups_queue,
        cups_options=parse_cups_options(config.printer_cups_options),
        layout=config.print_layout,
        set_layout=controller.set_print_layout,
        layout_path=PRINT_LAYOUT_PATH,
        paper=config.print_paper,
    )
    sound = SoundPlayer()
    self_test = SelfTest(controller, hardware)
    background_tasks: set[asyncio.Task[None]] = set()

    async def on_server_event(event: str, data: dict[str, Any]) -> None:
        if event == "sound_command":
            # 유튜브 받기는 오래 걸려서 받는 루프를 막지 않게 따로 돌린다
            task = asyncio.create_task(run_sound_command(sound, data, connection.send))
            background_tasks.add(task)
            task.add_done_callback(background_tasks.discard)
            return
        if event == "printer_command":
            # lpadmin을 기다리는 동안 다른 이벤트를 막지 않게 따로 돌린다
            task = asyncio.create_task(printer_setup.handle_command(data, connection.send))
            background_tasks.add(task)
            task.add_done_callback(background_tasks.discard)
            return
        if event == "self_test_command":
            # 인쇄가 끝날 때까지 다른 이벤트를 막지 않게 따로 돌린다
            task = asyncio.create_task(self_test.run(data.get("test_id"), connection.send))
            background_tasks.add(task)
            task.add_done_callback(background_tasks.discard)
            return
        if event == "print_layout_command":
            await printer_setup.handle_layout_command(data, connection.send)
            return
        await controller.handle_server_event(event, data)

    connection = ServerConnection(
        url=config.device_ws_url,
        on_event=on_server_event,
        printer_ok=controller.printer_ok,
        heartbeat_interval=config.heartbeat_interval,
        reconnect_max_delay=config.reconnect_max_delay,
        offline_buffer_size=config.offline_buffer_size,
        on_connected=lambda: printer_setup.send_status(connection.send),
        device_token=config.device_token,
    )
    controller.attach_sender(connection.send)

    local_api = create_local_api(
        controller,
        device_id=config.device_id,
        is_connected=connection.connected.is_set,
        allowed_origins=config.local_api_allowed_origins,
        sound=sound,
        printer_mode=lambda: printer_setup.mode,
        join_url=config.join_url,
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
        controller.watch_printer(),
        printer_setup.watch_reachability(connection.send),
        local_api_server.serve(),
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("stopped")
