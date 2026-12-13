"""편지를 감열 프린터용 흑백 이미지로 만든다.

배치는 docs/DESIGN.md 5장(인쇄물)을 따른다. 인쇄 크기(layout)는 두 가지다.
- receipt: 384px 폭 (58mm 감열지 그대로, A4 프린터에서는 4배로 키워 13cm 폭)
- a4: A4 한 장(300dpi)을 꽉 채운다. 본문 글자 크기를 한 장에 들어가는 가장 큰 크기로 고른다.
  너무 길면 가장 작은 크기로 여러 장에 나눠 찍는다.
파이가 없어도 PC에서 돌아가므로 `python -m scripts.render_sample`로 PNG를 먼저 확인할 수 있다.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Literal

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

PrintLayout = Literal["receipt", "a4"]
PRINT_LAYOUTS: tuple[str, ...] = ("receipt", "a4")
DEFAULT_PRINT_LAYOUT: PrintLayout = "receipt"

# A4 300dpi. printer.py가 이 폭의 이미지는 키우지 않고 그대로 A4 쪽에 놓는다.
A4_PAGE_WIDTH = 2480
A4_PAGE_HEIGHT = 3508
A4_PAGE_MARGIN = 236  # 약 2cm
A4_USABLE_HEIGHT = A4_PAGE_HEIGHT - A4_PAGE_MARGIN * 2
# a4 본문 글자 크기 범위(px, 300dpi). 220px ≈ 18mm, 96px ≈ 8mm
A4_BODY_MAX_SIZE = 220
A4_BODY_MIN_SIZE = 96
A4_QUICK_MAX_SIZE = 400
A4_QUICK_MIN_SIZE = 160
A4_FONT_STEP = 8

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


@dataclass(frozen=True)
class _Style:
    """인쇄 크기별 치수. unit은 여백·간격 배율이다."""

    width: int
    margin: int
    unit: int
    date_size: int
    signature_size: int
    footer_size: int
    caption_size: int
    rule_width: int
    envelope_size: tuple[int, int]
    envelope_line: int
    heart_size: int


RECEIPT_STYLE = _Style(
    width=PAPER_WIDTH,
    margin=SIDE_MARGIN,
    unit=1,
    date_size=DATE_FONT_SIZE,
    signature_size=SIGNATURE_FONT_SIZE,
    footer_size=FOOTER_FONT_SIZE,
    caption_size=QUICK_REPLY_CAPTION_SIZE,
    rule_width=2,
    envelope_size=(56, 36),
    envelope_line=3,
    heart_size=40,
)
# 좌우 여백은 이미지 안에 둔다 (A4 쪽 폭 그대로). 위아래 여백은 printer.py가 쪽에 놓을 때 준다.
A4_STYLE = _Style(
    width=A4_PAGE_WIDTH,
    margin=A4_PAGE_MARGIN,
    unit=4,
    date_size=84,
    signature_size=120,
    footer_size=64,
    caption_size=96,
    rule_width=6,
    envelope_size=(224, 144),
    envelope_line=10,
    heart_size=160,
)


class _Canvas:
    """위에서부터 아래로 내려가며 그리는 세로로 긴 캔버스.

    높이를 미리 알 수 없어서 넉넉한 높이로 그린 뒤 마지막에 잘라낸다.
    max_height가 None이면 그리지 않고 높이만 잰다 (a4 글자 크기 고르기).
    """

    def __init__(self, style: _Style, max_height: int | None) -> None:
        self.style = style
        self.image = Image.new("L", (style.width, max_height), 255) if max_height is not None else None
        self.draw = ImageDraw.Draw(self.image) if self.image is not None else None
        self.y = 0

    @property
    def content_width(self) -> int:
        return self.style.width - self.style.margin * 2

    def space(self, height: int) -> None:
        self.y += height * self.style.unit

    def text(self, text: str, font: ImageFont.FreeTypeFont, align: str = "left", line_height: float = 1.3) -> None:
        if self.draw is not None:
            width = font.getlength(text)
            if align == "center":
                x = (self.style.width - width) / 2
            elif align == "right":
                x = self.style.width - self.style.margin - width
            else:
                x = self.style.margin
            self.draw.text((x, self.y), text, font=font, fill=0)
        self.y += round(font.size * line_height)

    def rule(self, dashed: bool = False) -> None:
        left, right = self.style.margin, self.style.width - self.style.margin
        line_width = self.style.rule_width
        if self.draw is not None:
            if dashed:
                dash, gap = 6 * self.style.unit, 12 * self.style.unit
                for x in range(left, right, gap):
                    self.draw.line((x, self.y, min(x + dash, right), self.y), fill=0, width=line_width)
            else:
                self.draw.line((left, self.y, right, self.y), fill=0, width=line_width)
        self.y += line_width

    def envelope(self) -> None:
        """머리말 장식: 가운데에 작은 편지봉투"""
        width, height = self.style.envelope_size
        line = self.style.envelope_line
        left = (self.style.width - width) // 2
        top, bottom, right = self.y, self.y + height, left + width
        if self.draw is not None:
            self.draw.rectangle((left, top, right, bottom), outline=0, width=line)
            self.draw.line((left, top, left + width // 2, top + height * 3 // 5, right, top), fill=0, width=line)
        self.y = bottom + 2 * self.style.unit

    def heart(self) -> None:
        """폰트에 ♥가 없을 수 있어서 도형으로 그린다."""
        size = self.style.heart_size
        left = (self.style.width - size) // 2
        top = self.y
        radius = size // 4
        if self.draw is not None:
            self.draw.ellipse((left, top, left + radius * 2, top + radius * 2), fill=0)
            self.draw.ellipse((left + size - radius * 2, top, left + size, top + radius * 2), fill=0)
            self.draw.polygon(
                [(left, top + radius), (left + size, top + radius), (left + size // 2, top + size)],
                fill=0,
            )
        self.y += size

    def finish(self, bottom_padding: int = 24) -> Image.Image:
        if self.image is None:
            raise RuntimeError("measure-only canvas has no image")
        cropped = self.image.crop((0, 0, self.style.width, self.y + bottom_padding * self.style.unit))
        # 감열 프린터는 회색을 못 찍으므로 1비트로 바꾼다. 디더링하면 글자 가장자리가 지저분해져서 끈다.
        return cropped.point(lambda value: 0 if value < 160 else 255).convert("1", dither=Image.Dither.NONE)


def _draw_text_letter(canvas: _Canvas, letter: PrintableLetter, body_font: ImageFont.FreeTypeFont) -> None:
    style = canvas.style
    lines = wrap_by_character(clean_text(letter.content), body_font, canvas.content_width)
    signature_font = load_font("display", style.signature_size)

    canvas.space(24)
    canvas.envelope()
    canvas.space(16)
    canvas.text(format_letter_date(letter.created_at), load_font("body", style.date_size), align="center")
    canvas.space(8)
    canvas.rule()
    canvas.space(24)
    recipient = clean_text(letter.recipient_title)
    if recipient:
        canvas.text(f"{recipient}께", signature_font)
        canvas.space(12)
    for line in lines:
        canvas.text(line, body_font, line_height=BODY_LINE_HEIGHT)
    canvas.space(16)
    canvas.rule()
    canvas.space(16)
    sender = " ".join(part for part in (clean_text(letter.sender_title), clean_text(letter.sender_name)) if part)
    if sender:
        canvas.text(f"{sender} 드림", signature_font, align="right")
    canvas.space(16)
    canvas.rule(dashed=True)
    canvas.space(10)
    canvas.text(FOOTER_TEXT, load_font("body", style.footer_size), align="center")


def _draw_quick_reply(canvas: _Canvas, letter: PrintableLetter, phrase_font: ImageFont.FreeTypeFont) -> None:
    caption_font = load_font("body", canvas.style.caption_size)
    phrase_lines = wrap_by_character(clean_text(letter.content), phrase_font, canvas.content_width)

    canvas.space(24)
    canvas.heart()
    canvas.space(16)
    for line in phrase_lines:
        canvas.text(line, phrase_font, align="center", line_height=1.25)
    canvas.space(12)
    sender = clean_text(letter.sender_name)
    if sender:
        canvas.text(f"{sender}에서", caption_font, align="center")
    canvas.text(format_quick_reply_time(letter.created_at), caption_font, align="center")


def _render(style: _Style, draw, letter: PrintableLetter, font: ImageFont.FreeTypeFont) -> Image.Image:
    """한 번 재서 높이를 알고 그 높이로 그린다."""
    measure = _Canvas(style, max_height=None)
    draw(measure, letter, font)
    canvas = _Canvas(style, max_height=measure.y + 64 * style.unit)
    draw(canvas, letter, font)
    return canvas.finish()


def _fit_font(kind: str, max_size: int, min_size: int, draw, letter: PrintableLetter) -> ImageFont.FreeTypeFont:
    """A4 한 장(위아래 여백 제외)에 들어가는 가장 큰 글자 크기. 안 들어가면 가장 작은 크기 (여러 장)."""
    for size in range(max_size, min_size - 1, -A4_FONT_STEP):
        font = load_font(kind, size)
        measure = _Canvas(A4_STYLE, max_height=None)
        draw(measure, letter, font)
        if measure.y + 24 * A4_STYLE.unit <= A4_USABLE_HEIGHT:
            return font
    return load_font(kind, min_size)


def render_text_letter(letter: PrintableLetter, layout: PrintLayout = DEFAULT_PRINT_LAYOUT) -> Image.Image:
    if layout == "a4":
        font = _fit_font("body", A4_BODY_MAX_SIZE, A4_BODY_MIN_SIZE, _draw_text_letter, letter)
        return _render(A4_STYLE, _draw_text_letter, letter, font)
    return _render(RECEIPT_STYLE, _draw_text_letter, letter, load_font("body", BODY_FONT_SIZE))


def render_quick_reply(letter: PrintableLetter, layout: PrintLayout = DEFAULT_PRINT_LAYOUT) -> Image.Image:
    if layout == "a4":
        font = _fit_font("display", A4_QUICK_MAX_SIZE, A4_QUICK_MIN_SIZE, _draw_quick_reply, letter)
        return _render(A4_STYLE, _draw_quick_reply, letter, font)
    return _render(RECEIPT_STYLE, _draw_quick_reply, letter, load_font("display", QUICK_REPLY_FONT_SIZE))


def render_letter(letter: PrintableLetter, layout: PrintLayout = DEFAULT_PRINT_LAYOUT) -> Image.Image:
    """편지 종류에 맞는 흑백(1bit) 이미지를 만든다. receipt는 384px 폭, a4는 2480px 폭(A4 300dpi)."""
    if layout not in PRINT_LAYOUTS:
        raise ValueError(f"unknown print layout: {layout}")
    if letter.type == "quick":
        return render_quick_reply(letter, layout)
    return render_text_letter(letter, layout)
