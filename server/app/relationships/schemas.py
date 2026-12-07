from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

TITLE_MAX_LENGTH = 10


class RelationshipCreate(BaseModel):
    """관계 만들기, 고치기 요청 body"""

    model_config = ConfigDict(str_strip_whitespace=True)

    title_for_them: str = Field(min_length=1, max_length=TITLE_MAX_LENGTH, examples=["할아버지"])
    title_for_me: str = Field(min_length=1, max_length=TITLE_MAX_LENGTH, examples=["손자"])


class RelationshipResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: str
    title_for_them: str
    title_for_me: str
    created_at: datetime


class RelationshipListResponse(BaseModel):
    relationships: list[RelationshipResponse]
