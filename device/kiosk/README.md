# 우체통 키오스크 (7인치 1024×600)

라즈베리파이 4 (Ubuntu 24.04 Server)에서 부팅하면 tty1 자동 로그인 → `startx` → Chromium 키오스크(세로 600×1024)로
`{WEB_URL}/device/{DEVICE_ID}?local=http://localhost:8765` 를 띄운다.

## 설치 (파이마다 한 번)

`install.sh` 파일 하나만 있으면 된다.

```bash
# 내 컴퓨터에서 파이로 복사
scp device/kiosk/install.sh ubuntu@<파이IP>:~

# 파이에서 (sudo 없이)
bash install.sh mailbox-a http://<웹주소>
sudo reboot
```

- `/boot/firmware/cmdline.txt` 에 `video=HDMI-A-1:1024x600@60` 가 있어야 한다.
- `WEB_URL` 을 생략하면 `https://jal.imjemin.co.kr` (서버 파이에서 Cloudflare Tunnel로 연 주소). 우체통 파이는 서버와 다른 기기라 이 주소로 간다.
- 서버와 같은 파이에서 띄울 때만 `http://localhost:18080` (루트 `.env`의 `WEB_PORT`).
- 개발 서버(`npm run dev`)를 쓸 때만 `http://localhost:5173`.
- 설정값 예시는 `kiosk.env.example`. 설치 뒤에는 파이의 `~/kiosk/kiosk.env`만 고치면 된다.
- 화면은 기본 **세로(600×1024, `ROTATE=left`)**. 거꾸로 보이면 `ROTATE=right`, 가로는 `ROTATE=normal bash install.sh mailbox-a`. 나중에 바꾸려면 `~/kiosk/kiosk.env` 의 `ROTATE` 수정 후 `sudo systemctl restart getty@tty1`. 터치 좌표도 같이 돌아간다.

- 인쇄용 폰트(`device/assets/fonts/`)도 같이 받는다. 레포 안의 `install.sh`를 실행해야 받을 수 있고, 못 받으면 나눔고딕(`fonts-nanum`)으로 인쇄한다.

## 설치되는 것

| 위치 | 내용 |
|---|---|
| `~/kiosk/kiosk.env` | `DEVICE_ID`, `KIOSK_WEB_URL`, `LOCAL_API_URL`, `ROTATE` (나중에 여기만 고치면 됨) |
| `~/kiosk/kiosk.sh` | 화면 꺼짐 방지, 커서 숨김, Chromium `--kiosk` (죽으면 재시작) |
| `~/.xinitrc` | `kiosk.sh` 실행 |
| `~/.bash_profile` | tty1 에서만 `startx` |
| `/etc/systemd/system/getty@tty1.service.d/autologin.conf` | tty1 자동 로그인 |
| `/etc/X11/Xwrapper.config` | X 실행 권한 |

## 문제 해결

- 로그: `~/.kiosk.log`, `/var/log/Xorg.0.log`
- SSH 에서 화면 다시 띄우기: `sudo systemctl restart getty@tty1`
- 키오스크 끄기: `~/.bash_profile` 의 `# jaljinaeni kiosk` 블록 삭제
