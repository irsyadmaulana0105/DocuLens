import pytest
from pydantic import ValidationError

from app.schemas.ocr import OcrPage, OcrResult, OcrToken


def tok(id_: int, text: str, score: float | None = 0.9) -> OcrToken:
    return OcrToken(id=id_, text=text, bbox=(0, 0, 10, 10), score=score)


def test_valid_result_and_full_text_order() -> None:
    result = OcrResult(
        engine="test",
        pages=[
            OcrPage(page_number=2, tokens=[tok(0, "TOTAL 9.00")]),
            OcrPage(page_number=1, width=400, height=800, tokens=[tok(0, "TOKO"), tok(1, "A")]),
        ],
    )
    assert result.full_text() == "TOKO\nA\n\nTOTAL 9.00"


def test_score_optional_for_ground_truth() -> None:
    assert tok(0, "x", score=None).score is None


def test_bbox_accepts_list_input() -> None:
    token = OcrToken.model_validate({"id": 0, "text": "x", "bbox": [94, 40, 316, 79]})
    assert token.bbox == (94, 40, 316, 79)


@pytest.mark.parametrize("bbox", [(10, 0, 5, 10), (0, 10, 10, 5)])
def test_reversed_bbox_rejected(bbox: tuple[int, int, int, int]) -> None:
    with pytest.raises(ValidationError):
        OcrToken(id=0, text="x", bbox=bbox)


@pytest.mark.parametrize("bbox", [(0, 0, 10), (0, 0, 10, 10, 10)])
def test_bbox_wrong_length_rejected(bbox: tuple[int, ...]) -> None:
    with pytest.raises(ValidationError):
        OcrToken(id=0, text="x", bbox=bbox)  # type: ignore[arg-type]


@pytest.mark.parametrize("score", [-0.1, 1.01])
def test_score_out_of_range_rejected(score: float) -> None:
    with pytest.raises(ValidationError):
        tok(0, "x", score=score)


def test_duplicate_token_ids_rejected() -> None:
    with pytest.raises(ValidationError):
        OcrPage(page_number=1, tokens=[tok(0, "a"), tok(0, "b")])


def test_duplicate_page_numbers_rejected() -> None:
    with pytest.raises(ValidationError):
        OcrResult(engine="test", pages=[OcrPage(page_number=1), OcrPage(page_number=1)])


def test_page_number_starts_at_one() -> None:
    with pytest.raises(ValidationError):
        OcrPage(page_number=0)


def test_empty_result_has_empty_text() -> None:
    assert OcrResult(engine="test").full_text() == ""
