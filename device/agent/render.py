"""편지를 감열 프린터용 흑백 이미지로 만든다.

배치는 docs/DESIGN.md 5장(인쇄물)을 따른다.
파이가 없어도 PC에서 돌아가므로 `python -m scripts.render_sample`로 PNG를 먼저 확인할 수 있다.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PAPER_WIDTH = 384  # 58mm 프린터 인쇄 폭 (px)
SIDE_MARGIN = 16
CONTENT_WIDTH = PAPER_WIDTH - SIDE_MARGIN * 2

DATE_FONT_SIZE = 24
BODY_FONT_SIZE = 36
BODY_LINE_HEIGHT = 1.5
SIGNATURE_FONT_SIZE = 28
QUICK_REPLY_FONT_SIZE = 72
QUICK_REPLY_CAPTION_SIZE = 24
FOOTER_FONT_SIZE = 20

FOOTER_TEXT = "버튼 하나로 전하는 안부"

KST = timezone(timedelta(hours=9), "KST")
WEEKDAYS = ("월", "화", "수", "목", "금", "토", "일")

ASSETS_FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

# 인쇄용 폰트 (DESIGN.md 3장). assets/fonts/ 에 없으면 시스템 한글 폰트로 대신한다.
DISPLAY_FONT_CANDIDATES = (
    ASSETS_FONT_DIR / "Jua-Regular.ttf",
    Path("/usr/share/fonts/truetype/nanum/NanumGothicExtraBold.ttf"),
    Path("/Library/Fonts/NanumGothicExtraBold.otf"),
    Path.home() / "Library/Fonts/NanumGothic-ExtraBold.ttf",
)
BODY_FONT_CANDIDATES = (
    ASSETS_FONT_DIR / "GothicA1-Bold.ttf",
    Path("/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"),
    Path("/Library/Fonts/NanumGothicBold.otf"),
    Path.home() / "Library/Fonts/NanumGothic-Bold.ttf",
)


# 이모지와 그 조합용 문자는 인쇄 폰트에 없어서 네모로 깨진다.
_HEART_EMOJI = re.compile("[❤\U0001F493-\U0001F49F\U0001F5A4\U0001F90D\U0001F90E\U0001F9E1♥]️?")
_EMOJI = re.compile(
    "["
    "\U0001F000-\U0001FAFF"  # 그림 이모지 전체
    "☀-➿"  # 기타 기호, 딩뱃
    "⬀-⯿"
    "︎️"  # 이모지 표시 선택자
    "‍"  # 이모지 결합 문자 (ZWJ)
    "\U000E0020-\U000E007F"  # 국기 태그
    "]"
)


class FontNotFoundError(RuntimeError):
    pass


@dataclass(frozen=True)
class PrintableLetter:
    """new_letter 이벤트 data 중 인쇄에 필요한 값"""

    type: str  # "text" 또는 "quick"
    sender_name: str
    content: str
    created_at: datetime
    # 받는 사람 호칭("할아버지")과 상대가 나를 부르는 호칭("손자"). 관계 없이 보낸 편지는 빈 문자열이다.
    recipient_title: str = ""
    sender_title: str = ""

    @classmethod
    def from_event_data(cls, data: dict) -> PrintableLetter:
        return cls(
            type=data.get("type", "text"),
            sender_name=data.get("sender_name") or "",
            content=data.get("content", ""),
            created_at=parse_utc_datetime(data["created_at"]),
            recipient_title=data.get("recipient_title") or "",
            sender_title=data.get("sender_title") or "",
        )


def parse_utc_datetime(value: str) -> datetime:
    """서버 시각(UTC ISO 8601, 끝이 Z일 수 있음)을 aware datetime으로 바꾼다."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def clean_text(text: str) -> str:
    """하트 이모지는 ♥로 바꾸고, 나머지 이모지는 지운다."""
    text = _HEART_EMOJI.sub("♥", text)
    text = text.replace("♥", "\0")  # ♥는 남기기 위해 잠깐 다른 글자로 바꿔 둔다
    text = _EMOJI.sub("", text)
    return text.replace("\0", "♥").replace("\r\n", "\n").strip()


def format_letter_date(moment: datetime) -> str:
    local = moment.astimezone(KST)
    return f"{local.year}년 {local.month}월 {local.day}일 {WEEKDAYS[local.weekday()]}요일"


def format_quick_reply_time(moment: datetime) -> str:
    local = moment.astimezone(KST)
    period = "오전" if local.hour < 12 else "오후"
    hour = local.hour % 12 or 12
    minute = f" {local.minute}분" if local.minute else ""
    return f"{local.month}월 {local.day}일 {period} {hour}시{minute}"


def _resolve_font_path(env_name: str, candidates: tuple[Path, ...]) -> Path:
    override = os.getenv(env_name)
    paths = (Path(override),) if override else candidates
    for path in paths:
        if path.is_file():
            return path
    raise FontNotFoundError(
        f"No Korean font found for {env_name}. "
        f"Run scripts/download_fonts.sh or set {env_name}. Tried: {[str(p) for p in paths]}"
    )


@lru_cache(maxsize=None)
def load_font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    if kind == "display":
        path = _resolve_font_path("FONT_DISPLAY_PATH", DISPLAY_FONT_CANDIDATES)
    else:
        path = _resolve_font_path("FONT_BODY_PATH", BODY_FONT_CANDIDATES)
    return ImageFont.truetype(str(path), size)


def wrap_by_character(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """글자 단위로 줄을 나눈다. 한글은 띄어쓰기 기준으로 자르면 줄이 너무 짧아진다 (DESIGN.md)."""
    lines: list[str] = []
    for paragraph in text.split("\n"):
        current = ""
        for char in paragraph:
            candidate = current + char
            if current and font.getlength(candidate) > max_width:
                lines.append(current.rstrip())
                current = "" if char == " " else char
            else:
                current = candidate
        lines.append(current.rstrip())
    return lines


class _Canvas:
    """위에서부터 아래로 내려가며 그리는 세로로 긴 캔버스.

    높이를 미리 알 수 없어서 넉넉한 높이로 그린 뒤 마지막에 잘라낸다.
    """

    def __init__(self, max_height: int) -> None:
        self.image = Image.new("L", (PAPER_WIDTH, max_height), 255)
        self.draw = ImageDraw.Draw(self.image)
        self.y = 0

    def space(self, height: int) -> None:
        self.y += height

    def text(self, text: str, font: ImageFont.FreeTypeFont, align: str = "left", line_height: float = 1.3) -> None:
        width = font.getlength(text)
        if align == "center":
            x = (PAPER_WIDTH - width) / 2
        elif align == "right":
            x = PAPER_WIDTH - SIDE_MARGIN - width
        else:
            x = SIDE_MARGIN
        self.draw.text((x, self.y), text, font=font, fill=0)
        self.y += round(font.size * line_height)

    def rule(self, dashed: bool = False) -> None:
        left, right = SIDE_MARGIN, PAPER_WIDTH - SIDE_MARGIN
        if dashed:
            for x in range(left, right, 12):
                self.draw.line((x, self.y, min(x + 6, right), self.y), fill=0, width=2)
        else:
            self.draw.line((left, self.y, right, self.y), fill=0, width=2)
        self.y += 2

    def envelope(self, width: int = 56, height: int = 36) -> None:
        """머리말 장식: 가운데에 작은 편지봉투"""
        left = (PAPER_WIDTH - width) // 2
        top, bottom, right = self.y, self.y + height, left + width
        self.draw.rectangle((left, top, right, bottom), outline=0, width=3)
        self.draw.line((left, top, left + width // 2, top + height * 3 // 5, right, top), fill=0, width=3)
        self.y = bottom + 2

    def heart(self, size: int) -> None:
        """폰트에 ♥가 없을 수 있어서 도형으로 그린다."""
        left = (PAPER_WIDTH - size) // 2
        top = self.y
        radius = size // 4
        self.draw.ellipse((left, top, left + radius * 2, top + radius * 2), fill=0)
        self.draw.ellipse((left + size - radius * 2, top, left + size, top + radius * 2), fill=0)
        self.draw.polygon(
            [(left, top + radius), (left + size, top + radius), (left + size // 2, top + size)],
            fill=0,
        )
        self.y += size

    def finish(self, bottom_padding: int = 24) -> Image.Image:
        cropped = self.image.crop((0, 0, PAPER_WIDTH, self.y + bottom_padding))
        # 감열 프린터는 회색을 못 찍으므로 1비트로 바꾼다. 디더링하면 글자 가장자리가 지저분해져서 끈다.
        return cropped.point(lambda value: 0 if value < 160 else 255).convert("1", dither=Image.Dither.NONE)


def render_text_letter(letter: PrintableLetter) -> Image.Image:
    body_font = load_font("body", BODY_FONT_SIZE)
    lines = wrap_by_character(clean_text(letter.content), body_font, CONTENT_WIDTH)
    body_line_px = round(BODY_FONT_SIZE * BODY_LINE_HEIGHT)
    # 받는 사람 호칭 한 줄이 더 들어갈 수 있어서 그만큼 여유를 둔다.
    canvas = _Canvas(max_height=680 + body_line_px * len(lines))

    canvas.space(24)
    canvas.envelope()
    canvas.space(16)
    canvas.text(format_letter_date(letter.created_at), load_font("body", DATE_FONT_SIZE), align="center")
    canvas.space(8)
    canvas.rule()
    canvas.space(24)
    recipient = clean_text(letter.recipient_title)
    if recipient:
        canvas.text(f"{recipient}께", load_font("display", SIGNATURE_FONT_SIZE))
        canvas.space(12)
    for line in lines:
        canvas.text(line, body_font, line_height=BODY_LINE_HEIGHT)
    canvas.space(16)
    canvas.rule()
    canvas.space(16)
    sender = " ".join(part for part in (clean_text(letter.sender_title), clean_text(letter.sender_name)) if part)
    if sender:
        canvas.text(f"{sender} 드림", load_font("display", SIGNATURE_FONT_SIZE), align="right")
    canvas.space(16)
    canvas.rule(dashed=True)
    canvas.space(10)
    canvas.text(FOOTER_TEXT, load_font("body", FOOTER_FONT_SIZE), align="center")
    return canvas.finish()


def render_quick_reply(letter: PrintableLetter) -> Image.Image:
    phrase_font = load_font("display", QUICK_REPLY_FONT_SIZE)
    caption_font = load_font("body", QUICK_REPLY_CAPTION_SIZE)
    phrase_lines = wrap_by_character(clean_text(letter.content), phrase_font, CONTENT_WIDTH)
    canvas = _Canvas(max_height=500 + QUICK_REPLY_FONT_SIZE * 2 * len(phrase_lines))

    canvas.space(24)
    canvas.heart(40)
    canvas.space(16)
    for line in phrase_lines:
        canvas.text(line, phrase_font, align="center", line_height=1.25)
    canvas.space(12)
    sender = clean_text(letter.sender_name)
    if sender:
        canvas.text(f"{sender}에서", caption_font, align="center")
    canvas.text(format_quick_reply_time(letter.created_at), caption_font, align="center")
    return canvas.finish()


def render_letter(letter: PrintableLetter) -> Image.Image:
    """편지 종류에 맞는 384px 폭 흑백(1bit) 이미지를 만든다."""
    if letter.type == "quick":
        return render_quick_reply(letter)
    return render_text_letter(letter)
