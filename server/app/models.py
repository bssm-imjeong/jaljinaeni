"""create_all이 모든 테이블을 알 수 있게 모델을 한곳에서 import한다."""

from app.devices.model import Device
from app.letters.model import Letter

__all__ = ["Device", "Letter"]
