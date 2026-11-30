import zipfile
from pathlib import Path

import pytest

from app.datasets.sroie_boxes import (
    BoxLine,
    decode_annotation,
    load_box_annotations,
    parse_annotation,
    parse_box_line,
)


def test_text_with_commas_is_kept_whole() -> None:
    line = "72,1649,1666,1649,1666,1716,72,1716,12, JALAN TAMPOI 7/4,KAWASAN PERINDUSTRIAN\n"
    assert parse_box_line(line) == BoxLine(
        bbox=(72, 1649, 1666, 1716), text="12, JALAN TAMPOI 7/4,KAWASAN PERINDUSTRIAN"
    )


def test_quadrilateral_becomes_enclosing_box() -> None:
    parsed = parse_box_line("10,5,50,7,49,20,9,18,TOTAL")
    assert parsed is not None
    assert parsed.bbox == (9, 5, 50, 20)


def test_empty_text_allowed() -> None:
    parsed = parse_box_line("1,1,2,1,2,2,1,2,")
    assert parsed is not None and parsed.text == ""


@pytest.mark.parametrize("line", ["", "   ", "\r\n"])
def test_blank_rows_skipped(line: str) -> None:
    assert parse_box_line(line) is None


@pytest.mark.parametrize("line", ["1,2,3,TOTAL", "a,1,2,1,2,2,1,2,X"])
def test_malformed_rows_raise(line: str) -> None:
    with pytest.raises(ValueError):
        parse_box_line(line)


def test_parse_annotation_reports_document_and_line() -> None:
    with pytest.raises(ValueError, match="document_id=K1 line 2"):
        parse_annotation("1,1,2,1,2,2,1,2,A\nbroken", "K1")


def test_decode_falls_back_to_latin1() -> None:
    assert decode_annotation("CAFÉ".encode("latin-1"), "K") == "CAFÉ"
    assert decode_annotation("CAFÉ".encode(), "K") == "CAFÉ"


def make_zip(path: Path, files: dict[str, str]) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return path


def test_load_box_annotations_from_zips(tmp_path: Path) -> None:
    a = make_zip(
        tmp_path / "train.zip",
        {
            "annotations/X1.txt": "1,1,9,1,9,5,1,5,SHOP, A\r\n\r\n2,6,9,6,9,9,2,9,TOTAL\r\n",
            "images/X1.jpg": "img",
        },
    )
    b = make_zip(tmp_path / "test.zip", {"annotations/X2.txt": "0,0,1,0,1,1,0,1,B\n"})
    result = load_box_annotations([a, b])
    assert sorted(result) == ["X1", "X2"]
    assert [line.text for line in result["X1"]] == ["SHOP, A", "TOTAL"]


def test_duplicate_keys_across_zips_raise(tmp_path: Path) -> None:
    a = make_zip(tmp_path / "a.zip", {"annotations/X1.txt": "0,0,1,0,1,1,0,1,A\n"})
    b = make_zip(tmp_path / "b.zip", {"annotations/X1.txt": "0,0,1,0,1,1,0,1,A\n"})
    with pytest.raises(ValueError, match="duplicate"):
        load_box_annotations([a, b])
