from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# 편지 내용 최대 글자 수 (노션 DB설계)
CONTENT_MAX_LENGTH = 200


class LetterCreate(BaseModel):
    """편지 보내기 요청 body (POST /api/devices/{device_id}/letters)"""

    # 앞뒤 공백을 지운 뒤에 길이를 검사한다. 공백만 있으면 빈 값으로 422가 난다.
    model_config = ConfigDict(str_strip_whitespace=True)

    # 보내는 사람 이름은 받지 않는다. 로그인한 구글 계정 이름을 쓴다 (docs/SPEC.md F1).
    content: str = Field(min_length=1, max_length=CONTENT_MAX_LENGTH, examples=["할머니 잘 지내세요? 주말에 갈게요."])
    # 받는 사람(내 관계). 주면 그 호칭이 편지에 찍힌다 ("할아버지께", "손자 도윤 드림").
    relationship_id: int | None = Field(default=None, ge=1)


class LetterSenderResponse(BaseModel):
    """편지를 보낸 가족 (웹에서 보낸 편지만)"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class LetterResponse(BaseModel):
    """편지 응답 (docs/API.md Letter 객체). SQLAlchemy Letter 객체를 그대로 넣으면 이 모양으로 바뀐다."""

    # from_attributes: letter.id 처럼 객체 속성에서 값을 읽어 온다.
    model_config = ConfigDict(from_attributes=True)

    id: int
    from_device: str | None
    to_device: str | None
    from_user: LetterSenderResponse | None
    type: Literal["text", "quick"]
    sender_name: str | None
    recipient_title: str | None
    sender_title: str | None
    content: str
    # Letter 모델의 status 프로퍼티 값. printed_at, read_at으로 계산한다.
    status: Literal["sent", "printed", "read"]
    created_at: datetime
    printed_at: datetime | None
    read_at: datetime | None


class LetterListItem(LetterResponse):
    """편지함의 편지 한 통. 내 우체통 기준으로 보낸 편지(sent, 내 우체통에서 나간 편지)인지
    받은 편지(received, 내 우체통으로 온 편지)인지 붙는다."""

    direction: Literal["sent", "received"]


class LetterListResponse(BaseModel):
    """편지함 조회 응답 (GET /api/devices/{device_id}/letters)"""

    letters: list[LetterListItem]
