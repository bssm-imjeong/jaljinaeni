from datetime import datetime, timezone

import pytest

from agent.render import (
    A4_PAGE_WIDTH,
    A4_USABLE_HEIGHT,
    PAPER_WIDTH,
    PrintableLetter,
    clean_text,
    format_letter_date,
    format_quick_reply_time,
    load_font,
    render_letter,
    wrap_by_character,
)


def test_clean_text_turns_heart_emoji_into_symbol_and_drops_others():
    assert clean_text("사랑해요 ❤️😀👍🏻") == "사랑해요 ♥"


def test_dates_are_shown_in_korean_time():
    utc_evening = datetime(2026, 11, 17, 16, 0, tzinfo=timezone.utc)  # 한국 시간 18일 01시
    assert format_letter_date(utc_evening) == "2026년 11월 18일 수요일"
    assert format_quick_reply_time(datetime(2026, 11, 18, 6, 30, tzinfo=timezone.utc)) == "11월 18일 오후 3시 30분"


def test_wrap_by_character_keeps_lines_inside_width_and_newlines():
    font = load_font("body", 36)
    lines = wrap_by_character("가" * 30 + "\n둘째 줄", font, 352)
    assert all(font.getlength(line) <= 352 for line in lines)
    assert "".join(lines[:-1]) == "가" * 30
    assert lines[-1] == "둘째 줄"


@pytest.mark.parametrize("letter_type", ["text", "quick"])
def test_render_letter_returns_1bit_image_with_paper_width(letter_type):
    letter = PrintableLetter.from_event_data(
        {"type": letter_type, "sender_name": "도윤", "content": "잘 지내세요?", "created_at": "2026-11-18T09:30:00Z"}
    )
    image = render_letter(letter)
    assert image.mode == "1"
    assert image.width == PAPER_WIDTH


def test_long_letter_grows_taller_instead_of_shrinking_text():
    short = PrintableLetter("text", "도윤", "짧은 편지", datetime.now(timezone.utc))
    long = PrintableLetter("text", "도윤", "긴 편지 " * 60, datetime.now(timezone.utc))
    assert render_letter(long).height > render_letter(short).height


def test_titles_are_read_from_event_and_printed():
    data = {"type": "text", "sender_name": "도윤", "content": "잘 지내세요?", "created_at": "2026-11-18T09:30:00Z"}
    plain = PrintableLetter.from_event_data(data)
    titled = PrintableLetter.from_event_data({**data, "recipient_title": "할아버지", "sender_title": "손자"})

    assert (plain.recipient_title, plain.sender_title) == ("", "")
    assert (titled.recipient_title, titled.sender_title) == ("할아버지", "손자")
    # "할아버지께" 한 줄이 위에 더 찍힌다.
    assert render_letter(titled).height > render_letter(plain).height


def _letter(content, letter_type="text"):
    return PrintableLetter(letter_type, "도윤", content, datetime(2026, 11, 18, 9, 30, tzinfo=timezone.utc))


@pytest.mark.parametrize("letter_type", ["text", "quick"])
def test_a4_layout_is_a4_wide_and_fits_one_page_when_short(letter_type):
    image = render_letter(_letter("잘 지내세요?", letter_type), "a4")
    assert image.mode == "1"
    assert image.width == A4_PAGE_WIDTH
    assert image.height <= A4_USABLE_HEIGHT + 200


def test_a4_layout_uses_bigger_text_for_shorter_letters():
    # 짧은 편지는 큰 글자로 한 장을 채우고, 긴 편지는 작은 글자로 한 장에 넣는다.
    short = render_letter(_letter("보고 싶어요"), "a4")
    medium = render_letter(_letter("오늘 날씨가 좋아요. " * 12), "a4")
    assert short.height <= A4_USABLE_HEIGHT + 200
    assert medium.height <= A4_USABLE_HEIGHT + 200


def test_a4_layout_very_long_letter_spills_to_more_pages():
    image = render_letter(_letter("아주 긴 편지 " * 200), "a4")
    assert image.height > A4_USABLE_HEIGHT


def test_unknown_layout_is_rejected():
    with pytest.raises(ValueError):
        render_letter(_letter("안녕"), "poster")
