"""Order-independent word metric for OCR evaluation (experiment E1).

Both texts are normalized like CER/WER (NFKC, whitespace, optional case-folding), split on
whitespace and compared as multisets: a word counts as matched as many times as it occurs in
both. Precision = matched / hypothesis words, recall = matched / reference words.

Reading order does not matter. A merged word (e.g. "201812:53" for "2018 12:53") still counts
as wrong, the same as in WER, but its cost is not amplified.
Corpus-level values are micro-averaged (counts summed over documents before dividing).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from app.eval.metrics.cer_wer import normalize


@dataclass(frozen=True)
class BowCount:
    matched: int
    ref_words: int
    hyp_words: int

    def __add__(self, other: BowCount) -> BowCount:
        return BowCount(
            self.matched + other.matched,
            self.ref_words + other.ref_words,
            self.hyp_words + other.hyp_words,
        )

    @property
    def precision(self) -> float:
        """Empty hypothesis: 1.0 (nothing predicted, so nothing wrong); F1 is still 0."""
        if self.hyp_words == 0:
            return 1.0
        return self.matched / self.hyp_words

    @property
    def recall(self) -> float:
        """Empty reference: 1.0 (nothing to find); F1 is still 0 if the hypothesis has words."""
        if self.ref_words == 0:
            return 1.0
        return self.matched / self.ref_words

    @property
    def f1(self) -> float:
        if self.ref_words == 0 and self.hyp_words == 0:
            return 1.0
        p, r = self.precision, self.recall
        return 0.0 if p + r == 0 else 2 * p * r / (p + r)


def bow_count(ref: str, hyp: str, ignore_case: bool = False) -> BowCount:
    r = Counter(normalize(ref, ignore_case).split())
    h = Counter(normalize(hyp, ignore_case).split())
    return BowCount(sum((r & h).values()), sum(r.values()), sum(h.values()))


def corpus_bow(pairs: Iterable[tuple[str, str]], ignore_case: bool = False) -> BowCount:
    total = BowCount(0, 0, 0)
    for ref, hyp in pairs:
        total += bow_count(ref, hyp, ignore_case)
    return total
