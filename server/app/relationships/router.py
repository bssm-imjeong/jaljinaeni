from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_device_member
from app.core.database import get_db
from app.relationships import service
from app.relationships.schemas import RelationshipCreate, RelationshipListResponse, RelationshipResponse
from app.users.model import User

router = APIRouter(prefix="/api", tags=["relationships"])

DUPLICATE_TITLE_DETAIL = "이미 같은 호칭으로 부르는 사람이 있어요."
NOT_FOUND_DETAIL = "관계를 찾을 수 없어요."


@router.get(
    "/devices/{device_id}/relationships",
    response_model=RelationshipListResponse,
    summary="내 관계 목록",
    responses={401: {"description": "로그인 안 함"}, 403: {"description": "등록하지 않은 우체통"}, 404: {"description": "우체통이 없음"}},
)
def list_relationships(
    device_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RelationshipListResponse:
    """내 우체통(device_id)에서 편지를 주고받는 상대들. 내가 만든 관계만 보인다."""
    require_device_member(db, device_id, user)
    relationships = service.list_relationships(db, user, device_id)
    return RelationshipListResponse(relationships=[RelationshipResponse.model_validate(r) for r in relationships])


@router.post(
    "/devices/{device_id}/relationships",
    response_model=RelationshipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="관계 만들기",
    responses={
        401: {"description": "로그인 안 함"},
        403: {"description": "등록하지 않은 우체통"},
        404: {"description": "우체통이 없음"},
        409: {"description": "같은 호칭이 이미 있음"},
    },
)
def create_relationship(
    device_id: str,
    request: RelationshipCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RelationshipResponse:
    """상대를 부르는 호칭과 상대가 나를 부르는 호칭을 정한다."""
    require_device_member(db, device_id, user)
    try:
        relationship = service.create_relationship(db, user, device_id, request)
    except service.DuplicateTitleError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=DUPLICATE_TITLE_DETAIL)
    return RelationshipResponse.model_validate(relationship)


@router.put(
    "/relationships/{relationship_id}",
    response_model=RelationshipResponse,
    summary="관계 호칭 고치기",
    responses={401: {"description": "로그인 안 함"}, 404: {"description": "내 관계가 아님"}, 409: {"description": "같은 호칭이 이미 있음"}},
)
def update_relationship(
    relationship_id: int,
    request: RelationshipCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RelationshipResponse:
    relationship = _get_my_relationship_or_404(db, user, relationship_id)
    try:
        relationship = service.update_relationship(db, relationship, request)
    except service.DuplicateTitleError:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=DUPLICATE_TITLE_DETAIL)
    return RelationshipResponse.model_validate(relationship)


@router.delete(
    "/relationships/{relationship_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="관계 지우기",
    responses={401: {"description": "로그인 안 함"}, 404: {"description": "내 관계가 아님"}},
)
def delete_relationship(
    relationship_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    relationship = _get_my_relationship_or_404(db, user, relationship_id)
    service.delete_relationship(db, relationship)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _get_my_relationship_or_404(db: Session, user: User, relationship_id: int):
    try:
        return service.get_my_relationship(db, user, relationship_id)
    except service.RelationshipNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_DETAIL)
