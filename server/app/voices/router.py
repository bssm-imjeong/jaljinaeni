from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from app.voices import service

router = APIRouter(prefix="/api/voices", tags=["voices"])


@router.get(
    "/{token}",
    summary="보낸 사람 이름 안내음 받기 (우체통용)",
    response_class=FileResponse,
    responses={200: {"content": {"audio/wav": {}}}, 404: {"description": "링크가 틀렸거나 기간이 지났거나 파일이 없음"}},
)
def get_sender_voice(token: str) -> FileResponse:
    """new_letter의 sender_voice_url로 wav를 받는다. 로그인 대신 서명 링크로 확인한다."""
    user_id = service.read_voice_link(token)
    path = service.voice_path(user_id) if user_id is not None else None
    if path is None or not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="안내음을 찾을 수 없어요.")
    return FileResponse(path, media_type="audio/wav")
