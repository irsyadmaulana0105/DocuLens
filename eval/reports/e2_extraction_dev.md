# E2 — Ekstraksi field: OCR + LLM (subset dev)

> Bagian Setup dan Hasil dibuat otomatis oleh `eval/run_e2_extraction.py`.

## Setup
- Data: `data/processed/sroie_dev` (n=50, split train, seed 42)
- Git commit: `3e51ce9`
- Waktu run: 2026-12-03T09:09:28
- Perangkat: Intel64 Family 6 Model 154 Stepping 3, GenuineIntel, Windows 10, Python 3.11.9
- OCR: `paddleocr-3.7.0-PP-OCRv6_medium_det-PP-OCRv6_medium_rec-max1280` (hasil cache E1)
- LLM: `hermes3:latest`, prompt `extract-v1`, temperature 0, seed 42
- Field dinilai: `vendor_name`↔`company`, `document_date`↔`date`, `total`↔`total` (currency dikecualikan, ADR-008).
- Normalisasi sebelum dibandingkan: tanggal → ISO, angka → desimal 2 digit, teks → NFKC + huruf kecil + tanpa spasi.
- Nilai salah dihitung sebagai FP sekaligus FN. Exact match = proporsi dokumen dengan nilai sama (keduanya kosong dihitung sama).

## Hasil

| Field | n | Precision | Recall | F1 | Exact match |
|---|---|---|---|---|---|
| `vendor_name` | 50 | 0.700 | 0.700 | 0.700 | 0.700 |
| `document_date` | 50 | 1.000 | 0.980 | 0.990 | 0.980 |
| `total` | 50 | 0.857 | 0.840 | 0.848 | 0.840 |
| `micro (semua field)` | 150 | 0.851 | 0.840 | 0.846 | 0.840 |

- Ekstraksi gagal: 0 (tidak ada)
- Latensi LLM per dokumen: p50 25.6 s, p95 30.0 s
- Token rata-rata: input 921, output 220
- Confidence rata-rata (belum dikalibrasi): field benar 0.971, field salah 0.787

## Analisis error

24 dari 150 nilai field salah (15 `vendor_name`, 1 `document_date`, 8 `total`). Kategori:

| Kategori | Jumlah | Contoh | Tertangkap validator? |
|---|---|---|---|
| Nomor registrasi perusahaan ikut tersalin | 10 | `AEON CO. (M) BHD (126926-H)` vs GT `AEON CO. (M) BHD` (X51005605286) | Tidak (confidence 0,98–0,99) |
| Uang tunai yang dibayar diambil sebagai total | 5 | `50.00` vs GT `29.80` (X51005719864); `53.00` vs `52.40`, baris berikutnya `CASH` (X51008123604) | Sebagian: 3 dari 5 gagal `total_equals_subtotal_plus_tax` (confidence ±0,5) |
| Total setelah pembulatan vs sebelum pembulatan | 2 | `4.30` vs GT `4.25` (X51006008074); `1.80` vs `1.75` (X51006414680) | Sebagian: 1 dari 2 |
| Field kosong padahal ada di dokumen | 2 | `total` kosong (X51005442327); tanggal tidak terbaca (X51005577192) | Ya (confidence 0) |
| Nama dagang vs nama badan hukum | 2 | `Chili's Grill & Bar KLCC` vs GT `T.A.S LEISURE SDN BHD` (X51005663280); `TONYMOLY SHOP (95874)` vs `TONYMOLY VIVA CITY` | Tidak |
| Salah baca OCR | 1 | `LIVE9 PHARHACY` vs `OLIVE9 PHARMACY` (X51006329399) | Tidak |
| Ground truth SROIE salah ketik | 1 | GT `TAII ORING`, prediksi `TAILORING` benar (X51006350763) | – |
| Lain-lain (vendor, tidak tercakup di atas) | 1 | `MYNEWS RETAIL SB(306295-X) FKA BISON STORES SB` vs `MYNEWS RETAIL SB` | Tidak |

Catatan:
- Kesalahan terbesar (`vendor_name`) bersifat sistematis dan mudah diperbaiki di prompt atau normalisasi (buang nomor registrasi dalam kurung). Tanpa kategori ini, `vendor_name` exact match akan ±0,90.
- Pembulatan total: SROIE kadang memberi label total sebelum pembulatan 0,05 (konvensi Malaysia); prediksi model tidak sepenuhnya salah. Perlu aturan prompt yang jelas ("total yang harus dibayar setelah pembulatan" vs "sebelum") sesuai kebutuhan pengguna; untuk SROIE harus mengikuti GT.
- Uang tunai diambil sebagai total (5 dari 8 kesalahan total) adalah kesalahan nyata yang berbahaya untuk kasus pengguna (nota lapangan); validator sudah menangkap sebagian lewat cek subtotal + pajak.

## Kesimpulan dan keterbatasan

- Baseline OCR (PP-OCRv6 medium) + `hermes3` mencapai **micro F1 0,846** pada 50 struk dev; tanggal hampir sempurna (F1 0,99), total 0,85, nama toko 0,70.
- Confidence awal sudah memisahkan benar/salah secara kasar (rata-rata 0,97 vs 0,79), tetapi banyak nilai salah tetap ber-confidence >0,98 karena teksnya memang ada di OCR. Belum layak untuk auto-approve; kalibrasi di E3.
- Keterbatasan: subset dev kecil (50) dan dipakai juga untuk memilih konfigurasi OCR; angka akhir harus dari split test setelah prompt dibekukan. Hanya 3 field SROIE yang dinilai; `invoice_number`, `subtotal`, `tax`, `currency` tidak punya ground truth di SROIE (ADR-008). Pembanding `qwen2.5vl` ditunda ke M5.
