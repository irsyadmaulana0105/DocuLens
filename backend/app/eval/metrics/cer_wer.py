"""Character / word error rate for OCR evaluation (experiment E1).

CER = (substitutions + deletions + insertions) / len(reference), on characters.
WER = the same on whitespace-separated words.

Both texts are normalized first: Unicode NFKC (e.g. full-width "（" -> "("), all whitespace
(including newlines) collapsed to one space and stripped; optionally case-folded.

Reading order is not normalized by default, so an engine that reads columns in a different
order than the reference is penalized. With `order_free=True` the words of both texts are
sorted before comparing; this companion metric separates recognition errors from reading-
order differences. Words (not lines) are sorted because engines tokenize differently
(Tesseract: words, PaddleOCR and SROIE: lines).

For reporting, prefer the corpus-level variants (total edits / total reference length),
which weight long receipts more than averaging per-document rates does.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

_WHITESPACE = re.compile(r"\s+")


def normalize(text: str, ignore_case: bool = False, order_free: bool = False) -> str:
    text = _WHITESPACE.sub(" ", unicodedata.normalize("NFKC", text)).strip()
    if ignore_case:
        text = text.casefold()
    if order_free:
        text = " ".join(sorted(text.split()))
    return text


def edit_distance(ref: Sequence[object], hyp: Sequence[object]) -> int:
    """Levenshtein distance with unit costs, O(len(ref) * len(hyp)) time, O(len(hyp)) memory."""
    if len(ref) < len(hyp):
        ref, hyp = hyp, ref  # distance is symmetric; keep the inner row short
    previous = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, start=1):
        current = [i]
        for j, h in enumerate(hyp, start=1):
            current.append(
                min(
                    previous[j] + 1,  # deletion
                    current[j - 1] + 1,  # insertion
                    previous[j - 1] + (r != h),  # substitution / match
                )
            )
        previous = current
    return previous[-1]


@dataclass(frozen=True)
class ErrorCount:
    edits: int
    ref_len: int

    @property
    def rate(self) -> float:
        """Edits / reference length. Empty reference: 0.0 if no edits, else 1.0."""
        if self.ref_len == 0:
            return 0.0 if self.edits == 0 else 1.0
        return self.edits / self.ref_len


def char_errors(
    ref: str, hyp: str, ignore_case: bool = False, order_free: bool = False
) -> ErrorCount:
    r, h = normalize(ref, ignore_case, order_free), normalize(hyp, ignore_case, order_free)
    return ErrorCount(edit_distance(r, h), len(r))


def word_errors(ref: str, hyp: str, ignore_case: bool = False) -> ErrorCount:
    r = normalize(ref, ignore_case).split()
    h = normalize(hyp, ignore_case).split()
    return ErrorCount(edit_distance(r, h), len(r))


def cer(ref: str, hyp: str, ignore_case: bool = False, order_free: bool = False) -> float:
    return char_errors(ref, hyp, ignore_case, order_free).rate


def wer(ref: str, hyp: str, ignore_case: bool = False) -> float:
    return word_errors(ref, hyp, ignore_case).rate


def _corpus_rate(counts: Iterable[ErrorCount]) -> float:
    edits = ref_len = 0
    for c in counts:
        edits += c.edits
        ref_len += c.ref_len
    return ErrorCount(edits, ref_len).rate


def corpus_cer(
    pairs: Iterable[tuple[str, str]], ignore_case: bool = False, order_free: bool = False
) -> float:
    return _corpus_rate(char_errors(r, h, ignore_case, order_free) for r, h in pairs)


def corpus_wer(pairs: Iterable[tuple[str, str]], ignore_case: bool = False) -> float:
    return _corpus_rate(word_errors(r, h, ignore_case) for r, h in pairs)
