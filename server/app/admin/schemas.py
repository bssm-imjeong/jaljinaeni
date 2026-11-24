from datetime import datetime

from pydantic import BaseModel, ConfigDict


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
