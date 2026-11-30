import pytest

from app.eval.metrics.bag_of_words import BowCount, bow_count, corpus_bow


def test_reading_order_does_not_matter() -> None:
    c = bow_count("QTY TOTAL\nNASI 7.10", "NASI 7.10\nQTY TOTAL")
    assert (c.precision, c.recall, c.f1) == (1.0, 1.0, 1.0)


def test_merged_word_counts_as_wrong_once() -> None:
    c = bow_count("09/02/2018 12:53 CASH", "09/02/201812:53 CASH")
    assert (c.matched, c.ref_words, c.hyp_words) == (1, 3, 2)
    assert c.precision == pytest.approx(1 / 2)
    assert c.recall == pytest.approx(1 / 3)
    assert c.f1 == pytest.approx(0.4)


def test_duplicates_are_matched_as_multiset() -> None:
    c = bow_count("1 1 1 X", "1 X X")
    assert (c.matched, c.ref_words, c.hyp_words) == (2, 4, 3)


def test_case_and_unicode_normalization() -> None:
    assert bow_count("TOTAL （RM）", "total (RM)", ignore_case=True).f1 == 1.0
    assert bow_count("TOTAL", "total").f1 == 0.0


@pytest.mark.parametrize(
    ("count", "p", "r", "f1"),
    [
        (BowCount(0, 0, 0), 1.0, 1.0, 1.0),
        (BowCount(0, 3, 0), 1.0, 0.0, 0.0),
        (BowCount(0, 0, 2), 0.0, 1.0, 0.0),
    ],
)
def test_empty_edge_cases(count: BowCount, p: float, r: float, f1: float) -> None:
    assert (count.precision, count.recall, count.f1) == (p, r, f1)


def test_corpus_is_micro_averaged() -> None:
    c = corpus_bow([("A B C D", "A B C D"), ("E", "F")])
    assert (c.matched, c.ref_words, c.hyp_words) == (4, 5, 5)
    assert c.f1 == pytest.approx(0.8)
