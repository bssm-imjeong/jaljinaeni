from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DeviceErrorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: str
    letter_id: int | None
    code: str
    detail: str | None
    attempts: int | None
    created_at: datetime


class DeviceErrorListResponse(BaseModel):
    errors: list[DeviceErrorResponse]


class LetterStatsResponse(BaseModel):
    """편지를 쓴 계정 수(writers)와 그 계정들이 보낸 편지 수(letters)"""

    writers: int
    letters: int


class SoundCommandRequest(BaseModel):
    """스피커 소리 테스트 명령. youtube는 url, play는 name, volume은 volume이 필요하다."""

    action: Literal["youtube", "play", "stop", "volume", "status"]
    url: str | None = Field(default=None, max_length=500)
    name: str | None = Field(default=None, max_length=200)
    volume: int | None = Field(default=None, ge=0, le=100)


class SoundCommandResponse(BaseModel):
    sent: bool


# 맥 주소(IP 또는 .local 이름)와 CUPS 큐 이름. 우체통이 lpadmin 인자로 쓰므로 글자를 좁게 막는다.
PRINTER_HOST_PATTERN = r"^[A-Za-z0-9.-]{1,253}$"
PRINTER_QUEUE_PATTERN = r"^[A-Za-z0-9_.-]{1,127}$"


class PrinterCommandRequest(BaseModel):
    """프린터 설정 명령. cups면 맥 주소(host)와 맥의 큐 이름(queue)이 필요하다. file이면 둘 다 안 쓴다."""

    model_config = ConfigDict(str_strip_whitespace=True)

    mode: Literal["cups", "file"]
    host: str | None = Field(default=None, pattern=PRINTER_HOST_PATTERN, examples=["192.168.0.12"])
    queue: str | None = Field(default=None, pattern=PRINTER_QUEUE_PATTERN, examples=["YXQ_HM_24_28_2"])

    @model_validator(mode="after")
    def require_host_and_queue_for_cups(self) -> "PrinterCommandRequest":
        if self.mode == "cups" and (not self.host or not self.queue):
            raise ValueError("cups는 host와 queue가 필요해요")
        if self.mode == "file":
            self.host = None
            self.queue = None
        return self


class PrinterCommandResponse(BaseModel):
    sent: bool


class PrinterStatusResponse(BaseModel):
    connected: bool
    # 우체통이 마지막으로 보낸 printer_status (mode, host, queue, ok, reachable, error, updated_at). 아직 없으면 null
    status: dict[str, Any] | None


class SelfTestStartResponse(BaseModel):
    # 이번 테스트 번호. 상태의 test_id와 같으면 이번 테스트 결과다
    test_id: str


class SelfTestStatusResponse(BaseModel):
    connected: bool
    # 우체통이 마지막으로 보낸 self_test_status (test_id, running, steps). 아직 없으면 null
    status: dict[str, Any] | None


class SoundStatusResponse(BaseModel):
    connected: bool
    # 우체통이 마지막으로 보낸 상태 (files, playing, current, volume, error, busy). 아직 없으면 null
    status: dict[str, Any] | None


class AdminTokenChangeRequest(BaseModel):
    """새 관리자 토큰. 추측하기 어렵게 16자 이상, 앞뒤 공백 없이."""

    new_token: str = Field(min_length=16, max_length=200, pattern=r"^\S(.*\S)?$")


class PrintLayoutCommandRequest(BaseModel):
    """인쇄 크기. receipt는 58mm 감열지 모양(A4에서는 13cm 폭), a4는 A4 한 장을 꽉 채운다."""

    layout: Literal["receipt", "a4"]
    # 용지: a4(A4 낱장) / roll(A4 폭 롤지, 내용 길이만큼만) / narrow57, narrow37(좁은 감열 롤).
    # 없으면 우체통의 지금 용지 그대로
    paper: Literal["a4", "roll", "narrow57", "narrow37"] | None = None


class DemoMode(BaseModel):
    """시연 모드. 켜면 편지가 짝이 아니라 QR을 찍은 그 우체통에서 인쇄된다."""

    enabled: bool


class PrinterProblemResponse(BaseModel):
    device_id: str
    # 끊기기 시작한 시각
    since: datetime
    host: str | None
    error: str | None


class PrinterProblemListResponse(BaseModel):
    problems: list[PrinterProblemResponse]


class AdminMeResponse(BaseModel):
    """GET /api/admin/me: 어떻게 관리자로 들어왔는지"""

    via: Literal["google", "token"]
    # 구글 로그인일 때 그 이메일
    email: str | None = None
