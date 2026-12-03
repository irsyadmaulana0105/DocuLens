# Catatan Progres

Log singkat per sesi kerja: apa yang selesai, hasil evaluasi, dan langkah berikutnya. Detail keputusan ada di [decisions](decisions.md); angka lengkap di `eval/reports/`.

## 2026-12-03 — M1: engine OCR diganti ke PP-OCRv6 medium

### Status M1 (DoD tercapai)

| Item roadmap M1 | Status |
|---|---|
| Loader SROIE + konversi ke format internal | Selesai |
| Modul OCR dengan interface yang dapat diganti (PaddleOCR + Tesseract) | Selesai |
| Skrip evaluasi OCR (CER/WER, BoW F1) + laporan E1 | Selesai; bagian "Analisis error" belum diisi |
| Extractor LLM → JSON tervalidasi Pydantic | Selesai; diuji dengan `hermes3` pada 3 struk |
| Validator + confidence awal | Selesai (bobot belum dikalibrasi, E3) |
| Evaluasi field F1 (E2) | Selesai: micro F1 0,846 (dev) |

### Evaluasi: sweep konfigurasi PaddleOCR (50 struk dev, CPU i7-12700H)

| Konfigurasi | CER ↓ | WER ↓ | BoW F1 ↑ | Nama toko utuh | Tanggal utuh | Total utuh | p50 / p95 (s) |
|---|---|---|---|---|---|---|---|
| v5 mobile, 1280 (lama) | 0,130 | 0,438 | 0,686 | 26/50 | 42/50 | 50/50 | 3 / 7 |
| v5 mobile, 2560 | 0,131 | 0,448 | 0,676 | 24/50 | 41/50 | 49/50 | 2 / 5 |
| v5 server, 1280 | 0,129 | 0,489 | 0,642 | 13/50 | 45/50 | 49/50 | 87 / 188 |
| v5 server, 2560 | 0,132 | 0,499 | 0,634 | 15/50 | 46/50 | 49/50 | 501 / 950 |
| **v6 medium, 1280 (baru)** | **0,097** | **0,201** | **0,904** | **46/50** | **49/50** | **50/50** | 27 / 46 |
| Tesseract 5.4 (pembanding) | 0,195 | 0,408 | 0,718 | 33/50 | 34/50 | 39/50 | 0,6 / 2 |

"Utuh" = nilai ground truth muncul persis (tanpa beda huruf besar/kecil) di teks OCR.

**Temuan**
- v6 medium jauh lebih akurat: masalah utama v5 (kata tergabung, misalnya tanggal menempel dengan jam) hampir hilang.
- Detection side lebih besar (2560) dan model server v5 tidak membantu, malah lebih lambat.
- Biaya v6: ±25 detik per struk di CPU (±9× v5), RAM puncak ±0,9 GB, model ±134 MB. Cocok untuk worker background, tidak untuk request langsung.

**Keputusan:** default `PaddleOcrEngine` = PP-OCRv6 medium; v5 mobile tetap tersedia sebagai opsi cepat (ADR-011, commit `49eaa1f`).

**Catatan kejujuran:** konfigurasi dipilih dari subset dev yang sama dengan yang diukur, jadi angka di atas cenderung optimis. Konfirmasi di split test (360 struk, ±3 jam di CPU) sebelum dicantumkan di README.

**E1 dijalankan ulang** dengan runner resmi (laporan `eval/reports/e1_ocr_dev.md`): angka v6 sama dengan sweep (CER 0,097, WER 0,201, BoW F1 0,904), 0 retry, 0 gagal. Latensi p50 31 s / p95 52 s, sedikit lebih lambat dari sweep karena CPU dipakai proses lain saat itu.

### Uji coba ekstraksi LLM (`hermes3`, 3 struk dev, OCR v6)

| Struk | Nama toko | Tanggal | Total | Latensi LLM |
|---|---|---|---|---|
| X51005433492 | benar | benar (`05 Mar 2018`, disalin persis dari OCR) | benar | 65 s (cold start) |
| X00016469672 | benar | benar | benar | 25 s |
| X51005361946 | benar | benar | benar | 28 s |

- Ollama menerima schema JSON bertingkat; semua respons valid pada percobaan pertama; setiap nilai menunjuk baris OCR yang benar.
- Masalah yang ditemukan (bahan validator):
  - `tax` kadang disalin bersama labelnya (`GST @6%: $0.46`), perlu parsing angka.
  - `invoice_number` salah ambil kode produk (`1018-4 4S`) pada struk tanpa nomor invoice yang jelas, perlu confidence rendah.
  - Untuk field kosong model mengisi `lines=[0]`, sehingga tercatat sebagai "baris di luar dokumen". Tidak berbahaya, tapi membuat log ramai.
- Total waktu per struk saat ini: ±30 s OCR + ±25 s LLM.

### Langkah berikutnya
1. Isi "Analisis error" laporan E1 dengan hasil v6.
2. ~~Uji coba ekstraksi LLM dengan `hermes3` pada 3 struk dev.~~ Selesai.
3. ~~Validator + confidence awal.~~ Selesai, lihat bagian di bawah.
4. ~~Evaluasi field F1 (E2)~~ Selesai, lihat bagian di bawah.
5. Konfirmasi E1 di split test (dijalankan semalam).

## 2026-12-03 — M1: validator + confidence awal

**Yang dibuat** (`backend/app/pipeline/`):
- `normalize.py`: tanggal → ISO (`05 MAR 2018`, `14-03-18 21:49`, `11/01/2019`, nama bulan Inggris/Indonesia), angka → desimal (`GST @6%: $0.46` → `0.46`, `Rp 125.000` → `125000.00`), mata uang → ISO 4217 (`$` dianggap ambigu → default IDR dan dicatat).
- `validate.py`: aturan `required_present`, `date_valid`, `amount_positive`, `total_equals_subtotal_plus_tax` (toleransi 0,05; subtotal yang sudah termasuk pajak dianggap lolos), `value_in_ocr_text`. Catatan normalisasi (`date_format_assumed`, `currency_default`) dan `amount_parseable` ikut dicatat. `total_equals_items_sum` belum karena line items belum diekstrak (ADR-006).
- `score.py`: confidence = rata-rata skor OCR token sumber × 0,5 per aturan gagal; 0 bila nilai tidak ada di teks OCR; 0,5 untuk nilai default/tanpa sumber; kosong (None) untuk field opsional yang memang tidak ada. Bobot belum dikalibrasi (E3).
- Field kosong yang dikutip model sebagai baris `[0]` kini diabaikan tanpa peringatan.
- 147 test lulus (45 test baru).

**Uji pada 3 struk dev** (OCR v6 + `hermes3`, output LLM dari cache):
- Semua nilai nama toko, tanggal, total benar dengan confidence 0,93–1,0.
- **Halusinasi tertangkap:** struk X00016469672 tidak mencantumkan mata uang, tetapi model mengisi `MYR` dari pengetahuannya sendiri; `value_in_ocr_text` gagal → confidence 0, akan ditandai untuk review.
- **Belum tertangkap:** `invoice_number` = kode produk (`1018-4 4S`) tetap confidence 0,99 karena teksnya memang ada di OCR. Aturan saat ini tidak bisa menilai apakah nilai itu jenis field yang benar; kandidat perbaikan: kata kunci label di dekatnya (`INVOICE`, `NO`, `RECEIPT`) atau konsistensi 2× run, dievaluasi di E3.
- Batas: skor OCR PaddleOCR hampir selalu >0,9, jadi confidence saat ini terutama ditentukan oleh aturan validasi; kalibrasi E3 diperlukan sebelum dipakai sebagai ambang auto-approve.

## 2026-12-03 — M1: evaluasi field F1 (E2), DoD M1 tercapai

Laporan: `eval/reports/e2_extraction_dev.md`. OCR PP-OCRv6 medium (cache E1) + `hermes3`, 50 struk dev, 0 gagal.

| Field | F1 | Exact match |
|---|---|---|
| vendor_name | 0,700 | 0,700 |
| document_date | 0,990 | 0,980 |
| total | 0,848 | 0,840 |
| **micro** | **0,846** | 0,840 |

Latensi LLM p50 25,6 s / p95 30,0 s; ±921 token input, ±220 output per struk.

**Temuan utama**
- 10 dari 15 kesalahan nama toko: nomor registrasi perusahaan ikut tersalin (`AEON CO. (M) BHD (126926-H)`). Sistematis, mudah diperbaiki di prompt/normalisasi.
- 5 kali uang tunai yang dibayar diambil sebagai total (berbahaya untuk kasus nota lapangan); validator menangkap 3.
- 2 kasus pembulatan total (GT SROIE kadang sebelum pembulatan).
- Confidence: rata-rata 0,97 untuk field benar vs 0,79 untuk salah; banyak nilai salah tetap >0,98. Belum layak untuk auto-approve.

**DoD M1:** satu perintah per eksperimen menghasilkan CER/WER (E1) dan F1 (E2) di dev set, angka tercatat di `eval/reports/`.

**Usulan berikutnya** (perlu persetujuan): perbaiki prompt (`extract-v2`: buang nomor registrasi, bedakan total vs tunai/kembalian) dan ukur ulang di dev; lalu tutup M1 dengan PR ke `main` sebelum mulai M2.

## 2026-12-03 — Prompt `extract-v2`

| Field | F1 v1 | F1 v2 |
|---|---|---|
| vendor_name | 0,700 | 0,760 |
| document_date | 0,990 | 0,990 |
| total | 0,848 | 0,940 |
| **micro** | **0,846** | **0,896** |

- Semua 5 kasus "uang tunai dianggap total" hilang.
- Nomor registrasi di nama toko baru hilang di 6 dari 13 kasus: model tidak konsisten mengikuti instruksi.
- 3 regresi: nama orang di baris pertama dipilih sebagai toko, satu nama terpotong berlebihan, satu total sebelum pembulatan.
- Usulan (perlu persetujuan karena mengubah aturan normalisasi di extraction-schema): buang pola nomor registrasi seperti `(519537-X)` di akhir nama toko secara deterministik.

## 2026-12-03 — Viewer demo + perbaikan kotak sumber

**Viewer demo** (prototipe tampilan review M3, hanya baca, lokal): `python scriptsuild_demo_viewer.py` → `eval/outputs/demo/index.html` (tidak di-commit karena memuat gambar dataset). Gambar struk + sorotan kotak sumber per field, confidence, hasil validasi, ground truth SROIE.

**Perbaikan kotak sumber** (`score.locate_value`): LLM sering mengutip baris label (`Total Sales :`) bukan baris angka (`327.00`). Sumber kini dipindah ke baris OCR yang berisi nilai, terdekat secara vertikal dengan baris yang dikutip; confidence juga memakai skor baris itu. Sumber multi-baris turun dari 41 ke 14 dari 304 field.

**Keputusan (sementara, di viewer; pindah ke tahap Route di M2):** mata uang yang diisi default tetap confidence 0,5 dan ditandai, tetapi tidak memaksa review.

**Temuan penting, simulasi auto-approve** (ambang 0,85, dev set): 41 dari 50 struk lolos otomatis, tetapi **11 di antaranya masih punya field salah** (10 nama toko, terutama nomor registrasi; 1 total pembulatan). Dari 9 struk yang masuk review, 4 punya field salah. Artinya confidence saat ini belum layak untuk auto-approve; perlu (1) pembersihan nomor registrasi dan (2) kalibrasi E3 sebelum ambang dipakai.

## 2026-12-03 — Pembersihan nomor registrasi (disetujui)

Aturan normalisasi baru di `docs/extraction-schema.md`: nomor registrasi perusahaan dalam kurung (≥5 digit, mis. `(519537-X)`) dibuang dari `vendor_name` di kode (bukan prompt), dicatat sebagai `name_cleaned`.

| | v1 | v2 | v2 + pembersihan |
|---|---|---|---|
| vendor_name F1 | 0,700 | 0,760 | **0,880** |
| micro F1 | 0,846 | 0,896 | **0,936** |

Auto-approve (simulasi, ambang 0,85): struk lolos tapi salah turun dari 11 ke 6 dari 41 (1 di antaranya GT salah ketik). Sisa kesalahan: pembulatan total (3), nama toko yang butuh penilaian manusia (4), salah baca OCR (1), tanggal kosong (1).

## Cara memakai (keadaan saat ini, tanpa UI)

**Lihat hasil secara visual:** `python scriptsuild_demo_viewer.py`, lalu buka `eval\outputs\demo\index.html` di browser.

**Cara termudah: menu interaktif**

```powershell
powershell -ExecutionPolicy Bypass -File scripts\doculens.ps1
```

Menu: (1) OCR satu gambar (path boleh di-drag ke terminal, pilih engine), (2) jalankan E1, (3) test + lint, (4) buka catatan ini. Variabel lingkungan diatur otomatis.

**Manual**, persiapan di PowerShell dari folder repo:

```powershell
backend\.venv\Scripts\Activate.ps1
$env:TESSERACT_CMD = "C:\Program Files\Tesseract-OCR\tesseract.exe"
$env:PYTHONPATH = "backend"
```

**OCR satu gambar** (foto nota asli jangan disimpan di repo; cukup berikan path-nya):

```powershell
python scripts\ocr_image.py C:\path\ke\nota.jpg                    # v6 medium, akurat
python scripts\ocr_image.py C:\path\ke\nota.jpg --engine paddleocr-fast
python scripts\ocr_image.py C:\path\ke\nota.jpg --text-only        # teks saja
```

Output per baris: skor keyakinan OCR (0–1), kotak posisi `(x1, y1, x2, y2)`, teks.

**Eksperimen E1** (perbandingan engine; hasil OCR di-cache):

```powershell
python eval\run_e1_ocr.py --subset data\processed\sroie_dev
python eval\run_e1_ocr.py --subset data\processed\sroie_dev --engines paddleocr-fast tesseract
python eval\run_e1_ocr.py --subset data\processed\sroie_dev --limit 5
```

Engine: `paddleocr` (v6), `paddleocr-fast` (v5 mobile), `tesseract`. CER/WER: makin kecil makin baik. BoW F1: makin besar makin baik. p50/p95: detik per struk (umumnya / terlambat).

**Test & lint:**

```powershell
cd backend
python -m pytest -q
ruff check .
```
