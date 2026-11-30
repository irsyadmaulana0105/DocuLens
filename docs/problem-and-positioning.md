# Problem & Positioning

> Status: **draf**. Semua angka eksternal disertai sumber; sumber dari vendor/bank ditandai karena berpotensi bias. Paper 2026 di bawah adalah preprint arXiv (baru diverifikasi sampai abstrak).

## 1. Masalah

Admin keuangan di usaha kecil–menengah masih menyalin data dari nota, struk, dan invoice (sering diterima sebagai foto di chat) ke spreadsheet atau sistem akuntansi. Prosesnya lambat, berulang, dan salah ketik pada angka total atau tanggal langsung berdampak ke pembayaran dan laporan.

| Bukti | Angka | Sumber | Catatan |
|---|---|---|---|
| Biaya proses invoice (AP) | median ±US$6 per invoice (n=4.821 organisasi) | [APQC Open Standards Benchmarking](https://www.apqc.org/resources/benchmarking/open-standards-benchmarking/measures/total-cost-perform-process-process-19) | Benchmark global/AS; tahun pengukuran tidak tercantum di halaman publik |
| Biaya proses invoice (AP) | rata-rata US$9,40; best-in-class US$2,78 (2025) | Ardent Partners, *AP Metrics That Matter 2025*, dikutip [WEX](https://www.wexinc.com/resources/blog/what-does-it-cost-to-process-an-invoice-ap-benchmarks-every-finance-team-should-know/) | ⚠️ survei disponsori vendor; laporan primer belum dicek |
| Akurasi input manual | Pengecekan visual tidak jauh lebih akurat daripada input sekali; *double entry* paling akurat | Barchard & Pace (2011), *Computers in Human Behavior* 27(5), [doi:10.1016/j.chb.2011.04.004](https://doi.org/10.1016/j.chb.2011.04.004) | Eksperimen terkontrol, bukan data lapangan |
| Konteks Indonesia | "80% UMKM masih mencatat keuangan/stok secara manual" | OCBC *Business Fitness Index* 2023, dikutip [Fortune IDN](https://www.fortuneidn.com/finance/80-umkm-ri-masih-catat-keuangan-manual-pahami-fungsi-digitalisasi-00-ccw2k-3cjmgn) | ⚠️ survei bank; laporan primer belum ditemukan |

### Konteks nyata (pengalaman pengembang)

Proyek ini berangkat dari situasi kerja nyata: klien dan orang lapangan (mis. mandor) **tidak berinteraksi langsung**; dokumen dan angka berpindah lewat perantara. Celah ini membuka ruang untuk "permainan" data. Akibatnya mandor sering berada dalam tekanan: ia menerima komplain dari klien atau atasan karena data dianggap tidak cocok, padahal belum tentu kesalahan ada padanya, dan tidak ada cara cepat untuk membuktikan mana yang benar.

Yang dibutuhkan bukan sekadar input lebih cepat, tetapi **data yang dapat dibuktikan**: setiap nilai bisa ditelusuri ke dokumen sumbernya, diperiksa dengan aturan yang sama untuk semua pihak, dan setiap koreksi tercatat siapa yang melakukannya. Dengan begitu tidak ada pihak, termasuk mandor, yang dirugikan oleh data yang salah atau diubah diam-diam.

| Kebutuhan | Fitur DocuLens |
|---|---|
| Angka harus bisa ditunjukkan asalnya | Setiap field menyimpan sumber (halaman + bbox) dan disorot di gambar dokumen (FR-31) |
| Aturan cek yang sama untuk semua pihak | Validator: total = subtotal + pajak, total = jumlah item, nilai benar-benar ada di teks dokumen (`value_in_ocr_text`) (FR-23) |
| Tahu kapan data perlu dicek manusia | Confidence per field; yang ragu masuk `needs_review` (FR-24, FR-25) |
| Perubahan tidak bisa disembunyikan | Audit log append-only: siapa, kapan, nilai lama → baru (FR-33) |
| Jawaban pertanyaan bisa diverifikasi | RAG menjawab dengan sitasi ke dokumen, menolak bila tak ada bukti (FR-42, FR-43) |

**Bentuk bukti di lapangan** bukan hanya struk cetak, tetapi juga **nota tulisan tangan** dan **kesepakatan yang dibuat lewat chat** (harga, jumlah, pekerjaan). MVP DocuLens dimulai dari struk/invoice cetak karena tersedia dataset publik berlabel (SROIE, CORD) sehingga akurasi dan kalibrasi dapat diukur; nota tulisan tangan dan kesepakatan chat dicatat sebagai kebutuhan nyata tahap berikutnya (lihat [roadmap](roadmap.md) Backlog). Dokumen asli dari lapangan tidak pernah disimpan di repo (NFR-05).

_TODO (opsional): tambahkan 1–2 contoh kasus yang dianonimkan (jenis dokumen, kesalahan yang terjadi) dan, bila memungkinkan, wawancara singkat dengan pengguna lain._

**Urgensi.** Biaya per invoice di atas dikutip sebagai **motivasi**, bukan klaim penghematan DocuLens. Yang diukur proyek ini adalah beban review: berapa persen dokumen bisa disetujui otomatis pada tingkat akurasi tertentu (E4).

## 2. Target pengguna

- **Reviewer** (staf finance/admin): mengunggah, memeriksa field yang ditandai ragu, mengoreksi, menyetujui.
- **Admin**: mengelola pengguna dan memantau dashboard.
- **Viewer**: mencari dan bertanya atas dokumen terverifikasi.

Detail peran: [SRS §2.1](SRS.md).

## 3. Solusi yang sudah ada

| Produk | Confidence per field | Review manusia bawaan | Data ke cloud |
|---|---|---|---|
| AWS Textract AnalyzeExpense | Ya ([docs](https://docs.aws.amazon.com/textract/latest/dg/analyzing-document-expense.html)) | Tidak di API ini | Ya |
| Azure AI Document Intelligence (receipt) | belum dicek | Tidak | Ya ([docs](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/prebuilt/receipt)) |
| Google Document AI | belum dicek | Fitur HITL dihentikan 16-01-2025 ([deprecations](https://docs.cloud.google.com/document-ai/docs/deprecation)) | Ya |
| Mindee, Rossum, Nanonets | Ya (klaim vendor) | Ya (klaim vendor) | Ya |
| Mekari Expense (Indonesia) | tidak disebut | Alur approval klaim ([fitur](https://expense.mekari.com/en/feature/ocr), vendor) | Ya |
| invoice2data (open source) | Tidak | Tidak | Lokal; berbasis template ([repo](https://github.com/invoice-x/invoice2data)) |
| Unstract (open source + cloud) | Klaim routing berbasis confidence | Ya ([vendor](https://unstract.com/human-in-the-loop/)) | Opsional |

Ringkasnya: layanan komersial menyediakan ekstraksi + confidence, tetapi berbayar per halaman dan mengirim dokumen ke cloud; seberapa terkalibrasi confidence-nya jarang dipublikasikan. Solusi open source yang berjalan lokal umumnya berbasis template dan tidak menyertakan confidence per field.

## 4. Posisi terhadap penelitian

Riset 2026 sudah menunjukkan bahwa confidence bawaan LLM/VLM kurang dapat dipercaya untuk ekstraksi dokumen, dan bahwa sinyal gabungan jauh lebih baik:

- Kumar (2026), *Beyond Logprobs: A Multi-Signal Confidence Engine for LLM-Based Document Field Extraction*, [arXiv:2606.24420](https://arxiv.org/abs/2606.24420): logprob, verbalized confidence, dan self-consistency kurang memisahkan ekstraksi benar vs salah; sinyal gabungan mencapai ROC AUC 0,928 (DocILE) dan 0,858 zero-shot (CORD); rekalibrasi menurunkan ECE 89%.
- Jin et al. (2026), *Perception, Layout, and Validation: Calibrated Confidence for Reliable Straight-Through Processing of Financial Documents*, [arXiv:2609.20110](https://arxiv.org/abs/2609.20110): verbalized confidence VLM AUROC 0,54–0,74, skor terdekomposisi 0,90–0,99; 49–72% field dapat disetujui otomatis dengan error ≤ target.
- Roy et al. (2026), *ConfBench*, [arXiv:2608.01792](https://arxiv.org/abs/2608.01792): benchmark kalibrasi KIE termasuk metrik beban review.
- Dataset: SROIE ([Huang et al., 2019](https://arxiv.org/abs/2103.10213)) dan CORD (struk Indonesia, 1.000 sampel publik, CC BY 4.0, [repo](https://github.com/clovaai/cord)) mengevaluasi akurasi/F1, bukan beban review.

**Yang TIDAK diklaim proyek ini:** metode kalibrasi baru, atau "evaluasi pertama untuk dokumen Indonesia".

## 5. Kontribusi (skala portofolio)

1. **Replikasi kalibrasi multi-sinyal secara lokal (E3).** Menguji ulang temuan di atas (sinyal gabungan OCR + validasi + konsistensi lebih terkalibrasi daripada sinyal tunggal) dengan model 7–8B via Ollama di laptop, dilaporkan dengan ECE dan reliability diagram.
2. **Kurva trade-off operasional (E4).** % auto-approve vs akurasi auto-approve, threshold dibekukan di dev lalu diuji sekali di test: menerjemahkan F1 menjadi estimasi beban review.
3. **Pipeline sepenuhnya lokal tanpa API berbayar (E1, E2).** Tesseract vs PaddleOCR, OCR+LLM vs VLM lokal, dengan latensi p50/p95 dan spesifikasi perangkat keras.
4. **Uji generalisasi ke dokumen Indonesia (E6).** Struk Indonesia (CORD) dan invoice sintetis berbahasa Indonesia.
5. **Sistem end-to-end yang dapat diaudit.** Setiap nilai dapat ditelusuri ke sumbernya (highlight bbox), diperiksa dengan aturan yang sama, dan setiap koreksi tercatat di audit log append-only; RAG menjawab dengan sitasi. Tujuannya: data yang adil bagi semua pihak, bukan hanya input yang lebih cepat.

## 6. Skenario demo (3–5 menit, draf)

1. (30 dtk) Masalah: nota berpindah lewat perantara; saat angka dipersoalkan, tidak ada cara cepat membuktikan mana yang benar.
2. (60 dtk) Upload 3 nota: satu jelas, satu pudar, satu dengan total tidak cocok.
3. (60 dtk) Nota jelas → auto-approve. Nota bermasalah → `needs_review`; field ragu disorot di gambar, reviewer mengoreksi, audit log mencatat perubahan.
4. (45 dtk) Tanya: "Berapa total belanja di toko X bulan Maret?" → jawaban dengan sitasi ke nota; pertanyaan tanpa bukti ditolak.
5. (45 dtk) Angka: tabel E1–E4 dan kurva auto-approve vs akurasi; keterbatasan.

## 7. Belum terverifikasi

- Laporan primer OCBC 2023 dan Ardent Partners; tahun data APQC.
- Confidence per field di Azure dan Google Document AI.
- Isi lengkap paper 2026 (baru abstrak).
