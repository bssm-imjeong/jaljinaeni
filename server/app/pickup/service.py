"""공공장소 우체통의 받기 QR(1회용 코드) (docs/SPEC.md F11)

- 우체통 화면에서 [편지 받기]를 누르면(`pickup_start`) 코드를 만든다. 무작위 32바이트, PICKUP_CODE_SECONDS 뒤 만료.
- 코드는 서버 메모리에만 둔다. 서버가 하나라 충분하고, 재시작하면 모두 무효가 된다.
- 우체통마다 살아 있는 코드는 하나다. 새로 만들면 이전 코드는 무효다.
- GET(조회)은 코드를 쓰지 않는다. 인쇄를 확정할 때 `use_code`로 한 번만 쓴다.
"""

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.config import settings
from app.core.database import utc_now


@dataclass(frozen=True)
class PickupCode:
    code: str
    device_id: str
    expires_at: datetime


# 코드 → PickupCode, 우체통 → 지금 살아 있는 코드
_codes: dict[str, PickupCode] = {}
_device_codes: dict[str, str] = {}


def is_pickup_device(device_id: str) -> bool:
    return device_id in settings.pickup_device_ids


def create_code(device_id: str) -> PickupCode:
    """새 받기 코드를 만든다. 이 우체통의 이전 코드는 무효가 된다."""
    _forget_device_code(device_id)
    pickup_code = PickupCode(
        code=secrets.token_urlsafe(32),
        device_id=device_id,
        expires_at=utc_now() + timedelta(seconds=settings.PICKUP_CODE_SECONDS),
    )
    _codes[pickup_code.code] = pickup_code
    _device_codes[device_id] = pickup_code.code
    return pickup_code


def get_code(code: str) -> PickupCode | None:
    """살아 있는 코드면 돌려준다. 없거나 만료됐으면 None (만료된 코드는 지운다)."""
    pickup_code = _codes.get(code)
    if pickup_code is None:
        return None
    if utc_now() >= pickup_code.expires_at:
        _forget(pickup_code)
        return None
    return pickup_code


def use_code(code: str) -> PickupCode | None:
    """코드를 한 번 쓴다. 쓰고 나면 무효다. 없거나 만료됐으면 None."""
    pickup_code = get_code(code)
    if pickup_code is not None:
        _forget(pickup_code)
    return pickup_code


def pickup_url(pickup_code: PickupCode) -> str:
    return f"{settings.PUBLIC_WEB_URL.rstrip('/')}/pickup/{pickup_code.code}"


def clear() -> None:
    """모든 코드를 지운다 (테스트용)."""
    _codes.clear()
    _device_codes.clear()


def _forget(pickup_code: PickupCode) -> None:
    _codes.pop(pickup_code.code, None)
    if _device_codes.get(pickup_code.device_id) == pickup_code.code:
        del _device_codes[pickup_code.device_id]


def _forget_device_code(device_id: str) -> None:
    previous = _device_codes.pop(device_id, None)
    if previous is not None:
        _codes.pop(previous, None)
