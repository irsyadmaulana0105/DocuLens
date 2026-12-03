# Catatan Progres

Log singkat per sesi kerja: apa yang selesai, hasil evaluasi, dan langkah berikutnya. Detail keputusan ada di [decisions](decisions.md); angka lengkap di `eval/reports/`.

## 2026-12-03 — M1: engine OCR diganti ke PP-OCRv6 medium

### Status M1 (±65%)

| Item roadmap M1 | Status |
|---|---|
| Loader SROIE + konversi ke format internal | Selesai |
| Modul OCR dengan interface yang dapat diganti (PaddleOCR + Tesseract) | Selesai |
| Skrip evaluasi OCR (CER/WER, BoW F1) + laporan E1 | Selesai; bagian "Analisis error" belum diisi |
| Extractor LLM → JSON tervalidasi Pydantic | Kode + test ada; belum diuji dengan Ollama (`hermes3`) sungguhan |
| Validator + confidence awal | Belum |
| Evaluasi field F1 (E2) | Belum |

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
3. Validator + confidence awal (normalisasi tanggal/angka, cek subtotal + pajak = total).
4. Evaluasi field F1 (E2) → DoD M1 tercapai.
5. Konfirmasi E1 di split test (dijalankan semalam).

## Cara memakai (keadaan saat ini, tanpa UI)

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
