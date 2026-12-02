# Decision Log (ADR ringan)

Catat setiap keputusan teknis penting di sini. Format: **Konteks → Keputusan → Konsekuensi**. Jangan hapus keputusan lama; beri status `Superseded` bila diganti.

---

## ADR-001 — pgvector alih-alih database vektor terpisah
- **Status:** Accepted
- **Konteks:** Skala data portofolio kecil; ingin infrastruktur minimal dan filter metadata (vendor, tanggal) bersamaan dengan pencarian vektor.
- **Keputusan:** Pakai PostgreSQL + pgvector. Qdrant ditunda.
- **Konsekuensi:** Satu database untuk semuanya, lebih mudah di-deploy. Bila skala/fitur butuh, migrasi ke Qdrant dapat dilakukan lewat lapisan `rag/retrieval`.

## ADR-002 — Mulai tanpa Redis
- **Status:** Accepted
- **Konteks:** Pemrosesan asinkron dibutuhkan, tetapi beban rendah.
- **Keputusan:** Worker membaca tabel `jobs` di PostgreSQL (atau `BackgroundTasks` di awal).
- **Konsekuensi:** Lebih sedikit komponen. Redis/RQ ditambah bila perlu retry dan antrean lanjutan.

## ADR-003 — Fokus satu jenis dokumen di MVP
- **Status:** Accepted
- **Konteks:** Scope terlalu lebar menghambat penyelesaian.
- **Keputusan:** MVP hanya receipt/invoice; PO dan lainnya masuk backlog.
- **Konsekuensi:** Evaluasi lebih bersih dan proyek lebih mungkin selesai.

## ADR-004 — OCR + LLM sebagai baseline, model lain sebagai pembanding
- **Status:** Accepted (pembanding diubah oleh ADR-007)
- **Konteks:** OCR+LLM tercepat dibangun; model layout-aware memberi bahan perbandingan riset.
- **Keputusan:** Bangun OCR+LLM dulu, bandingkan metode lain di M5 bila waktu cukup. (Pembanding aktual: VLM lokal, lihat ADR-007.)
- **Konsekuensi:** Angka baseline cepat tersedia.

## ADR-005 — Ollama sebagai LLM utama lewat interface `LLMClient`
- **Status:** Accepted
- **Konteks:** Tidak ada akses ke API berbayar; data dokumen sebaiknya tetap lokal.
- **Keputusan:** Pakai Ollama (`hermes3:latest` untuk ekstraksi dan RAG, `bge-m3` untuk embedding). Semua panggilan lewat interface `LLMClient` agar provider dapat diganti.
- **Konsekuensi:** Gratis dan privat; kualitas JSON model kecil kurang konsisten, sehingga wajib memakai structured output, validasi Pydantic, dan retry. Nama model persis dicantumkan di README untuk reproduktibilitas.

## ADR-006 — Target latensi disesuaikan dengan pengukuran lokal
- **Status:** Accepted
- **Konteks:** Pengukuran `hermes3:latest` di laptop pengembangan: saat hangat prompt eval ±221 tok/s, generate ±12,7 tok/s, load ±5 detik; cold start pertama jauh lebih lambat (load ±34 detik, prompt eval ±6 tok/s).
- **Keputusan:** NFR-01 menjadi "ukur dan laporkan"; target sementara p95 < 60 detik per receipt (field MVP).
- **Konsekuensi:** Output dijaga ringkas (tahap generate adalah bottleneck), hasil LLM di-cache per (dokumen, model, versi prompt), `OLLAMA_KEEP_ALIVE` diaktifkan, pemrosesan tetap asinkron, evaluasi awal memakai subset dev.

## ADR-007 — VLM lokal sebagai pembanding E2, bukan jalur utama
- **Status:** Accepted
- **Konteks:** Melatih LayoutLMv3/Donut kurang realistis di laptop; `qwen2.5vl:7b` sudah tersedia. UI review membutuhkan bounding box dan skor OCR, yang tidak diberikan VLM secara andal.
- **Keputusan:** Pipeline utama tetap OCR + LLM. `qwen2.5vl:7b` (gambar → JSON langsung) dipakai sebagai pembanding di E2. LayoutLMv3/Donut pindah ke backlog.
- **Konsekuensi:** Perbandingan metode tetap ada tanpa mengorbankan fitur review dan confidence.

## ADR-008 — `currency` tidak dihitung di field F1 untuk SROIE
- **Status:** Accepted
- **Konteks:** SROIE berisi receipt Malaysia (MYR) dan hanya memberi label `company`, `date`, `address`, `total`; tidak ada label currency. Schema ekstraksi memakai default `IDR` bila tidak ada petunjuk, sehingga membandingkannya dengan SROIE akan menghasilkan error palsu.
- **Keputusan:** `currency` tetap diekstrak sesuai schema (schema tidak berubah), tetapi dikecualikan dari field F1 dan exact match untuk SROIE. Field yang dinilai di SROIE: `vendor_name`, `document_date`, `total`.
- **Konsekuensi:** Angka F1 SROIE tidak mencerminkan akurasi currency; hal ini dicatat di bagian Keterbatasan. Akurasi currency diuji pada data sintetis Indonesia (E6) yang memiliki ground truth currency.

## ADR-009 — PaddleOCR di CPU dengan versi dipin
- **Status:** Accepted
- **Konteks:** VRAM laptop (RTX 3050 Ti, 4 GB) dipakai Ollama. `paddlepaddle` 3.3.0/3.3.1 punya bug oneDNN di CPU (`ConvertPirAttribute2RuntimeAttribute not support`, termasuk Windows 11) yang belum diperbaiki di rilis mana pun (Paddle issue #77340). Default model `paddleocr` 3.7 berganti ke PP-OCRv6.
- **Keputusan:** PaddleOCR berjalan di `device="cpu"` dengan `paddlepaddle==3.2.2` + `paddleocr>=3.7,<3.8` (teruji: 3.2.2 + 3.7.0 jalan di Windows 11, Python 3.11). Model eksplisit `PP-OCRv5_mobile_det` / `PP-OCRv5_mobile_rec`; modul orientasi dokumen, unwarping, dan orientasi baris dimatikan. Sisi terpanjang input deteksi dibatasi 1280 px (`text_det_limit_type="max"`): pada scan besar (±2500×3500) terjadi kegagalan sporadis `RuntimeError: Unknown exception` di tahap deteksi (1 dari 50 dokumen dev); uji 12 dokumen menunjukkan CER tidak berubah (0,201 → 0,200). Runner E1 me-retry OCR sekali dan mencatat jumlah retry serta dokumen yang tetap gagal. Nama engine + model + batas dicatat di `OcrResult.engine`.
- **Konsekuensi:** Instalasi dapat direproduksi dan aman dari bug oneDNN, tetapi tertinggal dari rilis terbaru; tinjau ulang setelah patch Paddle rilis. Uji awal: ±4–6 detik per receipt di CPU (Tesseract ±0,85 detik). Model diganti ke PP-OCRv6 medium oleh ADR-011.

## ADR-010 — Teks baris SROIE diambil dari anotasi box asli (zip docTR)
- **Status:** Accepted
- **Konteks:** Kolom `words` di mirror HF `jsdnrs/ICDAR2019-SROIE` terpotong di koma pertama: 0 dari 52.912 baris mengandung koma, padahal 938/987 alamat di `entities` mengandung koma (contoh `X51006913024`: "12, JALAN TAMPOI 7/4,KAWASAN PERINDUSTRIAN" tersisa "12"). Format box asli SROIE adalah `x1,y1,…,x4,y4,teks` dengan teks yang boleh berisi koma; dugaan kuat mirror memakai parser naif. Ground truth OCR untuk E1 jadi tidak valid (CER terlalu tinggi). Sumber resmi ICDAR RRC mewajibkan registrasi; zip SROIE dari docTR (Mindee) tersedia publik dengan sha256 di kode sumber docTR.
- **Keputusan:** Teks baris dan bbox diambil dari zip docTR (`annotations/<key>.txt`), di-parse dengan `split(",", 8)`; sha256 diverifikasi saat unduh. Gambar dan `entities` tetap dari mirror. Dokumen tanpa anotasi box dikecualikan dan dicatat di manifest.
- **Konsekuensi:** Verifikasi silang: bbox identik untuk 986 dokumen; teks mirror = bagian teks docTR sebelum koma pertama (kecuali spasi akhir di 3 dokumen test), jadi anotasinya sama, hanya tidak terpotong. Split test efektif 360 (`X51006619570` tidak ada di zip docTR). Satu file test (`X51006619503`) bukan UTF-8 dan dibaca sebagai latin-1 (ada 2 byte rusak di satu baris). Hasil E1 sebelum perubahan ini tidak dipakai. Lisensi kedua sumber tidak otoritatif; ketentuan ICDAR RRC tetap harus dicek sebelum publikasi.

## ADR-011 — Model default PaddleOCR: PP-OCRv6 medium
- **Status:** Accepted (memperbarui pilihan model di ADR-009; versi paket dan batas 1280 tetap)
- **Konteks:** Pada E1 awal, PP-OCRv5 mobile sering menggabungkan kata (BoW recall 0,62; nama toko utuh hanya di 26/50 dokumen). Sweep 5 konfigurasi pada 50 dokumen dev (CPU i7-12700H, `paddlepaddle==3.2.2`, `paddleocr` 3.7.0):

  | Konfigurasi | CER | WER | BoW F1 | p50 (s) |
  |---|---|---|---|---|
  | v5 mobile, 1280 | 0,130 | 0,438 | 0,686 | 3 |
  | v5 mobile, 2560 | 0,131 | 0,448 | 0,676 | 2 |
  | v5 server, 1280 | 0,129 | 0,489 | 0,642 | 87 |
  | v5 server, 2560 | 0,132 | 0,499 | 0,634 | 501 |
  | **v6 medium, 1280** | **0,097** | **0,201** | **0,904** | 27 |

- **Keputusan:** Default `PaddleOcrEngine` = `PP-OCRv6_medium_det` / `PP-OCRv6_medium_rec`, batas deteksi 1280. PP-OCRv5 mobile tetap tersedia sebagai opsi cepat (`FAST_*`, engine `paddleocr-fast` di runner E1).
- **Konsekuensi:** Akurasi naik jelas (nama toko utuh 46/50, tanggal 49/50). Biaya: ±25 detik per struk di CPU (±9× v5 mobile), RAM puncak ±0,9 GB, model ±134 MB. OCR harus berjalan di worker background (M2), bukan dalam request. Konfigurasi dipilih dari subset dev yang sama, jadi angka akhir harus dikonfirmasi di split test. Di server produksi dengan volume besar perlu GPU atau beberapa worker.

## Template

```
## ADR-XXX — Judul
- Status: Proposed | Accepted | Superseded by ADR-YYY
- Konteks:
- Keputusan:
- Konsekuensi:
```
