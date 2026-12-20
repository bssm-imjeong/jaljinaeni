# DEVICE — 라즈베리파이 에이전트

우체통 안의 파이에서 도는 파이썬 프로그램이다. 서버에 WebSocket으로 붙어서 편지를 받아 인쇄하고, 버튼과 센서 입력을 서버로 보낸다.

## 1. 환경

| 항목 | 내용 |
|---|---|
| 보드 | Raspberry Pi 4 |
| OS | Ubuntu |
| 파이썬 | 3.10 이상 |
| 프린터 | Bisofice 58mm 감열 프린터 (USB 연결) |
| 소리 | 3.5mm 단자 → Coms BT426 스피커, GPIO 부저 |

### 패키지

```bash
sudo apt install python3-venv python3-lgpio mpg123 libusb-1.0-0
pip install gpiozero lgpio websockets python-escpos pillow python-dotenv
```

Ubuntu에서는 RPi.GPIO가 잘 안 된다. gpiozero + lgpio 조합을 쓴다.

```bash
export GPIOZERO_PIN_FACTORY=lgpio
```

## 2. 핀 맵 (BCM 번호)

아직 배선 전이라 제안값이다. 배선하면서 바뀌면 이 표와 `hardware/wiring/`을 같이 고친다.
코드의 핀 번호는 `device/agent/hardware.py` 맨 위에 있다. 배선 확인은 `scripts/test_gpio.py`로 한다.

| 부품 | GPIO | 물리 핀 | 비고 |
|---|---|---|---|
| 서보 (깃발) 신호 | 18 | 12 | 전원은 5V(핀 2), GND 공통 |
| LED (알림등) | 23 | 16 | 220Ω 저항 직렬 |
| 부저 | 24 | 18 | 액티브 부저 |
| 버튼 "고마워" | 5 | 29 | 반대쪽은 GND, 내부 풀업 |
| 버튼 "사랑해" | 6 | 31 | 〃 |
| 버튼 "보고싶어" | 13 | 33 | 〃 |
| 적외선 센서 DO | 17 | 11 | VCC 3.3V(핀 1) |

적외선 센서는 3.3V로 쓴다. 5V로 쓰면 DO가 5V로 나와서 GPIO가 상할 수 있다.

## 3. 동작

### 상태

```
          new_letter 수신
 [대기] ───────────────────> [편지 있음]
   ^      깃발 올림, 인쇄 시작    │
   │      LED 켬 → 소리         │
   └────────────────────────────┘
      종이 꺼냄(센서) 또는 버튼
      깃발 내림, LED 끔, read 전송
```

- 대기: 깃발 내림, LED 꺼짐
- 편지 있음: 깃발 올림, LED 켜짐. 이 상태에서 편지가 더 오면 인쇄하고 소리를 다시 낸다.

### new_letter를 받았을 때

1. 화면에 편지를 바로 띄우고 큐에 넣는다. 인쇄는 한 번에 하나씩 한다. 인쇄와 동시에 깃발 올림, LED 켬, 부저, 음성 순서로 알린다.
2. `render.py`로 384px 폭 이미지를 만든다.
3. `printer.py`로 인쇄하고 여백을 더 낸다.
4. 성공하면 `printed`를 보내고 종이 센서를 보기 시작한다. 인쇄되는 동안 이미 읽거나 답장했으면 `printed`와 `read`만 보낸다.
5. 실패하면 `error`를 보내고 30초 뒤 다시 시도한다. 3번 실패하면 멈춘다.

### 버튼을 눌렀을 때

1. `quick_reply`를 보낸다 (`thanks` / `love` / `miss`).
2. 부저를 짧게 한 번 울려서 눌렸다는 걸 알려준다.
3. "편지 있음" 상태였으면 깃발을 내리고 LED를 끈다.
4. 3초 동안은 다시 눌러도 무시한다. 답장 버튼끼리, 읽음끼리 따로 센다. 종이를 꺼내(센서 읽음) 바로 답장을 눌러도 답장은 간다.
5. 답장할 편지(받은 뒤 아직 답장 안 한 편지)가 없으면 답장 버튼은 서버에 보내지 않는다. 부저·깃발·LED 없이 안내음 `no_letter`("아직 온 편지가 없어요")만 낸다 (SPEC F4).

서버가 `quick_reply`를 받으면 읽음 처리도 같이 하므로 `read`를 따로 보내지 않는다.

### 종이를 꺼냈을 때

센서는 슬롯 아래 앞벽 창에서 늘어진 종이를 본다.

1. 인쇄가 끝나고 2초 뒤부터 센서를 본다.
2. 종이가 보이다가 1초 넘게 안 보이면 꺼낸 것으로 본다.
3. `read`(`source: sensor`)를 보내고 깃발을 내리고 LED를 끈다.

인쇄 직후 15초 동안 종이가 아예 감지되지 않으면(말려서 센서를 벗어남) 그 편지는 센서 판단을 포기하고 버튼 읽음만 쓴다.
판단 로직은 `hardware.py`의 `PaperRemovalWatcher`이고, 센서는 0.1초마다 읽는다. 버튼으로 먼저 읽음이 가면 센서는 더 보지 않는다.
HW-511은 종이를 보면 DO가 LOW다. 거꾸로면 `.env`의 `PAPER_SENSOR_ACTIVE_LOW=0`.
센서 모듈의 가변저항으로 감도를 맞춘다. 종이가 있을 때 모듈 LED가 켜지고 없으면 꺼지면 된다.

## 4. 프린터

Bisofice 58mm USB 감열 프린터. 상품 페이지에 ESC/POS 지원이 확실히 적혀 있지 않았다.
프린터가 온 날 아래 순서로 바로 확인한다.

### 도착하면 할 일

1. 파이에 USB로 꽂고 `lsusb`로 보이는지 확인한다. VID와 PID를 `.env`에 적는다.
2. `scripts/test_print.py`로 영어 한 줄을 찍어 본다.
3. Pillow로 만든 한글 이미지를 찍어 본다.
4. 10분 넘게 그냥 둔 뒤 다시 찍어 본다 (자동 꺼짐 확인).
5. 종이가 나오는 방향, 슬롯 위치, 전원 버튼 위치, 본체 크기를 재서 HARDWARE.md에 적는다.

### 출력 코드

```python
from escpos.printer import Usb

p = Usb(PRINTER_VID, PRINTER_PID)
p.image(letter_image)   # 384px 폭, 흑백(1bit) PIL 이미지
p.text("\n\n\n\n\n")    # 종이가 슬롯 밖으로 나오게 여백
p.close()
```

권한 에러가 나면 udev 규칙을 추가한다.

```
# /etc/udev/rules.d/99-printer.rules
SUBSYSTEM=="usb", ATTR{idVendor}=="xxxx", ATTR{idProduct}=="xxxx", MODE="0666"
```

### 안 될 때

| 증상 | 해볼 것 |
|---|---|
| `lsusb`에 안 보임 | 케이블이 충전 전용인지 확인. 데이터 케이블로 바꾼다 |
| python-escpos로 연결이 안 됨 | `/dev/usb/lp0`가 생겼는지 보고 `escpos.printer.File("/dev/usb/lp0")`로 시도 |
| 글자는 되는데 이미지가 깨짐 | `p.image(img, impl="bitImageColumn")` 등 다른 방식으로 시도. 이미지를 256줄씩 나눠 보낸다 |
| USB로 아예 안 됨 | 블루투스로 페어링해서 `rfcomm` 시리얼로 ESC/POS를 보낸다 |
| 가만히 두면 꺼짐 | USB를 계속 꽂아 둔다. 그래도 꺼지면 5분마다 상태 조회 명령을 보낸다. 마지막 수단은 서보로 전원 버튼 누르기 |

`printer.py`는 `print_image(img) -> bool` 하나만 밖으로 내놓는다. 연결 방식이 바뀌어도 다른 코드는 안 고치게 하기 위해서다.

### 이미지 만들기

- 폭 384px, 높이는 내용에 따라 늘어난다.
- 폰트는 `assets/fonts/`의 TTF를 쓴다. 배치는 DESIGN.md의 인쇄물 항목을 따른다.
- 마지막에 `img.convert("1")`로 흑백으로 바꾼다.
- `render.py`는 파이가 없어도 PC에서 돌아가게 만든다. PNG로 저장해서 모양을 먼저 확인할 수 있다.

## 5. 서보

```python
from gpiozero import AngularServo

flag = AngularServo(18, min_angle=0, max_angle=90,
                    min_pulse_width=0.0005, max_pulse_width=0.0024)
flag.angle = 90    # 올림
sleep(0.5)
flag.detach()      # 떨림 방지
```

- lgpio는 소프트웨어 PWM이라 계속 신호를 주면 서보가 떤다. 움직인 뒤에는 `detach()`로 신호를 끊는다.
- 올림과 내림 각도는 조립한 뒤 맞춰서 `.env`에 둔다 (`FLAG_UP_ANGLE`, `FLAG_DOWN_ANGLE`).
- 깃발이 이미 그 자리에 있으면 다시 움직이지 않는다. 서보가 안 잡혀도(배선 전) 나머지 부품은 그대로 동작한다.

## 5-1. 부저

- 액티브 부저(GPIO24). 편지가 오면 짧게 두 번, 버튼 답장을 누르면 짧게 한 번 울린다.
- 편지가 왔을 때는 부저가 끝난 뒤 음성(`letter_arrived`)을 낸다. 겹치면 음성이 잘 안 들린다.

## 6. 소리

```bash
mpg123 -q assets/sounds/letter_arrived.mp3
```

- 음성은 미리 만든 mp3를 재생한다. 실행할 때 TTS로 만들지 않는다.
- Ubuntu는 기본 출력이 HDMI로 잡힐 수 있다. `pactl list short sinks`로 확인하고 3.5mm 단자로 바꾼다.
- 어르신이 잘 들으시게 음성 파일 자체의 음량을 크게 만들어 둔다.

## 7. 서버 연결

- 주소: `{SERVER_WS_URL}/{DEVICE_ID}`
- 연결되면 `hello`를 보내고, 30초마다 `heartbeat`를 보낸다.
- 끊기면 1초, 2초, 4초 … 최대 30초 간격으로 다시 연결한다.
- 연결이 없는 동안 누른 버튼 답장은 최대 10개까지 모아 뒀다가 연결되면 보낸다.
- 이벤트 형식은 API.md를 따른다.

## 8. 자동 시작

```ini
# /etc/systemd/system/jaljinaeni.service
[Unit]
Description=Jaljinaeni mailbox agent
After=network-online.target
Wants=network-online.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/jaljinaeni/device
Environment=GPIOZERO_PIN_FACTORY=lgpio
ExecStart=/home/ubuntu/jaljinaeni/device/.venv/bin/python -m agent
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now jaljinaeni
journalctl -u jaljinaeni -f    # 로그 보기
```

## 9. .env

### 장치 토큰 켜기

지금은 우체통 ID만 알면 누구나 우체통인 척 서버에 붙을 수 있다. 장치 토큰을 켜면 막힌다 (API.md WebSocket 인증).

1. 우체통 파이마다 (a, b 둘 다):

   ```bash
   cd ~/jaljinaeni
   bash scripts/deploy.sh device-token
   sudo systemctl restart jaljinaeni
   ```

   토큰은 `device/.env`의 `DEVICE_TOKEN`에만 쓰고(권한 600), 화면에는 `mailbox-a:{sha256}` 한 줄만 나온다.
2. 서버 파이 `server/.env`에 두 줄을 쉼표로 이어 넣고 다시 띄운다.

   ```
   DEVICE_TOKEN_HASHES=mailbox-a:{해시},mailbox-b:{해시}
   ```

   ```bash
   bash scripts/deploy.sh server
   ```

서버 값이 비어 있는 동안은 토큰을 검사하지 않으므로 우체통을 먼저 바꿔도 끊기지 않는다. 서버에 넣은 뒤 우체통 로그에 `403`이 보이면 그 우체통의 해시가 틀린 것이다. `device-token`을 다시 돌리고 서버 값을 바꾼다.


```
DEVICE_ID=mailbox-a
SERVER_WS_URL=wss://서버주소/ws/device
PRINTER_VID=0x0000
PRINTER_PID=0x0000
PRINTER_DEVICE_FILE=           # USB로 안 열리면 /dev/usb/lp0
PRINTER_MODE=file             # file / escpos / cups
PRINTER_CUPS_NAME=             # cups일 때 lpstat -p 이름. 비우면 기본 프린터
PRINTER_CUPS_HOST=             # 맥이 공유한 프린터면 맥 주소. 인쇄 전에 맥 631 포트 확인
PRINTER_CUPS_OPTIONS=          # lp -o 옵션, 쉼표 구분. 비우면 media=A4,fit-to-page
MOCK_HARDWARE=0
SOUND_DEVICE=                  # 안내음 출력 (aplay -l). 비우면 기본
JOIN_URL=                      # 가족 연결 QR 주소 https://.../join/{등록 코드}. 비우면 QR 안 뜸
```

### 인쇄 방식 (`PRINTER_MODE`)

| 값 | 쓰는 때 | 동작 |
|---|---|---|
| `file` (기본) | 감열 프린터가 없을 때, 시연 | `device/out/`에 PNG 저장. 우체통 화면에 그 종이 편지 이미지를 보여준다 |
| `escpos` | Bisofice 58mm 감열 프린터 | python-escpos USB 또는 `PRINTER_DEVICE_FILE` |
| `cups` | 실습실 일반 프린터 (A4) | 384px 편지를 4배로 키워 A4 PDF로 만들고 `lp`로 보낸다. 길면 여러 장. 보낸 PDF는 `device/out/`에 남긴다 |

cups 준비 (파이에서, 프린터를 USB로 꽂고):

```bash
bash device/scripts/setup_printer.sh
```

CUPS·드라이버 설치, 프린터 등록(`lab`), 인쇄 설정 변경, 에이전트 재시작까지 한다. 프린터 없이 미리 실행하면 설치만 한다.
주소가 여러 개거나 네트워크 프린터면 주소를 붙여 실행하고, 프린터 없이 시연하려면 `--off`를 붙인다 (`PRINTER_MODE=file`).

#### 맥이 공유한 A4 감열 프린터 (HM-24-28)

리눅스 드라이버가 없는 프린터(Marklife/레터치 HM-24-28, 맥 이름 `YXQ HM-24-28`)는 맥에 연결해 두고 맥이 공유한다.
파이는 raw 큐로 PDF만 넘기고 변환은 맥 드라이버가 한다.

1. 맥: 시스템 설정 > 일반 > 공유 > **프린터 공유** 켜고 프린터 체크. 맥 터미널 `lpstat -p`로 큐 이름(예: `YXQ_HM_24_28_2`), `scutil --get LocalHostName`으로 맥 이름 확인. 시연 중엔 `caffeinate -dis`로 잠자기 막기. 맥이 잠들면 프린터 공유가 멈춰서 편지가 늦게 나온다. 충전기에 꽂아 둘 때는 `sudo pmset -c sleep 0`으로 아예 잠들지 않게 한다
2. 파이(두 대 모두):

```bash
bash device/scripts/setup_printer.sh --mac imjemin-ui-MacBookAir.local YXQ_HM_24_28_2
```

mDNS(avahi) 설치, 큐 `mac_a4` 등록(`-m raw`, `printer-error-policy=retry-job`), `.env`에 `PRINTER_MODE=cups`·`PRINTER_CUPS_NAME=mac_a4`·`PRINTER_CUPS_HOST=맥주소` 쓰고 에이전트 재시작까지 한다. `.local`이 안 찾아지면 맥 IP를 쓴다.

맥 IP는 자동으로 맞춘다. 맥에서 한 번 설치하면 launchd가 맥 IP를 서버에 알리고(`PUT /api/print-host`), 서버가 옛 주소를 쓰는 우체통에 `printer_command`를 보낸다.

```bash
bash device/scripts/mac_print_host.sh install https://jal.imjemin.co.kr YXQ_HM_24_28_2
```

처음 설치할 때 출력되는 `PRINT_HOST_TOKEN_HASH=...` 줄을 서버 `server/.env`에 넣고 서버를 다시 띄운다. 토큰은 맥 `~/.config/jaljinaeni/print-host-header`(권한 600)에만 있다. 로그는 `~/.config/jaljinaeni/print-host.log`, 지우기는 `uninstall`.

맥 IP가 바뀌면(학교 와이파이 등) 파이에 들어가지 않고 관리자 화면 `/admin/printer`에서 맥 주소를 고치면 된다. 에이전트가 `lpadmin -p mac_a4 -v ipp://{맥}:631/printers/{큐} -m raw`로 큐를 다시 등록하고 `device/data/printer.json`에 저장한다(재시작해도 유지, `.env`보다 우선). `lpadmin`은 `setup_printer.sh`가 넣은 `lpadmin` 그룹으로 sudo 없이 부르고, 거절되면 `sudo -n lpadmin`으로 한 번 더 해 본다(이 경우 `/etc/sudoers.d/jaljinaeni-lpadmin`에 `ubuntu ALL=(root) NOPASSWD: /usr/sbin/lpadmin`).

같은 화면에서 인쇄 크기(`receipt` 영수증 모양 / `a4` A4 꽉 차게)도 고른다. `print_layout_command`를 받으면 다음 편지부터 바뀌고 `device/data/print_layout.json`에 저장한다(재시작해도 유지, `.env`의 `PRINT_LAYOUT`보다 우선).

용지도 같은 화면에서 고른다. 57mm 롤(`narrow57`, 시연용)과 37mm 롤(`narrow37`, 체험용)은 프린터 가운데에 넣는다. 두 우체통이 프린터 하나를 같이 쓰므로 롤을 바꿔 끼우면 **우체통 A·B 둘 다** 바꾼다. 인쇄가 한쪽으로 치우치면 파이 `device/.env`의 `NARROW_ROLL_CENTER_MM`(기본 105)을 고치고 에이전트를 다시 켠다.

파이의 `lp`는 맥이 꺼져 있어도 파이 대기열에 넣고 성공을 돌려준다. 그래서 `PRINTER_CUPS_HOST`가 있으면 인쇄 전에 맥 631 포트를 확인하고, 안 닿으면 `printer_offline`으로 실패 처리한다(편지는 `printed`가 안 가서 나중에 다시 온다). 보낸 뒤에는 작업이 파이 대기열에서 끝날 때까지(파이 ipp 백엔드는 맥에서 인쇄가 끝나야 끝낸다) 2초마다 `lpstat -l -W not-completed -o mac_a4`로 확인하고, 끝나야 `printed`를 보낸다. 3분 안에 안 끝나거나 보류(`job-hold-until`)되면 작업을 `cancel`하고 `printer_offline`으로 실패 처리한다(나중에 같은 편지가 두 번 나오지 않게).

3번(30초 간격) 다 실패한 편지는 에이전트가 15초마다 프린터를 확인하다가 다시 준비되면(맥이 깨어나면 등) 버튼을 누르지 않아도 바로 다시 인쇄한다 (`controller.watch_printer`). "맥에 안 닿음" 로그는 상태가 바뀔 때만 남긴다.
맥은 켜져 있는데 프린터만 빠져 있으면 맥 대기열에 쌓였다가 다시 꽂으면 나온다.

장소가 바뀌어 맥 IP가 달라지면 관리자 페이지에서 프린터 맥 주소를 바꾼다 (`printer_config`, 아직 구현 전. [API.md](API.md) "공유 프린터 맥 주소 바꾸기"). 그 전까지는 setup 스크립트를 새 IP로 다시 돌린다. 맥 IP는 맥에서 `ipconfig getifaddr en0`.

`MOCK_HARDWARE=1`이면 아케이드 버튼·LED(GPIO) 없이 로그만 찍는다 (노트북). 인쇄는 `PRINTER_MODE`가 따로 정한다.

### 버튼·LED·안내음 (`agent/hardware.py`)

- 아케이드 버튼 GPIO5/6/13 → 고마워/사랑해/보고싶어 답장. 화면 버튼과 같은 3초 쿨다운.
- 편지를 받음 → LED(GPIO23) 켬 + `letter_arrived` 안내음. 답장하면 LED 끔 + `reply_*` 안내음.
- 안내음은 `device/assets/sounds/` (README 참고). 배선 확인: `python -m scripts.test_gpio`

### 전원 켠 뒤 테스트 (`agent/self_test.py`)

관리자 화면 `/admin`의 우체통 [테스트]를 누르면 편지가 온 것처럼 화면·깃발·LED·부저·안내음을 움직이고 테스트 종이를 한 장 인쇄한다. 5초 뒤 원래대로 돌아간다.

- 화면: 키오스크가 10초 안에 로컬 API를 불렀는지 본다. 프린터: 인쇄 작업이 끝났는지 본다. 소리: 재생 프로그램이 오류 없이 끝났는지 본다 (볼륨이 0인 것은 모른다).
- 깃발·LED·부저·버튼: 핀을 열었는지만 본다. 선이 빠진 것은 모르므로 눈과 귀로 확인한다.
- 테스트 편지는 서버에 저장하지 않고, 그동안 답장 버튼을 눌러도 가족에게 가지 않는다. 인쇄에 실패해도 다시 하지 않는다.

### 시연 (서버·프린터 없이)

```bash
curl -X POST localhost:8765/demo/letter -H 'Content-Type: application/json' \
  -d '{"sender_name":"BSSM2","content":"잘 지내니?"}'
```

우체통에 편지가 온 것처럼 인쇄(가짜)·화면·LED·소리가 나온다. 이 편지는 서버에 `printed`를 보내지 않는다. 답장 버튼은 진짜로 서버에 보낸다.

## 10. 전원

- 파이 4는 5V 3A 어댑터를 쓴다.
- 프린터는 배터리가 들어 있고 파이 USB로 충전하면서 쓴다.
- 인쇄할 때 파이가 재부팅되거나 저전압 경고가 뜨면 프린터 충전만 별도 충전기로 옮긴다.

## 11. 로컬 API (키오스크 화면)

우체통 화면(웹 `/device/{device_id}?local=http://localhost:8765`)이 버튼을 누르면 부르는 API다.
에이전트 안에서 같이 돈다 (`agent/local_api.py`). `127.0.0.1:8765`에서만 열려서 다른 기기는 부를 수 없다.

| 메서드 | 경로 | 설명 |
|---|---|---|
| GET | `/` | 살아 있는지. `{"ok": true, "device_id": "mailbox-a"}` |
| GET | `/status` | `connected`(서버 연결), `printer_ok`, `print_failed`(마지막 인쇄 실패), `waiting_letter_count`(인쇄 기다리는 편지 수), `unread_letters`(도착했고 안 읽은 편지, 오래된 순. 인쇄가 끝나기 전에도 들어 있다), `last_quick_reply`(마지막 버튼 답장 `{reply, pressed_at}`), `printer_mode`, `join_qr`(가족 연결 QR이 있는지), `residents`(어르신 `[{id, name}]`, 서버 `device_info`), `pending_reply`("누가 보내세요?" 고르는 중인 답장 `{reply, seconds_left}` 또는 `null`) |
| POST | `/quick-reply` | `{"reply": "thanks" \| "love" \| "miss"}` → 서버에 `quick_reply`. 어르신이 2명 이상이면 바로 안 보내고 `choosing` |
| POST | `/quick-reply/sender` | `{"resident_id": 2 \| null}` "누가 보내세요?"에서 고른 어르신으로 보낸다. `null`은 "다 같이"(우체통 이름). 고르는 중인 답장이 없으면 `409`, 이 우체통 어르신이 아니면 `400` |
| POST | `/read` | "다 읽었어요" → 서버에 `read` (`source: button`) |
| POST | `/printer/retry` | "종이 넣었어요" → 3번 실패해서 멈춘 편지를 다시 인쇄. `{"retried": 1}` |
| GET | `/letters/{id}/image` | 인쇄한 편지 이미지 PNG (최근 10통). `printer_mode`가 `file`이면 화면이 이걸 보여준다 |
| GET | `/join-qr` | 가족 연결 QR PNG. `JOIN_URL`이 비어 있으면 404 |
| POST | `/demo/letter` | 시연 편지 주입 `{"sender_name", "content"}` → `{"id"}` |

- 버튼 응답은 `{"result": "sent" | "queued" | "ignored" | "choosing" | "no_letter"}`. `queued`는 연결이 없어 모아 둔 것(최대 10개), `ignored`는 3초 안에 또 누른 것, `choosing`은 누가 보내는지 고르는 중인 것, `no_letter`는 답장할 편지가 없어 보내지 않은 것이다 (화면에 "아직 온 편지가 없어요"를 3초 보여준다).
- "누가 보내세요?" (docs/SPEC.md): 어르신이 2명 이상이면 답장 버튼(아케이드·화면)을 눌러도 10초 동안 보내지 않고 화면에서 고르기를 기다린다. 부저와 소리는 바로 난다. 10초가 지나면 `resident_id` 없이 보내고, 그사이 다른 답장을 누르면 앞 답장을 먼저 그대로 보낸다. 어르신이 1명이면 묻지 않고 그 사람으로, `device_info`를 아직 못 받았으면 묻지 않고 바로 보낸다.
- 답장이나 읽음을 누르면 `unread_letters`가 비워진다. 서버도 그 우체통이 받은 편지를 모두 읽음으로 바꾼다.
- 인쇄가 끝나기 전에 답장이나 읽음을 누르면, 인쇄가 끝나 `printed`를 보낸 뒤 `read`를 한 번 더 보낸다. 서버는 인쇄된 편지만 읽음으로 바꾸기 때문이다.
- `unread_letters`는 에이전트 메모리에만 있다. 에이전트를 다시 켜면 비어 있다.
- 화면이 2~3초마다 `/status`를 불러서 "편지가 왔어요" 화면을 띄운다.
- CORS: `LOCAL_API_ALLOWED_ORIGINS`(기본 `https://jal.imjemin.co.kr`, `http://localhost:18080`, `http://localhost:5173`)에서 온 요청만 응답을 읽을 수 있다.
- Chrome 142부터 공개 사이트가 localhost를 부르면 허용 팝업이 뜬다. `device/kiosk/install.sh`가 Chromium 정책 `LocalNetworkAccessAllowedForUrls`로 화면 주소를 미리 허용한다.
