""".env 를 읽어 에이전트 설정을 만든다 (docs/DEVICE.md 9장)."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, replace
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

DEVICE_DIR = Path(__file__).resolve().parent.parent
# 관리자 페이지에서 바꾼 프린터 설정 (agent/printer_setup.py). 있으면 .env보다 우선
PRINTER_SETTINGS_PATH = DEVICE_DIR / "data" / "printer.json"
# 관리자 페이지에서 바꾼 인쇄 크기 (receipt / a4). 있으면 .env PRINT_LAYOUT보다 우선
PRINT_LAYOUT_PATH = DEVICE_DIR / "data" / "print_layout.json"


def _bool_env(name: str, default: bool = False) -> bool:
    return os.getenv(name, "1" if default else "0").strip().lower() in {"1", "true", "yes", "on"}


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if not value:
        return default
    # PRINTER_VID=0x0416 처럼 16진수로 적어도 된다.
    return int(value, 0)


def _list_env(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    value = os.getenv(name)
    if not value:
        return default
    return tuple(item.strip().rstrip("/") for item in value.split(",") if item.strip())


PRINTER_MODES = ("file", "escpos", "cups")


def _printer_mode() -> str:
    mode = os.getenv("PRINTER_MODE", "").strip().lower() or "file"
    if mode not in PRINTER_MODES:
        raise RuntimeError(f"PRINTER_MODE must be one of {PRINTER_MODES}, got {mode!r}")
    return mode


# 키오스크 화면(웹)이 열리는 주소. 이 주소에서 온 요청만 로컬 API를 부를 수 있다.
DEFAULT_LOCAL_API_ALLOWED_ORIGINS = (
    "https://jal.imjemin.co.kr",
    "http://localhost:18080",
    "http://localhost:5173",
)


@dataclass(frozen=True)
class Config:
    device_id: str
    server_ws_url: str
    mock_hardware: bool
    heartbeat_interval: float
    reconnect_max_delay: float
    offline_buffer_size: int
    printer_vendor_id: int
    printer_product_id: int
    printer_device_file: str | None
    # file(기본, PNG 저장) / escpos(감열 프린터) / cups(실습실 A4 프린터)
    printer_mode: str
    printer_cups_name: str | None
    # cups 프린터를 공유하는 컴퓨터(맥) 주소. 있으면 인쇄 전에 631 포트로 켜져 있는지 확인
    printer_cups_host: str | None
    # lp -o 옵션 (쉼표 구분). 비우면 media=A4,fit-to-page
    printer_cups_options: str | None
    local_api_host: str
    local_api_port: int
    local_api_allowed_origins: tuple[str, ...]
    # 가족 연결 QR에 넣는 주소 (https://.../join/{등록 코드}). 없으면 QR을 보여주지 않는다
    join_url: str | None
    # 깃발 서보 각도 (docs/DEVICE.md 5장). 조립한 뒤 맞춘다
    flag_up_angle: int
    flag_down_angle: int
    # 적외선 센서 DO가 종이를 보면 LOW가 되는지 (HW-511은 LOW)
    paper_sensor_active_low: bool
    # 맥의 CUPS 큐 이름. 관리자 페이지에서 정했을 때만 안다 (printer.json)
    printer_cups_queue: str | None = None
    # 장치 토큰 (docs/SPEC.md F8). 서버 접속 때 Authorization: Bearer 로 보낸다. 비우면 보내지 않는다
    device_token: str | None = None
    # 인쇄 크기: receipt(58mm 감열지 모양, 기본) / a4(A4 한 장 꽉 차게)
    print_layout: str = "receipt"
    # 용지: a4(A4 낱장, 기본) / roll(A4 폭 롤지, 내용 길이만큼만) / narrow57, narrow37(좁은 감열 롤)
    print_paper: str = "a4"

    @property
    def device_ws_url(self) -> str:
        return f"{self.server_ws_url.rstrip('/')}/{self.device_id}"


def load_config() -> Config:
    config = _load_env_config()
    return _apply_saved_print_layout(_apply_saved_printer_settings(config))


def _apply_saved_print_layout(config: Config, path: Path = PRINT_LAYOUT_PATH) -> Config:
    """관리자 페이지에서 바꾼 인쇄 크기(print_layout.json)가 있으면 .env의 PRINT_LAYOUT보다 우선한다."""
    from agent.printer_setup import load_print_layout, load_print_paper

    saved_layout = load_print_layout(path)
    saved_paper = load_print_paper(path)
    if saved_layout is not None:
        logger.info("using saved print layout from %s (%s)", path, saved_layout)
        config = replace(config, print_layout=saved_layout)
    if saved_paper is not None:
        logger.info("using saved paper from %s (%s)", path, saved_paper)
        config = replace(config, print_paper=saved_paper)
    return config


def _apply_saved_printer_settings(config: Config, path: Path = PRINTER_SETTINGS_PATH) -> Config:
    """관리자 페이지에서 바꾼 프린터 설정(printer.json)이 있으면 .env의 PRINTER_MODE·NAME·HOST보다 우선한다."""
    from agent.printer_setup import load_printer_settings  # PIL을 쓰는 모듈이라 필요할 때만 읽는다

    saved = load_printer_settings(path)
    if saved is None:
        return config
    logger.info("using saved printer settings from %s (mode=%s, host=%s)", path, saved["mode"], saved.get("host"))
    if saved["mode"] == "file":
        return replace(config, printer_mode="file", printer_cups_host=None, printer_cups_queue=None)
    return replace(
        config,
        printer_mode="cups",
        printer_cups_name=saved.get("name") or "mac_a4",
        printer_cups_host=saved["host"],
        printer_cups_queue=saved["queue"],
    )


def _load_env_config() -> Config:
    load_dotenv(DEVICE_DIR / ".env")
    device_id = os.getenv("DEVICE_ID", "").strip()
    server_ws_url = os.getenv("SERVER_WS_URL", "").strip()
    if not device_id or not server_ws_url:
        raise RuntimeError("DEVICE_ID and SERVER_WS_URL must be set in device/.env")
    return Config(
        device_id=device_id,
        server_ws_url=server_ws_url,
        mock_hardware=_bool_env("MOCK_HARDWARE"),
        heartbeat_interval=_int_env("HEARTBEAT_INTERVAL", 30),
        reconnect_max_delay=_int_env("RECONNECT_MAX_DELAY", 30),
        offline_buffer_size=_int_env("OFFLINE_BUFFER_SIZE", 10),
        printer_vendor_id=_int_env("PRINTER_VID", 0),
        printer_product_id=_int_env("PRINTER_PID", 0),
        printer_device_file=os.getenv("PRINTER_DEVICE_FILE", "").strip() or None,
        printer_mode=_printer_mode(),
        printer_cups_name=os.getenv("PRINTER_CUPS_NAME", "").strip() or None,
        printer_cups_host=os.getenv("PRINTER_CUPS_HOST", "").strip() or None,
        printer_cups_options=os.getenv("PRINTER_CUPS_OPTIONS", "").strip() or None,
        local_api_host=os.getenv("LOCAL_API_HOST", "").strip() or "127.0.0.1",
        local_api_port=_int_env("LOCAL_API_PORT", 8765),
        local_api_allowed_origins=_list_env("LOCAL_API_ALLOWED_ORIGINS", DEFAULT_LOCAL_API_ALLOWED_ORIGINS),
        join_url=os.getenv("JOIN_URL", "").strip() or None,
        flag_up_angle=_int_env("FLAG_UP_ANGLE", 90),
        flag_down_angle=_int_env("FLAG_DOWN_ANGLE", 0),
        paper_sensor_active_low=_bool_env("PAPER_SENSOR_ACTIVE_LOW", default=True),
        device_token=_device_token(),
        print_layout=_print_layout(),
        print_paper=_print_paper(),
    )


def _print_paper() -> str:
    paper = os.getenv("PRINT_PAPER", "").strip().lower() or "a4"
    from agent.printer import PAPERS

    if paper not in PAPERS:
        raise RuntimeError(f"PRINT_PAPER must be one of {PAPERS}, got {paper!r}")
    return paper


def _print_layout() -> str:
    layout = os.getenv("PRINT_LAYOUT", "").strip().lower() or "receipt"
    if layout not in ("receipt", "a4"):
        raise RuntimeError(f"PRINT_LAYOUT must be receipt or a4, got {layout!r}")
    return layout


def _device_token() -> str | None:
    token = os.getenv("DEVICE_TOKEN", "").strip()
    if not token:
        # 서버가 토큰을 검사하면(DEVICE_TOKEN_HASHES) 접속이 거절된다.
        logger.warning("DEVICE_TOKEN is empty; connecting without device token")
        return None
    return token
