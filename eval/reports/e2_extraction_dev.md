# E2 — Ekstraksi field: OCR + LLM (subset dev)

> Bagian Setup dan Hasil dibuat otomatis oleh `eval/run_e2_extraction.py`.

## Setup
- Data: `data/processed/sroie_dev` (n=50, split train, seed 42)
- Git commit: `c9da588`
- Waktu run: 2026-12-03T10:58:00
- Perangkat: Intel64 Family 6 Model 154 Stepping 3, GenuineIntel, Windows 10, Python 3.11.9
- OCR: `paddleocr-3.7.0-PP-OCRv6_medium_det-PP-OCRv6_medium_rec-max1280` (hasil cache E1)
- LLM: `hermes3:latest`, prompt `extract-v2`, temperature 0, seed 42
- Field dinilai: `vendor_name`↔`company`, `document_date`↔`date`, `total`↔`total` (currency dikecualikan, ADR-008).
- Normalisasi sebelum dibandingkan: tanggal → ISO, angka → desimal 2 digit, teks → NFKC + huruf kecil + tanpa spasi.
- Nilai salah dihitung sebagai FP sekaligus FN. Exact match = proporsi dokumen dengan nilai sama (keduanya kosong dihitung sama).

## Hasil

| Field | n | Precision | Recall | F1 | Exact match |
|---|---|---|---|---|---|
| `vendor_name` | 50 | 0.760 | 0.760 | 0.760 | 0.760 |
| `document_date` | 50 | 1.000 | 0.980 | 0.990 | 0.980 |
| `total` | 50 | 0.940 | 0.940 | 0.940 | 0.940 |
| `micro (semua field)` | 150 | 0.899 | 0.893 | 0.896 | 0.893 |

- Ekstraksi gagal: 0 (tidak ada)
- Latensi LLM per dokumen: p50 24.3 s, p95 30.9 s
- Token rata-rata: input 1024, output 217
- Confidence rata-rata (belum dikalibrasi): field benar 0.968, field salah 0.869

## Perbandingan versi prompt

| Field | F1 `extract-v1` | F1 `extract-v2` | Selisih |
|---|---|---|---|
| `vendor_name` | 0,700 | 0,760 | +0,060 |
| `document_date` | 0,990 | 0,990 | 0 |
| `total` | 0,848 | 0,940 | +0,092 |
| **micro** | **0,846** | **0,896** | **+0,050** |

Perubahan v2 (dari analisis error v1): nama toko tanpa nomor registrasi, total bukan uang tunai/kembalian, `invoice_number` hanya bila berlabel. Per field: 12 diperbaiki, 3 memburuk.

- Diperbaiki: 5/5 kasus uang tunai sebagai total; 1 total yang sebelumnya kosong; 6 nama toko tanpa nomor registrasi.
- Memburuk: `X00016469672` nama orang di baris pertama struk (`tan chay yee`) diambil sebagai nama toko; `X51008164525` `PASAR RAYA MEGA MAJU (SEMENYIH) SDN BHD` terpotong jadi `PASAR RAYA MEGA MAJU` (aturan "buang yang dalam kurung" diterapkan berlebihan); `X51005663280` total `102.39` (sebelum pembulatan) padahal GT `102.40`.
- Catatan: prompt disetel memakai subset dev yang sama, jadi kenaikan ini optimis; angka akhir harus dari split test.

## Analisis error (`extract-v2`)

16 dari 150 nilai field salah (12 `vendor_name`, 1 `document_date`, 3 `total`).

| Kategori | Jumlah | Contoh | Tertangkap validator? |
|---|---|---|---|
| Nomor registrasi masih tersalin (model tidak konsisten) | 7 | `99 SPEED MART S/B (519537-X)` vs `99 SPEED MART S/B` (X51005719883, X51006619696, X51008114260); `myNEWS RETAIL SB(306295-X) FKA BISON STORES SB` | Tidak (confidence ±0,99) |
| Pembulatan total (sebelum vs sesudah) | 3 | `4.30` vs GT `4.25` (X51006008074); `102.39` vs GT `102.40` (X51005663280) | 2 dari 3 (`total_equals_subtotal_plus_tax`) |
| Baris yang bukan nama toko dipilih | 1 | `tan chay yee` (nama orang di atas nama toko, X00016469672) | Tidak |
| Nama terpotong berlebihan | 1 | `PASAR RAYA MEGA MAJU` vs `... (SEMENYIH) SDN BHD` (X51008164525) | Tidak |
| Nama dagang vs nama badan hukum | 1 | `TONYMOLY SHOP (95874)` vs GT `TONYMOLY VIVA CITY` (X51006311767) | Tidak |
| Salah baca OCR | 1 | `LIVE9 PHARHACY` vs `OLIVE9 PHARMACY` (X51006329399) | Tidak |
| Ground truth SROIE salah ketik | 1 | GT `TAII ORING`, prediksi `TAILORING` benar (X51006350763) | – |
| Tanggal tidak diekstrak | 1 | X51005577192, GT `04/12/2017` | Ya (confidence 0) |

Catatan:
- Instruksi prompt saja tidak cukup untuk nomor registrasi: model menurutinya di 6 dari 13 kasus. Pembersihan deterministik (regex untuk pola seperti `(519537-X)` di akhir nama) akan lebih andal, tetapi itu mengubah aturan normalisasi teks di `docs/extraction-schema.md`, jadi perlu persetujuan.
- Kesalahan yang paling berbahaya untuk pengguna (uang tunai sebagai total) hilang di dev set.

## Kesimpulan dan keterbatasan

- Baseline PP-OCRv6 medium + `hermes3` dengan `extract-v2`: **micro F1 0,896** pada 50 struk dev (tanggal 0,99, total 0,94, nama toko 0,76).
- Hampir semua kesalahan nama toko bersifat format (nomor registrasi, nama badan hukum vs dagang), bukan salah baca.
- Confidence belum memisahkan kesalahan format nama toko (tetap ±0,99); validator efektif untuk angka (cek jumlah) dan field kosong. Kalibrasi di E3.
- Keterbatasan: subset dev kecil (50) dan dipakai untuk menyetel OCR dan prompt; angka akhir harus dari split test setelah prompt dibekukan. Hanya 3 field SROIE yang dinilai (ADR-008). Pembanding `qwen2.5vl` ditunda ke M5.
