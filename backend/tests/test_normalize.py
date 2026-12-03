from datetime import date
from decimal import Decimal

import pytest

from app.pipeline.normalize import (
    clean_text,
    clean_vendor_name,
    parse_amount,
    parse_currency,
    parse_date,
)


@pytest.mark.parametrize(
    ("raw", "expected", "ambiguous"),
    [
        ("05 MAR 2018", date(2018, 3, 5), False),
        ("05MAR2018", date(2018, 3, 5), False),
        ("14-03-18 21:49 SH03", date(2018, 3, 14), False),  # time and codes after the date
        ("11/01/2019", date(2019, 1, 11), True),  # dd/mm assumed
        ("2018-03-05", date(2018, 3, 5), False),
        ("Mar 5, 2018", date(2018, 3, 5), False),
        ("17 Agustus 2025", date(2025, 8, 17), False),
        ("05/05/2020", date(2020, 5, 5), False),  # same day and month: not ambiguous
    ],
)
def test_parse_date(raw: str, expected: date, ambiguous: bool) -> None:
    parsed = parse_date(raw)
    assert parsed is not None
    assert (parsed.value, parsed.ambiguous) == (expected, ambiguous)


@pytest.mark.parametrize("raw", [None, "", "no date here", "31/02/2020", "05 FOO 2018"])
def test_parse_date_rejects(raw: str | None) -> None:
    assert parse_date(raw) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("RM 37.10", "37.10"),
        ("GST @6%: $0.46", "0.46"),  # label and rate dropped, last number kept
        ("Rp 125.000", "125000.00"),  # Indonesian thousands separator
        ("1.250.000", "1250000.00"),
        ("1,234.50", "1234.50"),
        ("1.234,50", "1234.50"),
        ("8,5", "8.50"),
        ("327", "327.00"),
    ],
)
def test_parse_amount(raw: str, expected: str) -> None:
    assert parse_amount(raw) == Decimal(expected)


@pytest.mark.parametrize("raw", [None, "", "TOTAL"])
def test_parse_amount_rejects(raw: str | None) -> None:
    assert parse_amount(raw) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("RM", "MYR"), ("rp", "IDR"), ("Rp.", "IDR"), (" MYR ", "MYR"), ("$", None), (None, None)],
)
def test_parse_currency(raw: str | None, expected: str | None) -> None:
    assert parse_currency(raw) == expected


def test_clean_text() -> None:
    assert clean_text("  TOKO   MAJU\n JAYA ") == "TOKO MAJU JAYA"
    assert clean_text("   ") is None
    assert clean_text(None) is None


@pytest.mark.parametrize(
    ("raw", "expected", "removed"),
    [
        ("99 SPEED MART S/B (519537-X)", "99 SPEED MART S/B", True),
        ("GARDENIA BAKERIES (KL) SDN BHD (139386 X)", "GARDENIA BAKERIES (KL) SDN BHD", True),
        ("SOON HUAT (JM0352019-K)", "SOON HUAT", True),
        ("myNEWS RETAIL SB(306295-X) FKA BISON", "myNEWS RETAIL SB FKA BISON", True),
        ("MR. D.I.Y. (M) SDN BHD", "MR. D.I.Y. (M) SDN BHD", False),
        ("PASAR RAYA (SEMENYIH) SDN BHD", "PASAR RAYA (SEMENYIH) SDN BHD", False),
        ("TOKO 123 (1234)", "TOKO 123 (1234)", False),  # under 5 digits: kept
        ("(519537-X)", "(519537-X)", False),  # nothing left: keep the original
        (None, None, False),
    ],
)
def test_clean_vendor_name(raw: str | None, expected: str | None, removed: bool) -> None:
    assert clean_vendor_name(raw) == (expected, removed)
