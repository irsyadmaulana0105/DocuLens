"""Parser for original SROIE box annotations (one text line per row).

Row format: `x1,y1,x2,y2,x3,y3,x4,y4,text` (four corners, clockwise from top-left). The text
itself may contain commas, so a row is split at most 8 times. The HF parquet mirror split
naively and lost everything after the first comma (ADR-010); we take text from these files.

Annotations are read from the docTR SROIE zips (`annotations/<key>.txt`), which carry the
same lines as the mirror but with complete text.
"""

from __future__ import annotations

import logging
import zipfile
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)

ANNOTATION_DIR = "annotations/"


@dataclass(frozen=True)
class BoxLine:
    bbox: tuple[int, int, int, int]  # axis-aligned (x1, y1, x2, y2) around the quadrilateral
    text: str


def parse_box_line(line: str) -> BoxLine | None:
    """Parse one annotation row; returns None for blank rows, raises on malformed ones."""
    line = line.rstrip("\r\n")
    if not line.strip():
        return None
    parts = line.split(",", 8)
    if len(parts) != 9:
        raise ValueError(f"expected 8 coordinates + text, got {len(parts)} fields: {line!r}")
    coords = [int(v) for v in parts[:8]]
    xs, ys = coords[0::2], coords[1::2]
    return BoxLine(bbox=(min(xs), min(ys), max(xs), max(ys)), text=parts[8])


def decode_annotation(raw: bytes, key: str) -> str:
    """UTF-8 first; a few original files are not valid UTF-8, those fall back to latin-1."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        log.warning("annotation not valid UTF-8, decoding as latin-1: document_id=%s", key)
        return raw.decode("latin-1")


def parse_annotation(text: str, key: str) -> list[BoxLine]:
    lines = []
    for number, row in enumerate(text.splitlines(), start=1):
        try:
            parsed = parse_box_line(row)
        except ValueError as exc:
            raise ValueError(f"document_id={key} line {number}: {exc}") from exc
        if parsed is not None:
            lines.append(parsed)
    return lines


def load_box_annotations(zip_paths: list[Path]) -> dict[str, list[BoxLine]]:
    """All `annotations/<key>.txt` files from the given zips, keyed by document key."""
    annotations: dict[str, list[BoxLine]] = {}
    for zip_path in zip_paths:
        with zipfile.ZipFile(zip_path) as zf:
            for name in zf.namelist():
                if not (name.startswith(ANNOTATION_DIR) and name.endswith(".txt")):
                    continue
                key = name[len(ANNOTATION_DIR) : -len(".txt")]
                if key in annotations:
                    raise ValueError(f"duplicate annotation for document_id={key} in {zip_path}")
                annotations[key] = parse_annotation(decode_annotation(zf.read(name), key), key)
    return annotations
