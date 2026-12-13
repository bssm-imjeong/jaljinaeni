"""PUT /api/print-host: 맥이 자기 주소를 알려 준다 (docs/API.md)."""

import hashlib
import hmac

from fastapi import APIRouter, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.admin.schemas import PRINTER_HOST_PATTERN, PRINTER_QUEUE_PATTERN
from app.core.config import settings
from app.print_host import service

router = APIRouter(prefix="/api/print-host", tags=["print-host"])


class PrintHostRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    host: str = Field(pattern=PRINTER_HOST_PATTERN, examples=["10.150.0.181"])
    queue: str = Field(pattern=PRINTER_QUEUE_PATTERN, examples=["YXQ_HM_24_28_2"])


class PrintHostResponse(BaseModel):
    # 이번에 printer_command를 보낸 우체통
    updated_devices: list[str]


def _token_ok(authorization: str | None) -> bool:
    expected = settings.PRINT_HOST_TOKEN_HASH.strip().lower()
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return False
    actual = hashlib.sha256(token.strip().encode()).hexdigest()
    return hmac.compare_digest(actual, expected)


@router.put(
    "",
    response_model=PrintHostResponse,
    summary="맥 공유 프린터 주소 알리기 (맥 스크립트)",
    responses={401: {"description": "토큰이 없거나 틀림"}, 503: {"description": "PRINT_HOST_TOKEN_HASH 미설정"}},
)
async def report_print_host(
    request: PrintHostRequest, authorization: str | None = Header(default=None)
) -> PrintHostResponse:
    if not settings.PRINT_HOST_TOKEN_HASH.strip():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="맥 주소 알리기가 꺼져 있어요.")
    if not _token_ok(authorization):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="토큰이 맞지 않아요.")
    service.report(request.host, request.queue)
    return PrintHostResponse(updated_devices=await service.sync_all())
