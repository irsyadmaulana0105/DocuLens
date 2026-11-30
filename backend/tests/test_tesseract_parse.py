import pytest

from app.pipeline.ocr.tesseract import parse_image_to_data


def tess_dict(rows: list[tuple[int, str, int, int, int, int, float]]) -> dict[str, list]:
    keys = ("level", "text", "left", "top", "width", "height", "conf")
    return {k: [row[i] for row in rows] for i, k in enumerate(keys)}


def test_keeps_only_non_blank_words_and_renumbers() -> None:
    data = tess_dict(
        [
            (1, "", 0, 0, 400, 800, -1),  # page
            (4, "", 10, 10, 200, 20, -1),  # line
            (5, "TOTAL", 10, 10, 60, 20, 96.5),
            (5, "  ", 75, 10, 5, 20, 95),  # blank word
            (5, "9.00", 80, 10, 40, 20, 88),
        ]
    )
    page = parse_image_to_data(data, width=400, height=800)
    assert (page.page_number, page.width, page.height) == (1, 400, 800)
    assert [(t.id, t.text, t.bbox) for t in page.tokens] == [
        (0, "TOTAL", (10, 10, 70, 30)),
        (1, "9.00", (80, 10, 120, 30)),
    ]
    assert page.tokens[0].score == pytest.approx(0.965)
    assert page.text() == "TOTAL\n9.00"


def test_negative_confidence_becomes_none() -> None:
    page = parse_image_to_data(tess_dict([(5, "x", 0, 0, 1, 1, -1)]))
    assert page.tokens[0].score is None


def test_accepts_string_values_from_older_pytesseract() -> None:
    data = {
        "level": ["5"],
        "text": ["SHOP"],
        "left": ["1"],
        "top": ["2"],
        "width": ["3"],
        "height": ["4"],
        "conf": ["90"],
    }
    token = parse_image_to_data(data).tokens[0]
    assert token.bbox == (1, 2, 4, 6)
    assert token.score == pytest.approx(0.9)


def test_empty_output() -> None:
    assert parse_image_to_data(tess_dict([])).tokens == []
