import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.admin.router import router as admin_router
from app.alerts.scheduler import run_alert_scheduler
from app.auth.router import router as auth_router
from app.core.config import settings
from app.core.database import init_db
from app.devices.router import router as devices_router
from app.devices.websocket import router as device_websocket_router
from app.letters.router import router as letters_router
from app.pickup.router import router as pickup_router
from app.print_host.router import router as print_host_router
from app.relationships.router import router as relationships_router
from app.users.router import router as users_router
from app.voices.router import router as voices_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    alert_task = asyncio.create_task(run_alert_scheduler()) if settings.ALERT_CHECK_SECONDS > 0 else None
    yield
    if alert_task is not None:
        alert_task.cancel()


app = FastAPI(
    title=settings.APP_NAME,
    description="잘지내니 - 가족 간 편지 전달 서비스 API",
    version="1.0.0",
    debug=settings.DEBUG,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(device_websocket_router)
app.include_router(letters_router)
app.include_router(devices_router)
app.include_router(relationships_router)
app.include_router(users_router)
app.include_router(admin_router)
app.include_router(voices_router)
app.include_router(pickup_router)
app.include_router(print_host_router)


@app.get("/")
async def root():
    return {
        "message": "잘지내니 API 서버가 실행 중입니다.",
        "status": "success",
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": settings.APP_NAME,
    }
