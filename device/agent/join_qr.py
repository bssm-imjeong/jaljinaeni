"""가족 연결 QR (docs/SPEC.md F0): 가족이 폰으로 찍으면 이 우체통에 등록된다."""

from __future__ import annotations

from io import BytesIO

import qrcode
from qrcode.constants import ERROR_CORRECT_M


def make_join_qr_png(join_url: str) -> bytes:
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M, box_size=10, border=4)
    qr.add_data(join_url)
    qr.make(fit=True)
    buffer = BytesIO()
    qr.make_image().save(buffer, format="PNG")
    return buffer.getvalue()
