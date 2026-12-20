"""키오스크 화면이 부르는 로컬 API (docs/DEVICE.md 11장)

에이전트 안에서 같이 돈다. 서버 연결(ws_client)과 우체통 상태(controller)가 이 프로세스에 있기 때문이다.
127.0.0.1에서만 열어서 같은 와이파이의 다른 기기가 버튼을 누를 수 없게 한다.

- GET  /             살아 있는지 (kiosk.sh가 뜰 때까지 기다린다)
- GET  /status       연결 상태, 프린터 상태, 안 읽은 편지
- POST /quick-reply  {"reply": "thanks" | "love" | "miss"}. 어르신이 여럿이면 result가 choosing이다.
  안 읽은 편지가 없으면 보내지 않고 result가 no_letter다
- POST /quick-reply/sender {"resident_id": 3 | null} "누가 보내세요?"에서 고른 어르신으로 답장을 보낸다.
  고르는 중인 답장이 없으면(10초가 지나 이미 보냄) 409, 이 우체통 어르신이 아니면 400
- POST /read         "다 읽었어요"
- POST /printer/retry "종이 넣었어요" / "다시 해 보기". 3번 실패해서 멈춘 편지를 다시 인쇄한다
- GET  /letters/{id}/image 인쇄한 편지 이미지(PNG). 화면에 "종이 편지"로 보여준다
- GET  /join-qr      가족 연결 QR 이미지(PNG). JOIN_URL이 비어 있으면 404
- POST /pickup       공공장소 우체통 [편지 받기]. 서버에 받기 QR을 달라고 한다 (docs/SPEC.md F11)
- GET  /pickup-qr    받기 QR 이미지(PNG). 없거나 만료됐으면 404
- POST /demo/letter  시연용: 서버 없이 이 우체통에 편지가 온 것처럼 만든다 {"sender_name", "content"}
- 스피커 테스트 (/device/:deviceId/sound-test 화면):
  GET /sound, POST /sound/upload?name=, /sound/youtube {url}, /sound/play?name=, /sound/stop, /sound/volume?v=
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Literal

import itertools

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from agent.controller import MailboxController, _utc_now_iso
from agent.join_qr import make_join_qr_png
from agent.sound import SoundPlayer

PressResult = Literal["sent", "queued", "ignored", "choosing", "no_letter"]


class QuickReplyRequest(BaseModel):
    reply: Literal["thanks", "love", "miss"]


class ReplySenderRequest(BaseModel):
    # null이면 "우리 집"(우체통 이름)으로 보낸다
    resident_id: int | None


class PressResponse(BaseModel):
    # sent: 서버로 보냄 / queued: 연결이 없어 모아 둠 / ignored: 3초 안에 또 눌러서 무시
    # choosing: 어르신이 여럿이라 화면에서 누가 보내는지 고르는 중
    result: PressResult


class UnreadLetter(BaseModel):
    id: int
    type: str
    sender_name: str
    content: str
    created_at: str | None


class DemoLetterRequest(BaseModel):
    sender_name: str = "BSSM2"
    content: str = "잘 지내니? 오늘 날씨가 추워졌어. 따뜻하게 입고 다녀!"


class LastQuickReply(BaseModel):
    reply: Literal["thanks", "love", "miss"]
    pressed_at: str


class Resident(BaseModel):
    id: int
    name: str


class PendingReply(BaseModel):
    reply: Literal["thanks", "love", "miss"]
    # 몇 초 뒤에 고르지 않은 채로 보내는지
    seconds_left: int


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
    # file(PNG 저장, 시연용) / escpos(감열 프린터) / cups(A4 프린터)
    printer_mode: str
    # 가족 연결 QR을 보여줄 수 있는지 (JOIN_URL이 있으면 true)
    join_qr: bool
    last_quick_reply: LastQuickReply | None
    # 이 우체통의 어르신 (서버 device_info). 서버에 아직 못 붙었으면 비어 있다
    residents: list[Resident]
    # "누가 보내세요?"를 고르는 중인 답장. 없으면 null
    pending_reply: PendingReply | None
    # 공공장소 우체통 (docs/SPEC.md F11). 서버에서 인쇄를 기다리는 편지 수. 인쇄 큐의 waiting_letter_count와 다르다
    pickup_waiting_count: int
    # 받기 QR 주소와 만료 시각. 없거나 만료됐으면 null. QR 이미지는 GET /pickup-qr
    pickup_url: str | None
    pickup_expires_at: str | None
    # 받기 QR로 확인된 사람 이름 (확인 뒤 30초). "○○님 편지를 인쇄해요"
    pickup_user_name: str | None


class PickupStartResponse(BaseModel):
    # 서버에 보냈으면 true. 연결이 없으면 false (화면에 "다시 눌러 주세요")
    requested: bool


class RetryResponse(BaseModel):
    retried: int


class YoutubeRequest(BaseModel):
    url: str


class SoundStatus(BaseModel):
    files: list[str]
    playing: bool
    current: str | None
    volume: int
    error: str


def create_local_api(
    controller: MailboxController,
    device_id: str,
    is_connected: Callable[[], bool],
    allowed_origins: tuple[str, ...],
    sound: SoundPlayer | None = None,
    printer_mode: str | Callable[[], str] = "file",
    join_url: str | None = None,
) -> FastAPI:
    # 시연 편지 id. 서버 편지 id와 겹치지 않게 큰 수에서 시작한다
    demo_ids = itertools.count(900_000_000)
    sound = sound or SoundPlayer()
    join_qr_png = make_join_qr_png(join_url) if join_url else None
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
        controller.note_screen_poll()
        return StatusResponse(
            device_id=device_id,
            connected=is_connected(),
            printer_ok=controller.printer_ok(),
            print_failed=controller.print_failed,
            print_error_code=controller.print_error_code,
            gave_up_letter_count=controller.gave_up_letter_count,
            waiting_letter_count=controller.waiting_letter_count,
            unread_letters=[UnreadLetter(**letter) for letter in controller.unread_letters],
            printer_mode=printer_mode() if callable(printer_mode) else printer_mode,
            join_qr=join_qr_png is not None,
            last_quick_reply=controller.last_quick_reply,
            residents=[Resident(**resident) for resident in controller.residents],
            pending_reply=controller.pending_reply,
            pickup_waiting_count=controller.pickup_waiting_count,
            pickup_url=controller.pickup_url,
            pickup_expires_at=controller.pickup_expires_at,
            pickup_user_name=controller.pickup_user_name,
        )

    @app.post("/pickup", response_model=PickupStartResponse)
    async def start_pickup() -> PickupStartResponse:
        return PickupStartResponse(requested=await controller.start_pickup())

    @app.get("/pickup-qr")
    def pickup_qr() -> Response:
        url = controller.pickup_url
        if url is None:
            raise HTTPException(status_code=404, detail="받기 QR이 없어요")
        # 1회용 코드라 저장하지 않는다
        return Response(content=make_join_qr_png(url), media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.post("/quick-reply", response_model=PressResponse)
    async def quick_reply(request: QuickReplyRequest) -> PressResponse:
        return PressResponse(result=await controller.press_quick_reply(request.reply))

    @app.post("/quick-reply/sender", response_model=PressResponse)
    async def quick_reply_sender(request: ReplySenderRequest) -> PressResponse:
        try:
            result = await controller.choose_reply_sender(request.resident_id)
        except LookupError as error:
            raise HTTPException(status_code=409, detail="이미 보냈어요") from error
        except ValueError as error:
            raise HTTPException(status_code=400, detail="이 우체통 어르신이 아니에요") from error
        return PressResponse(result=result)

    @app.post("/read", response_model=PressResponse)
    async def read() -> PressResponse:
        return PressResponse(result=await controller.press_read())

    @app.post("/printer/retry", response_model=RetryResponse)
    async def retry_printer() -> RetryResponse:
        return RetryResponse(retried=await controller.retry_failed_letters())

    @app.get("/letters/{letter_id}/image")
    def letter_image(letter_id: int) -> Response:
        png = controller.letter_image(letter_id)
        if png is None:
            raise HTTPException(status_code=404, detail="편지 이미지가 없어요")
        return Response(content=png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})

    @app.get("/join-qr")
    def join_qr() -> Response:
        if join_qr_png is None:
            raise HTTPException(status_code=404, detail="JOIN_URL이 설정되지 않았어요")
        # 등록 코드를 새로 발급하면 옛날 QR이 남지 않게 저장하지 않는다
        return Response(content=join_qr_png, media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.post("/demo/letter")
    async def demo_letter(request: DemoLetterRequest) -> dict[str, int]:
        letter_id = next(demo_ids)
        await controller.handle_server_event(
            "new_letter",
            {
                "id": letter_id,
                "type": "text",
                "sender_name": request.sender_name,
                "content": request.content[:200],
                "created_at": _utc_now_iso(),
                "demo": True,
            },
        )
        return {"id": letter_id}

    def sound_status() -> SoundStatus:
        current = sound.status()
        current.pop("busy", None)
        return SoundStatus(**current)

    @app.get("/sound", response_model=SoundStatus)
    def get_sound() -> SoundStatus:
        return sound_status()

    @app.post("/sound/upload", response_model=SoundStatus)
    async def upload_sound(name: str, request: Request) -> SoundStatus:
        try:
            sound.save(name, await request.body())
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return sound_status()

    @app.post("/sound/youtube", response_model=SoundStatus)
    async def youtube_sound(request: YoutubeRequest) -> SoundStatus:
        # 받는 동안 다른 요청(상태 확인 등)이 막히지 않게 스레드에서 돌린다
        try:
            name = await asyncio.to_thread(sound.download_youtube, request.url.strip())
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except (RuntimeError, OSError) as error:
            raise HTTPException(status_code=502, detail=str(error)) from error
        sound.play(name)
        return sound_status()

    @app.post("/sound/play", response_model=SoundStatus)
    def play_sound(name: str) -> SoundStatus:
        try:
            sound.play(name)
        except (ValueError, FileNotFoundError) as error:
            raise HTTPException(status_code=404, detail="파일이 없어요") from error
        return sound_status()

    @app.post("/sound/stop", response_model=SoundStatus)
    def stop_sound() -> SoundStatus:
        sound.stop()
        return sound_status()

    @app.post("/sound/volume", response_model=SoundStatus)
    def set_sound_volume(v: int) -> SoundStatus:
        sound.set_volume(v)
        return sound_status()

    return app
