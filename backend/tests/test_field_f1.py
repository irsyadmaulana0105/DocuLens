import pytest

from app.eval.metrics.field_f1 import FieldCount, match_key, score_field, total_count


@pytest.mark.parametrize(
    ("field", "a", "b"),
    [
        ("document_date", "2018-03-05", "05 MAR 2018"),
        ("document_date", "2018-03-14", "14-03-18"),
        ("total", "8.20", "$8.20"),
        ("total", "37.10", "RM 37.10"),
        ("vendor_name", "MR. D.I.Y. (M) SDN BHD", "mr. d.i.y. (m)  sdn bhd"),
        ("vendor_name", "SOONHUAT SDN BHD", "SOON HUAT SDN BHD"),  # spacing ignored
    ],
)
def test_equivalent_values_match(field: str, a: str, b: str) -> None:
    assert match_key(field, a) == match_key(field, b)


def test_different_values_do_not_match() -> None:
    assert match_key("total", "8.20") != match_key("total", "8.02")
    assert match_key("vendor_name", "MR. D.I.Y.") != match_key("vendor_name", "MR D I Y")


def test_unparseable_falls_back_to_text_and_blank_is_none() -> None:
    assert match_key("document_date", "N/A") == "n/a"
    assert match_key("total", "  ") is None
    assert match_key("total", None) is None


def test_score_field_cases() -> None:
    assert score_field("total", "8.20", "$8.20") == FieldCount(tp=1, exact=1, n=1)
    assert score_field("total", "9.00", "$8.20") == FieldCount(fp=1, fn=1, n=1)
    assert score_field("total", "9.00", None) == FieldCount(fp=1, n=1)
    assert score_field("total", None, "$8.20") == FieldCount(fn=1, n=1)
    assert score_field("total", None, None) == FieldCount(exact=1, n=1)


def test_aggregate_metrics() -> None:
    count = total_count(
        [
            score_field("total", "1.00", "1.00"),  # TP
            score_field("total", "1.00", "2.00"),  # FP + FN
            score_field("total", None, "3.00"),  # FN
            score_field("total", None, None),  # exact, nothing else
        ]
    )
    assert (count.tp, count.fp, count.fn, count.exact, count.n) == (1, 1, 2, 2, 4)
    assert count.precision == 0.5
    assert count.recall == pytest.approx(1 / 3)
    assert count.f1 == pytest.approx(0.4)
    assert count.exact_match == 0.5


def test_empty_count_is_zero() -> None:
    empty = FieldCount()
    assert (empty.precision, empty.recall, empty.f1, empty.exact_match) == (0, 0, 0, 0)
