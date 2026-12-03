# E1 — OCR: Tesseract vs PaddleOCR (subset dev)

> Bagian Setup dan Hasil dibuat otomatis oleh `eval/run_e1_ocr.py`.

## Setup
- Data: `data/processed/sroie_dev` (n=50, split train, seed 42)
- Git commit: `0534592`
- Waktu run: 2026-12-03T07:22:02
- Perangkat: Intel64 Family 6 Model 154 Stepping 3, GenuineIntel, Windows 10, Python 3.11.9
- Ground truth: teks baris dari anotasi box asli SROIE (ADR-010).
- Metrik utama: CER corpus-level, case-insensitive; Unicode NFKC + whitespace dinormalisasi.
- BoW P/R/F1: kata dibandingkan sebagai multiset (tanpa urutan) untuk memisahkan efek urutan baca dari salah baca; kata tergabung tetap dihitung salah.
- CER case-sensitive hanya disimpan di run JSON (GT SROIE seluruhnya huruf kapital).
- Latensi per gambar diukur setelah warm-up (inisialisasi engine dicatat terpisah).
- OCR yang gagal di-retry sekali; dokumen yang tetap gagal tidak ikut CER (kolom `gagal`).

## Hasil

| Engine | n | CER (ci) | WER (ci) | BoW P | BoW R | BoW F1 | p50 (s) | p95 (s) | init (s) | retry | gagal |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `paddleocr-3.7.0-PP-OCRv6_medium_det-PP-OCRv6_medium_rec-max1280` | 50 | 0.097 | 0.201 | 0.923 | 0.885 | 0.904 | 30.94 | 51.66 | 5.7 | 0 | 0 |
| `paddleocr-3.7.0-PP-OCRv5_mobile_det-PP-OCRv5_mobile_rec-max1280` | 50 | 0.130 | 0.438 | 0.771 | 0.618 | 0.686 | 2.54 | 6.14 | 0.7 | 0 | 0 |
| `tesseract-5.4.0.20240606` | 50 | 0.195 | 0.408 | 0.720 | 0.715 | 0.718 | 0.61 | 2.05 | 0.0 | 0 | 0 |

## Analisis error

_Belum diisi (minimal 5 contoh kegagalan, lihat docs/evaluation-plan.md §6)._

## Kesimpulan dan keterbatasan

_Belum diisi._
