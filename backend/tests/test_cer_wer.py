import pytest

from app.eval.metrics.cer_wer import (
    cer,
    char_errors,
    corpus_cer,
    corpus_wer,
    edit_distance,
    normalize,
    wer,
)


@pytest.mark.parametrize(
    ("ref", "hyp", "expected"),
    [
        ("", "", 0),
        ("abc", "", 3),
        ("", "abc", 3),
        ("kitten", "sitting", 3),
        ("flaw", "lawn", 2),
        ("abc", "abc", 0),
    ],
)
def test_edit_distance_known_values(ref: str, hyp: str, expected: int) -> None:
    assert edit_distance(ref, hyp) == expected
    assert edit_distance(hyp, ref) == expected


def test_edit_distance_on_word_lists() -> None:
    assert edit_distance(["total", "9.00"], ["total", "9.80"]) == 1


def test_normalize_collapses_whitespace_and_newlines() -> None:
    assert normalize("  TOKO\n\nMAJU\t JAYA ") == "TOKO MAJU JAYA"
    assert normalize("Total", ignore_case=True) == "total"


def test_cer_identical_is_zero() -> None:
    assert cer("TOTAL 9.00", "TOTAL 9.00") == 0.0


def test_cer_hand_computed() -> None:
    # "TOTAL 9.00" (10 chars) vs "TOTAI 9.0": 1 substitution + 1 deletion
    assert cer("TOTAL 9.00", "TOTAI 9.0") == pytest.approx(2 / 10)


def test_cer_ignores_line_breaks_but_not_case_by_default() -> None:
    assert cer("SHOP\nA", "SHOP A") == 0.0
    assert cer("SHOP", "shop") == 1.0
    assert cer("SHOP", "shop", ignore_case=True) == 0.0


def test_cer_can_exceed_one() -> None:
    assert cer("a", "xyz") == 3.0


def test_empty_reference() -> None:
    assert cer("", "") == 0.0
    assert cer("", "noise") == 1.0
    assert wer("  ", "") == 0.0


def test_wer_hand_computed() -> None:
    # 4 reference words, 1 substitution
    assert wer("NASI GORENG 1 15.00", "NASI GOREN 1 15.00") == pytest.approx(1 / 4)


def test_corpus_rates_weight_by_reference_length() -> None:
    pairs = [("abcdefghij", "abcdefghij"), ("ab", "xx")]  # 0/10 and 2/2
    assert corpus_cer(pairs) == pytest.approx(2 / 12)
    # mean of per-doc rates would be 0.5; corpus rate is lower
    assert corpus_cer(pairs) < (cer(*pairs[0]) + cer(*pairs[1])) / 2
    assert corpus_wer([("a b", "a c"), ("d", "d")]) == pytest.approx(1 / 3)


def test_corpus_empty_input() -> None:
    assert corpus_cer([]) == 0.0


def test_char_errors_exposes_counts() -> None:
    counts = char_errors("abc", "abd")
    assert (counts.edits, counts.ref_len) == (1, 3)


def test_nfkc_normalizes_full_width_characters() -> None:
    assert normalize("（867388-U）") == "(867388-U)"
    assert cer("(JM0352019-K)", "（JM0352019-K）") == 0.0


def test_order_free_ignores_reading_order() -> None:
    ref = "QTY TOTAL\nNASI 7.10"
    hyp = "NASI 7.10\nQTY TOTAL"
    assert cer(ref, hyp) > 0.5
    assert cer(ref, hyp, order_free=True) == 0.0


def test_order_free_still_counts_recognition_errors() -> None:
    assert cer("B A", "A C", order_free=True) == pytest.approx(1 / 3)  # "A B" vs "A C"


def test_order_free_corpus_and_case() -> None:
    pairs = [("Total 9.00\nShop", "SHOP TOTAL 9.00")]
    assert corpus_cer(pairs, ignore_case=True, order_free=True) == 0.0
