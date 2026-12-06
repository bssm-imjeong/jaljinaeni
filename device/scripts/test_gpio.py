"""아케이드 버튼·LED·깃발(서보)·부저·종이 센서·안내음 배선 확인 (파이에서, 에이전트는 끄고)

    cd device && GPIOZERO_PIN_FACTORY=lgpio .venv/bin/python -m scripts.test_gpio

1. 시작하면 깃발을 올렸다 내리고, LED를 깜빡이고, 부저를 두 번 울리고, 안내음을 낸다.
2. 버튼을 누르면 이름이 찍히고 LED가 깜빡이고 부저가 한 번 울리고 답장 안내음이 나온다.
3. 종이 센서 앞에 종이를 대면 "종이 보임", 치우면 "종이 안 보임"이 찍힌다.
   거꾸로 찍히면 .env의 PAPER_SENSOR_ACTIVE_LOW를 바꾼다. 모듈의 가변저항으로 감도를 맞춘다.
깃발 각도는 .env의 FLAG_UP_ANGLE, FLAG_DOWN_ANGLE로 맞춘다. Ctrl+C로 끝.
"""

from __future__ import annotations

import os
from signal import pause
from time import sleep

from dotenv import load_dotenv
from gpiozero import LED, AngularServo, Button, Buzzer, DigitalInputDevice

from agent.config import DEVICE_DIR
from agent.hardware import (
    BUTTON_PINS,
    BUZZER_PIN,
    FLAG_PIN,
    LED_PIN,
    PAPER_SENSOR_PIN,
    SOUND_LETTER_ARRIVED,
    SOUND_REPLY,
    PromptPlayer,
)


def main() -> None:
    load_dotenv(DEVICE_DIR / ".env")
    up_angle = int(os.getenv("FLAG_UP_ANGLE", "90"))
    down_angle = int(os.getenv("FLAG_DOWN_ANGLE", "0"))
    active_low = os.getenv("PAPER_SENSOR_ACTIVE_LOW", "1").strip().lower() in {"1", "true", "yes", "on"}

    sounds = PromptPlayer()
    led = LED(LED_PIN)
    buzzer = Buzzer(BUZZER_PIN)
    flag = AngularServo(FLAG_PIN, min_angle=0, max_angle=180, min_pulse_width=0.0005, max_pulse_width=0.0024)

    print(f"깃발 GPIO{FLAG_PIN}: 올림 {up_angle}도 → 내림 {down_angle}도")
    flag.angle = up_angle
    sleep(1)
    flag.angle = down_angle
    sleep(1)
    flag.detach()

    led.blink(on_time=0.3, off_time=0.3, n=3)
    buzzer.beep(on_time=0.15, off_time=0.15, n=2, background=False)
    sounds.play(SOUND_LETTER_ARRIVED)

    buttons = []
    for reply, pin in BUTTON_PINS.items():
        button = Button(pin, pull_up=True, bounce_time=0.1)

        def pressed(reply: str = reply, pin: int = pin) -> None:
            print(f"버튼 {reply} (GPIO{pin}) 눌림")
            led.blink(on_time=0.2, off_time=0.2, n=2)
            buzzer.beep(on_time=0.15, off_time=0.15, n=1)
            sounds.play(SOUND_REPLY[reply])

        button.when_pressed = pressed
        buttons.append(button)

    sensor = DigitalInputDevice(PAPER_SENSOR_PIN, pull_up=None, active_state=not active_low)
    sensor.when_activated = lambda: print(f"종이 보임 (GPIO{PAPER_SENSOR_PIN})")
    sensor.when_deactivated = lambda: print(f"종이 안 보임 (GPIO{PAPER_SENSOR_PIN})")

    print(f"버튼 {BUTTON_PINS}, LED GPIO{LED_PIN}, 부저 GPIO{BUZZER_PIN}. 눌러 보세요 (Ctrl+C로 끝)")
    pause()


if __name__ == "__main__":
    main()
