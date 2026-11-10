
#!/bin/bash

set -e

echo "======================================"
echo "   잘지내니 Backend 환경 설정"
echo "======================================"

# 프로젝트 디렉터리
ROOT_DIR="$(pwd)"
SERVER_DIR="$ROOT_DIR/server"

if [ -d "$SERVER_DIR" ]; then
    echo "[INFO] server 디렉터리가 이미 존재합니다."
else
    mkdir -p "$SERVER_DIR"
fi

cd "$SERVER_DIR"

# 1. 디렉터리 생성
echo "[1/8] 디렉터리 생성"

mkdir -p app/api
mkdir -p app/core
mkdir -p app/models
mkdir -p app/schemas
mkdir -p app/services
mkdir -p tests

# 파일 생성 함수
create_file() {
    local file="$1"

    if [ -f "$file" ]; then
        echo "  [SKIP] $file (이미 존재)"
    else
        mkdir -p "$(dirname "$file")"
        cat > "$file"
        echo "  [CREATE] $file"
    fi
}

# 2. requirements.txt
echo "[2/8] Python 패키지 설정"

create_file requirements.txt <<'EOF'
# Web Framework
fastapi==0.121.3
uvicorn[standard]==0.38.0

# Database
sqlalchemy==2.0.44
psycopg[binary]==3.2.12
alembic==1.17.1

# Validation & Configuration
pydantic==2.12.4
pydantic-settings==2.11.0
python-dotenv==1.2.1

# File Upload
python-multipart==0.0.20
EOF

# 3. Dockerfile
echo "[3/8] Docker 설정"

create_file Dockerfile <<'EOF'
FROM python:3.12.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY requirements.txt .

RUN pip install --no-cache-dir --upgrade pip==25.3 \
    && pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
EOF

# 4. Docker Compose
create_file compose.yaml <<'EOF'
services:
  api:
    container_name: jaljinaeni-api

    build:
      context: .
      dockerfile: Dockerfile

    restart: unless-stopped

    ports:
      - "8000:8000"

    env_file:
      - .env

    volumes:
      - ./app:/app/app

    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
EOF

# 5. 환경변수
echo "[4/8] 환경변수 설정"

create_file .env <<'EOF'
APP_NAME=잘지내니
APP_ENV=development
DEBUG=true

DATABASE_URL=postgresql+psycopg://DB_USER:DB_PASSWORD@DB_HOST:5432/DB_NAME

CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
EOF

create_file .env.example <<'EOF'
APP_NAME=잘지내니
APP_ENV=development
DEBUG=true

DATABASE_URL=postgresql+psycopg://DB_USER:DB_PASSWORD@DB_HOST:5432/DB_NAME

CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
EOF

# 6. Dockerignore
echo "[5/8] Docker 제외 파일 설정"

create_file .dockerignore <<'EOF'
__pycache__/
*.py[cod]
.env
.git/
.pytest_cache/
.coverage
tests/
EOF

# 7. Gitignore
echo "[6/8] Git 제외 파일 설정"

create_file .gitignore <<'EOF'
.env
__pycache__/
*.py[cod]
.pytest_cache/
.coverage
.venv/
venv/
EOF

# 8. FastAPI 코드
echo "[7/8] FastAPI 기본 코드 생성"

create_file app/__init__.py <<'EOF'
EOF

create_file app/core/__init__.py <<'EOF'
EOF

create_file app/core/config.py <<'EOF'
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    APP_NAME: str = "잘지내니"
    APP_ENV: str = "development"
    DEBUG: bool = True

    DATABASE_URL: str

    CORS_ORIGINS: str = "http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]


settings = Settings()
EOF

create_file app/core/database.py <<'EOF'
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings


engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    echo=settings.DEBUG,
    pool_size=5,
    max_overflow=10,
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
EOF

create_file app/main.py <<'EOF'
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings


app = FastAPI(
    title=settings.APP_NAME,
    description="잘지내니 - 가족 간 편지 전달 서비스 API",
    version="1.0.0",
    debug=settings.DEBUG,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
EOF

# 9. Docker Compose 설정 검증
echo "[8/8] 설정 검증"

if docker compose version >/dev/null 2>&1; then
    docker compose config --quiet
    echo "[SUCCESS] Docker Compose 설정 정상"
else
    echo "[WARNING] Docker Compose가 설치되어 있지 않습니다."
fi

echo ""
echo "======================================"
echo "   백엔드 환경 설정 완료!"
echo "======================================"
echo ""
echo "다음 작업:"
echo "1. server/.env 파일의 PostgreSQL 접속 정보 수정"
echo "2. Docker 실행"
echo ""
echo "실행 명령어:"
echo "cd server"
echo "docker compose up -d --build"
echo ""
echo "API 문서: http://localhost:8000/docs"
echo "======================================"
