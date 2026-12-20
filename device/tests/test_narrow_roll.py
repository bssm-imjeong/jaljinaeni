"""57mm(시연용)·37mm(체험용) 감열 롤: 글자가 롤 자리 안에만 찍히는지"""

import json

import pytest
from PIL import Image, ImageOps

from agent.printer import A4_DPI, letter_to_narrow_roll_pages, narrow_roll_center_mm, save_letter_pdf
from agent.printer_setup import load_print_paper


def _printed_range_mm(page: Image.Image) -> tuple[float, float]:
    left, _, right, _ = ImageOps.invert(page).getbbox()
    return left / A4_DPI * 25.4, right / A4_DPI * 25.4


@pytest.mark.parametrize("width_mm", [57.0, 37.0])
def test_letter_stays_inside_the_roll(width_mm):
    black_letter = Image.new("1", (384, 600), 0)

    (page,) = letter_to_narrow_roll_pages(black_letter, 105.0, width_mm)

    left, right = _printed_range_mm(page)
    assert left == pytest.approx(105 - width_mm / 2 + 2, abs=0.3)
    assert right == pytest.approx(105 + width_mm / 2 - 2, abs=0.3)


def test_long_letter_is_split_without_losing_lines():
    pages = letter_to_narrow_roll_pages(Image.new("L", (384, 20000), 0), 105.0, 57.0)

    assert len(pages) > 1
    assert len({page.height for page in pages}) == 1


def test_37mm_uses_less_paper_than_57mm(tmp_path):
    letter = Image.new("1", (384, 600), 0)

    _, media_57 = save_letter_pdf(letter, tmp_path / "57.pdf", "narrow57")
    _, media_37 = save_letter_pdf(letter, tmp_path / "37.pdf", "narrow37")

    def height(media):
        return int(media.removeprefix("media=Custom.210x").removesuffix("mm"))

    assert height(media_37) < height(media_57)


@pytest.mark.parametrize("value, expected", [("", 105), ("100", 100), ("abc", 105), ("5", 105), ("nan", 105)])
def test_center_setting_falls_back_when_unusable(monkeypatch, value, expected):
    monkeypatch.setenv("NARROW_ROLL_CENTER_MM", value)
    assert narrow_roll_center_mm(57.0) == expected


@pytest.mark.parametrize("saved, expected", [("narrow", "narrow57"), ("narrow37", "narrow37"), ("letter", None)])
def test_saved_paper(tmp_path, saved, expected):
    path = tmp_path / "print_layout.json"
    path.write_text(json.dumps({"layout": "receipt", "paper": saved}), encoding="utf-8")
    assert load_print_paper(path) == expected
