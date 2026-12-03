# E2 — Ekstraksi field: OCR + LLM (subset dev)

> Bagian Setup dan Hasil dibuat otomatis oleh `eval/run_e2_extraction.py`.

## Setup
- Data: `data/processed/sroie_dev` (n=50, split train, seed 42)
- Git commit: `331d738`
- Waktu run: 2026-12-03T11:49:29
- Perangkat: Intel64 Family 6 Model 154 Stepping 3, GenuineIntel, Windows 10, Python 3.11.9
- OCR: `paddleocr-3.7.0-PP-OCRv6_medium_det-PP-OCRv6_medium_rec-max1280` (hasil cache E1)
- LLM: `hermes3:latest`, prompt `extract-v2`, temperature 0, seed 42
- Field dinilai: `vendor_name`↔`company`, `document_date`↔`date`, `total`↔`total` (currency dikecualikan, ADR-008).
- Normalisasi sebelum dibandingkan: tanggal → ISO, angka → desimal 2 digit, teks → NFKC + huruf kecil + tanpa spasi.
- Nilai salah dihitung sebagai FP sekaligus FN. Exact match = proporsi dokumen dengan nilai sama (keduanya kosong dihitung sama).

## Hasil

| Field | n | Precision | Recall | F1 | Exact match |
|---|---|---|---|---|---|
| `vendor_name` | 50 | 0.880 | 0.880 | 0.880 | 0.880 |
| `document_date` | 50 | 1.000 | 0.980 | 0.990 | 0.980 |
| `total` | 50 | 0.940 | 0.940 | 0.940 | 0.940 |
| `micro (semua field)` | 150 | 0.940 | 0.933 | 0.936 | 0.933 |

- Ekstraksi gagal: 0 (tidak ada)
- Latensi LLM per dokumen (dari cache run sebelumnya): p50 26.3 s, p95 33.5 s
- Token rata-rata: input 1024, output 217
- Confidence rata-rata (belum dikalibrasi): field benar 0.972, field salah 0.798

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
## Perbandingan versi

| Field | `extract-v1` | `extract-v2` | v2 + pembersihan no. registrasi |
|---|---|---|---|
| `vendor_name` | 0,700 | 0,760 | **0,880** |
| `document_date` | 0,990 | 0,990 | 0,990 |
| `total` | 0,848 | 0,940 | 0,940 |
| **micro** | **0,846** | **0,896** | **0,936** |

- `extract-v2` (prompt): nama toko tanpa nomor registrasi, total bukan uang tunai/kembalian, `invoice_number` hanya bila berlabel. Menghapus kelima kasus uang tunai sebagai total, tetapi model hanya membuang nomor registrasi di 6 dari 13 kasus, dan muncul 3 regresi.
- Pembersihan deterministik (normalisasi `vendor_name`, lihat `docs/extraction-schema.md`): nomor registrasi dalam kurung (≥5 digit) dibuang di kode, dicatat sebagai `name_cleaned`. Tanpa panggilan LLM baru.
- Prompt dan aturan disetel memakai subset dev yang sama, jadi kenaikan ini optimis; angka akhir harus dari split test.

## Analisis error (versi terakhir)

10 dari 150 nilai field salah (6 `vendor_name`, 1 `document_date`, 3 `total`).

| Kategori | Jumlah | Contoh | Tertangkap validator? |
|---|---|---|---|
| Pembulatan total (sebelum vs sesudah) | 3 | `4.30` vs GT `4.25` (X51006008074); `102.39` vs GT `102.40` (X51005663280); `1.80` vs `1.75` (X51006414680) | 2 dari 3 (`total_equals_subtotal_plus_tax`) |
| Baris yang bukan nama toko dipilih | 1 | `tan chay yee`, nama dicetak besar di atas nama toko (X00016469672) | Tidak |
| Nama terpotong berlebihan (regresi v2) | 1 | `PASAR RAYA MEGA MAJU` vs `... (SEMENYIH) SDN BHD` (X51008164525) | Tidak |
| Nama lama/alias ikut tersalin | 1 | `myNEWS RETAIL SB FKA BISON STORES SB` vs `MYNEWS RETAIL SB` (X51007419197) | Tidak |
| Nama dagang vs nama di GT | 1 | `TONYMOLY SHOP` vs GT `TONYMOLY VIVA CITY` (X51006311767) | Tidak |
| Salah baca OCR | 1 | `LIVE9 PHARHACY` vs `OLIVE9 PHARMACY` (X51006329399) | Tidak |
| Ground truth SROIE salah ketik | 1 | GT `TAII ORING`, prediksi `TAILORING` benar (X51006350763) | – |
| Tanggal tidak diekstrak | 1 | X51005577192, GT `04/12/2017` | Ya (confidence 0) |

Simulasi auto-approve (ambang 0,85; mata uang default tidak memaksa review): 41 dari 50 struk lolos otomatis, **6 di antaranya masih punya field salah** (sebelum pembersihan: 11); satu dari 6 sebenarnya benar (GT salah ketik). Dari 9 struk yang masuk review, 4 punya field salah.

## Kesimpulan dan keterbatasan

- Baseline PP-OCRv6 medium + `hermes3` (`extract-v2`) + normalisasi: **micro F1 0,936** pada 50 struk dev (tanggal 0,99, total 0,94, nama toko 0,88).
- Kesalahan tersisa didominasi kasus yang memang butuh review manusia (nama dagang vs badan hukum, salah baca OCR) dan aturan bisnis yang belum diputuskan (total sebelum/sesudah pembulatan).
- Confidence belum menangkap kesalahan nama toko (tetap ±0,99). Auto-approve belum aman dipakai sebelum kalibrasi E3.
- Keterbatasan: subset dev kecil (50) dan dipakai untuk menyetel OCR, prompt, dan normalisasi; angka akhir harus dari split test setelah semuanya dibekukan. Hanya 3 field SROIE yang dinilai (ADR-008). Pembanding `qwen2.5vl` ditunda ke M5.
