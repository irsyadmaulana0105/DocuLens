# E1 — OCR: Tesseract vs PaddleOCR (subset dev)

> Bagian Setup dan Hasil dibuat otomatis oleh `eval/run_e1_ocr.py`.

## Setup
- Data: `data/processed/sroie_dev` (n=50, split train, seed 42)
- Git commit: `d3da17c-dirty`
- Waktu run: 2026-11-30T13:02:04
- Perangkat: Intel64 Family 6 Model 154 Stepping 3, GenuineIntel, Windows 10, Python 3.11.9
- Metrik utama: CER corpus-level, case-insensitive; whitespace dinormalisasi.
- Latensi per gambar diukur setelah warm-up (inisialisasi engine dicatat terpisah).
- OCR yang gagal di-retry sekali; dokumen yang tetap gagal tidak ikut CER (kolom `gagal`).

## Hasil

| Engine | n | CER (ci) | CER (cs) | WER (ci) | p50 (s) | p95 (s) | init (s) | retry | gagal |
|---|---|---|---|---|---|---|---|---|---|
| `paddleocr-3.7.0-PP-OCRv5_mobile_det-PP-OCRv5_mobile_rec-max1280` | 50 | 0.204 | 0.405 | 0.488 | 2.54 | 6.14 | 3.8 | 0 | 0 |
| `tesseract-5.4.0.20240606` | 50 | 0.272 | 0.463 | 0.492 | 0.61 | 2.05 | 0.0 | 0 | 0 |

## Analisis error

_Belum diisi (minimal 5 contoh kegagalan, lihat docs/evaluation-plan.md §6)._

## Kesimpulan dan keterbatasan

_Belum diisi._
