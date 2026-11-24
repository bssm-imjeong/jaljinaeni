import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.admin import service
from app.admin.schemas import DeviceErrorListResponse, DeviceErrorResponse
from app.core.config import settings
from app.core.database import get_db

router = APIRouter(prefix="/api/admin", tags=["admin"])


def require_admin_token(x_admin_token: str | None = Header(default=None)) -> None:
    """관리자 API는 X-Admin-Token 헤더가 .env의 ADMIN_TOKEN과 같아야 쓸 수 있다."""
    if not settings.ADMIN_TOKEN:
        # 토큰을 정하지 않았으면 아무도 못 보게 막는다.
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="관리자 토큰이 설정되지 않았어요.")
    if x_admin_token is None or not secrets.compare_digest(x_admin_token, settings.ADMIN_TOKEN):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="관리자 토큰이 맞지 않아요.")


@router.get(
    "/device-errors",
    response_model=DeviceErrorListResponse,
    summary="우체통 오류 목록 (관리자)",
    dependencies=[Depends(require_admin_token)],
    responses={401: {"description": "토큰이 없거나 틀림"}, 503: {"description": "ADMIN_TOKEN 미설정"}},
)
def list_device_errors(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> DeviceErrorListResponse:
    """우체통이 3번 다시 해도 안 돼서 포기한 오류를 최신순으로 돌려준다."""
    errors = service.list_device_errors(db, limit)
    return DeviceErrorListResponse(errors=[DeviceErrorResponse.model_validate(error) for error in errors])
