"""아케이드 버튼·LED·안내음 배선 확인 (파이에서, 에이전트는 끄고)

    cd device && GPIOZERO_PIN_FACTORY=lgpio .venv/bin/python -m scripts.test_gpio

버튼을 누르면 이름이 찍히고 LED가 깜빡이고 답장 안내음이 나온다. Ctrl+C로 끝.
"""

from __future__ import annotations

from signal import pause

from gpiozero import LED, Button

from agent.hardware import BUTTON_PINS, LED_PIN, SOUND_LETTER_ARRIVED, SOUND_REPLY, PromptPlayer


def main() -> None:
    sounds = PromptPlayer()
    led = LED(LED_PIN)
    led.blink(on_time=0.3, off_time=0.3, n=3)
    sounds.play(SOUND_LETTER_ARRIVED)
    buttons = []
    for reply, pin in BUTTON_PINS.items():
        button = Button(pin, pull_up=True, bounce_time=0.1)

        def pressed(reply: str = reply, pin: int = pin) -> None:
            print(f"버튼 {reply} (GPIO{pin}) 눌림")
            led.blink(on_time=0.2, off_time=0.2, n=2)
            sounds.play(SOUND_REPLY[reply])

        button.when_pressed = pressed
        buttons.append(button)
    print(f"버튼 {BUTTON_PINS}, LED GPIO{LED_PIN}. 눌러 보세요 (Ctrl+C로 끝)")
    pause()


if __name__ == "__main__":
    main()
