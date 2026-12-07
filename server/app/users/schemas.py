from pydantic import BaseModel, ConfigDict, Field

NICKNAME_MAX_LENGTH = 20


class NicknameUpdate(BaseModel):
    """PATCH /api/users/me: 내 닉네임 정하기"""

    model_config = ConfigDict(str_strip_whitespace=True)

    nickname: str = Field(min_length=1, max_length=NICKNAME_MAX_LENGTH, examples=["도윤"])
