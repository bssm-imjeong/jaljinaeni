"""키오스크 화면이 부르는 로컬 API (docs/DEVICE.md 11장)

에이전트 안에서 같이 돈다. 서버 연결(ws_client)과 우체통 상태(controller)가 이 프로세스에 있기 때문이다.
127.0.0.1에서만 열어서 같은 와이파이의 다른 기기가 버튼을 누를 수 없게 한다.

- GET  /             살아 있는지 (kiosk.sh가 뜰 때까지 기다린다)
- GET  /status       연결 상태, 프린터 상태, 안 읽은 편지
- POST /quick-reply  {"reply": "thanks" | "love" | "miss"}
- POST /read         "다 읽었어요"
- POST /printer/retry "종이 넣었어요" / "다시 해 보기". 3번 실패해서 멈춘 편지를 다시 인쇄한다
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from agent.controller import MailboxController

PressResult = Literal["sent", "queued", "ignored"]


class QuickReplyRequest(BaseModel):
    reply: Literal["thanks", "love", "miss"]


class PressResponse(BaseModel):
    # sent: 서버로 보냄 / queued: 연결이 없어 모아 둠 / ignored: 3초 안에 또 눌러서 무시
    result: PressResult


class UnreadLetter(BaseModel):
    id: int
    type: str
    sender_name: str
    content: str
    created_at: str | None


class LastQuickReply(BaseModel):
    reply: Literal["thanks", "love", "miss"]
    pressed_at: str


class StatusResponse(BaseModel):
    device_id: str
    connected: bool
    printer_ok: bool
    # 마지막 인쇄가 실패했다 (종이 없음 등). 화면에 "종이가 다 떨어졌어요"를 띄운다.
    print_failed: bool
    # 마지막 실패 이유: render_failed(편지를 이미지로 못 만듦) / paper_out / printer_offline / print_failed
    print_error_code: str | None
    # 3번 다 실패해서 멈춘 편지 수. 화면의 "다시 해 보기"를 눌러야 다시 인쇄한다
    gave_up_letter_count: int
    # 인쇄를 기다리는 편지 수
    waiting_letter_count: int
    unread_letters: list[UnreadLetter]
    last_quick_reply: LastQuickReply | None


class RetryResponse(BaseModel):
    retried: int


def create_local_api(
    controller: MailboxController,
    device_id: str,
    is_connected: Callable[[], bool],
    allowed_origins: tuple[str, ...],
) -> FastAPI:
    app = FastAPI(title="잘지내니 우체통 로컬 API", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(allowed_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.get("/")
    def health() -> dict[str, object]:
        return {"ok": True, "device_id": device_id}

    @app.get("/status", response_model=StatusResponse)
    def status() -> StatusResponse:
        return StatusResponse(
            device_id=device_id,
            connected=is_connected(),
            printer_ok=controller.printer_ok(),
            print_failed=controller.print_failed,
            print_error_code=controller.print_error_code,
            gave_up_letter_count=controller.gave_up_letter_count,
            waiting_letter_count=controller.waiting_letter_count,
            unread_letters=[UnreadLetter(**letter) for letter in controller.unread_letters],
            last_quick_reply=controller.last_quick_reply,
        )

    @app.post("/quick-reply", response_model=PressResponse)
    async def quick_reply(request: QuickReplyRequest) -> PressResponse:
        return PressResponse(result=await controller.press_quick_reply(request.reply))

    @app.post("/read", response_model=PressResponse)
    async def read() -> PressResponse:
        return PressResponse(result=await controller.press_read())

    @app.post("/printer/retry", response_model=RetryResponse)
    async def retry_printer() -> RetryResponse:
        return RetryResponse(retried=await controller.retry_failed_letters())

    return app
