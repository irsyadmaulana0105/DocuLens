import pytest

from app.pipeline.ocr.paddle import parse_prediction


def test_parses_lines_and_skips_blank_text() -> None:
    res = {
        "rec_texts": ["SOON HUAT", " ", "TOTAL 9.00"],
        "rec_scores": [0.968, 0.5, 1.0000001],
        "rec_boxes": [[27, 102, 420, 131], [0, 0, 1, 1], [10, 300, 200, 330]],
    }
    page = parse_prediction(res, width=463, height=1013)
    assert (page.width, page.height) == (463, 1013)
    assert [(t.id, t.text, t.bbox) for t in page.tokens] == [
        (0, "SOON HUAT", (27, 102, 420, 131)),
        (1, "TOTAL 9.00", (10, 300, 200, 330)),
    ]
    assert page.tokens[0].score == pytest.approx(0.968)
    assert page.tokens[1].score == 1.0  # float noise clamped into [0, 1]


def test_accepts_numpy_int16_boxes() -> None:
    np = pytest.importorskip("numpy")
    res = {
        "rec_texts": ["A"],
        "rec_scores": [np.float32(0.9)],
        "rec_boxes": np.array([[1, 2, 3, 4]], dtype=np.int16),
    }
    token = parse_prediction(res).tokens[0]
    assert token.bbox == (1, 2, 3, 4)
    assert all(type(v) is int for v in token.bbox)


def test_length_mismatch_raises() -> None:
    res = {"rec_texts": ["A", "B"], "rec_scores": [0.9], "rec_boxes": [[0, 0, 1, 1]]}
    with pytest.raises(ValueError, match="mismatch"):
        parse_prediction(res)


def test_empty_prediction() -> None:
    assert parse_prediction({"rec_texts": [], "rec_scores": [], "rec_boxes": []}).tokens == []
