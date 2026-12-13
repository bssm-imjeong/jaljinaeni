# 적용 가이드 — PR을 main에 넣고 실제 서버·우체통에 반영하기

PR을 머지한 뒤 실제로 쓰는 서버(`jal.imjemin.co.kr`)와 우체통(라즈베리파이)에 반영하는 순서다.
처음 서버를 세우는 방법은 `README.md` "서버 배포", 우체통 설치는 `docs/DEVICE.md`를 본다.

## 1. 지금 상태 (2026-12-07)

| PR | 내용 | main에 있나 |
|---|---|---|
| #43 | 편지를 상대 우체통으로, 상대 탭·내 우체통 탭 | 있음 |
| #44 | 닉네임, 관계(호칭) | **없음**. base가 `feat/letter-to-pair`인 채로 머지됨 (아래 2장) |
| #46 | #44와 같은 커밋을 main으로 다시 올림 | 머지하면 들어감 |
| #45 | 답장 버튼 뒤 "누가 보내세요?" | 머지하면 들어감 |

#46과 #45는 서로 충돌하지 않는다. 머지 순서는 #46 → #45를 권한다 (마이그레이션이 있는 쪽 먼저).

## 2. #44가 main에 안 들어간 이유와 막는 법

#44는 #43 위에 쌓은 PR이라 base를 `feat/letter-to-pair`로 올렸다.
#43이 main에 먼저 머지된 뒤에도 #44의 base가 그대로여서, #44를 머지하면 main이 아니라 `feat/letter-to-pair`로 들어갔다.

앞으로는 이렇게 한다.

- 머지 버튼을 누르기 전에 PR 위쪽의 **base가 `main`인지** 본다. (`bssm-imjeong wants to merge ... into main`)
- 쌓은 PR은 아래 PR이 머지되면 PR 화면의 base 옆 **Edit** 을 눌러 `main`으로 바꾼 뒤 머지한다.
- 아래 PR을 머지할 때 **Delete branch** 를 누르면 GitHub이 위 PR의 base를 main으로 자동으로 바꿔 준다.
- 머지한 뒤 main에 들어갔는지 확인한다.

  ```bash
  git fetch origin
  git log --oneline origin/main -5
  ```

## 3. 머지한 뒤 내 컴퓨터

```bash
git checkout main
git pull origin main
```

## 4. 서버 반영 (웹 + API)

웹(nginx)과 API는 루트 `compose.yaml` 하나로 같이 뜬다. 서버 컴퓨터에서 한다.

### 4-1. DB 백업 (마이그레이션이 있는 PR일 때 꼭)

#46에는 마이그레이션 `0003_nickname_relationships`가 있다.

- `users.nickname` 칸 추가
- `letters.recipient_title`, `letters.sender_title` 칸 추가
- `relationships` 테이블 추가

```bash
pg_dump -h DB주소 -U jaljinaeni -d jaljinaeni -F c -f backup-$(date +%Y%m%d-%H%M).dump
```

`DB주소`, 사용자, DB 이름은 `server/.env`의 `DATABASE_URL`과 같게 쓴다.

### 4-2. 받고 다시 띄우기

```bash
cd ~/jaljinaeni
bash scripts/deploy.sh server
```

고친 파일이 있으면 멈추고 무엇인지 보여 준다. 없으면 `git pull --ff-only origin main` → `docker compose --profile tunnel up -d --build` → `docker compose ps`와 `alembic current`까지 한다. 터널을 안 쓰면 `bash scripts/deploy.sh server --no-tunnel`.

터널을 안 쓰면 `--profile tunnel`을 뺀다.
API 컨테이너는 켜질 때 `alembic upgrade head`를 먼저 돌리므로 마이그레이션은 따로 안 해도 된다.

### 4-3. 확인

```bash
docker compose ps
docker compose exec api alembic current
curl localhost/health
```

- `alembic current`에 `0003_nickname_relationships (head)`가 나와야 한다.
- 파이 배포에서 `WEB_PORT=127.0.0.1:18080`이면 `curl localhost:18080/health`로 본다.
- `api`가 `Restarting`이면 `docker compose logs api`를 본다. 마이그레이션이 실패했으면 백업으로 되돌린다.

  ```bash
  pg_restore -h DB주소 -U jaljinaeni -d jaljinaeni --clean backup-....dump
  ```

## 5. 우체통 반영 (라즈베리파이 두 대 모두)

우체통 프로그램(에이전트)은 서버와 따로 돈다. **우체통마다** 한다.

```bash
cd ~/jaljinaeni
bash scripts/deploy.sh mailbox
```

고친 파일이 있으면 멈춘다 (예: `device/scripts/setup_printer.sh`를 파이에서 고쳐 뒀을 때. 필요 없으면 `git checkout -- 그파일`). 없으면 pull → `device/requirements.txt`가 바뀌었으면 `pip install` → `sudo systemctl restart jaljinaeni` → 상태와 최근 로그 20줄을 보여 준다. 로그를 계속 보려면 `journalctl -u jaljinaeni -f`.

- #46, #45는 새 파이썬 패키지가 없어서 `pip install`은 안 해도 된다.
- 로그에 `device_info: 2 residents`가 보이면 서버에서 어르신 목록을 받은 것이다 (#45).
- 우체통 화면(키오스크)은 서버의 웹을 띄우는 것이라 서버만 반영하면 된다. 화면이 옛날 그대로면 다시 띄운다.

  ```bash
  sudo systemctl restart getty@tty1
  ```

서버, 웹, 우체통 중 하나라도 옛 버전이면 "누가 보내세요?" 없이 바로 답장이 간다. 고장은 아니다.

## 6. 잘 됐는지 확인

### 닉네임, 호칭 (#46)

1. 웹에 로그인하면 `/nickname` 닉네임 정하기 화면이 나온다 (닉네임이 없는 계정만).
2. 내 우체통 → **편지 주고받는 사람** → 추가: 내가 부르는 호칭 "할아버지", 나를 부르는 호칭 "손자".
3. 편지 쓰기에서 받는 사람 "할아버지"를 고르고 보낸다.
4. 상대 우체통 인쇄물 맨 위가 "할아버지께", 끝이 "손자 도윤 드림"인지 본다.
5. 편지함에 "손자 도윤 → 할아버지께"로 보인다.

### 누가 보내세요? (#45)

어르신이 2명 이상인 우체통에서 한다 (seed 기준 `mailbox-a`: 할머니, 할아버지).

1. 편지가 온 상태에서 답장 버튼(아케이드나 화면)을 누른다.
2. 화면에 "누가 보내세요?"와 이름 버튼, "다 같이"가 뜬다.
3. "할아버지"를 누르면 "할아버지가 도윤이에게 답장을 보냈어요"가 나온다.
4. 상대 우체통 인쇄물의 보낸 사람이 "할아버지"인지 본다.
5. 다시 눌러 아무것도 안 고르면 10초 뒤 우체통 이름으로 간다.

## 7. 잘 안 될 때

| 증상 | 볼 것 |
|---|---|
| 닉네임 화면이 안 나온다 | main에 #46이 들어갔는지 (`git log origin/main`), 서버를 `--build`로 다시 띄웠는지, 브라우저 새로고침 |
| 편지 쓰기에서 받는 사람이 없다 | 내 우체통 → 편지 주고받는 사람에서 먼저 추가해야 한다 |
| "상대 우체통이 연결되지 않았어요" | 두 우체통이 짝(`pair_id`)으로 묶였는지. 지금은 seed나 DB로만 묶는다 |
| 인쇄물에 호칭이 안 나온다 | 받는 우체통의 에이전트를 `git pull` 하고 재시작했는지 |
| "누가 보내세요?"가 안 뜬다 | 그 우체통 어르신이 2명 이상인지, 에이전트 로그에 `device_info`가 찍혔는지 |
| `api`가 계속 재시작한다 | `docker compose logs api`. `DATABASE_URL` 접속 실패나 마이그레이션 오류가 대부분이다 |
