# Business Notes — Versi Langganan (pasca-MVP)

> Catatan perencanaan, **bukan** keputusan teknis. MVP tetap mengikuti ADR-005 (LLM lokal, tanpa API berbayar). Harga diakses 2026-11-30 dan cepat berubah; cek ulang sebelum memutuskan.

## 1. Prinsip harga

Biaya AI per dokumen sangat kecil, jadi nilai yang dijual adalah **alur kerjanya** (data yang dapat dibuktikan, review, audit log; lihat [problem-and-positioning](problem-and-positioning.md)), bukan akses ke model. Harga langganan ditentukan dari nilai bagi pelanggan (jam kerja admin, sengketa yang berkurang), bukan dari harga token.

```
biaya per dokumen = token LLM × porsi dokumen yang memakai model berbayar
                  + (biaya server ÷ dokumen per bulan) + penyimpanan
```

## 2. Biaya LLM API

Asumsi per dokumen: ±1.500 token input, ±150 token output.
Rumus: `1.500 × harga_input/10⁶ + 150 × harga_output/10⁶`.

| Model | Input / Output (US$ per 1 jt token) | US$ per 1.000 dok | Batch | Sumber |
|---|---|---|---|---|
| DeepInfra Llama-3.1-8B-Instruct-Turbo | 0,02 / 0,04 | ~0,04 | – | [deepinfra.com/pricing](https://deepinfra.com/pricing) |
| OpenAI gpt-5-nano | 0,05 / 0,40 | ~0,14 | ~0,07 | [OpenAI pricing](https://developers.openai.com/api/docs/pricing) |
| Gemini 2.5 Flash-Lite (paid tier) | 0,10 / 0,40 | ~0,21 | ~0,11 | [Gemini pricing](https://aistudio.google.com/docs/pricing) |
| Claude Haiku 5.5 | 0,10 / 0,50 | ~0,23 | ~0,11 | [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing) |
| OpenAI gpt-4o-mini | 0,15 / 0,60 | ~0,32 | ~0,16 | OpenAI pricing |

Catatan: model reasoning (gpt-5-nano, gpt-oss) bisa menghasilkan token output tambahan; dukungan structured output per model belum diverifikasi; kurs dan PPN layanan digital belum dihitung.

## 3. Self-host GPU (24 GB, cukup untuk model 7–8B)

| Penyedia | GPU | US$/jam | ≈US$/bulan (24/7) | Sumber |
|---|---|---|---|---|
| RunPod Community | RTX 4090 | 0,34 | ~248 | [runpod.io/pricing](https://www.runpod.io/pricing) |
| RunPod Secure | L4 | 0,69 | ~504 | idem |
| AWS g5.xlarge, region Jakarta | A10G | 1,408 | ~1.028 | [AWS price list Jakarta](https://b0.p.awsstatic.com/pricing/2.0/meteredUnitMaps/ec2/USD/current/ec2-ondemand-without-sec-sel/Asia%20Pacific%20(Jakarta)/Linux/index.json) |

Titik impas kasar vs API termurah yang wajar: ±2 juta dokumen per bulan (belum termasuk biaya operasional).

## 4. Rekomendasi bertahap

1. **Awal (volume kecil):** API berbayar (paid tier) lewat `LLMClient`; biaya AI hampir nol.
2. **Klien mensyaratkan data tetap di Indonesia atau volume besar:** self-host di region Jakarta.
3. **Hybrid:** model lokal untuk semua dokumen, hanya yang confidence-nya rendah dikirim ke API (lihat [roadmap](roadmap.md) Backlog).

## 5. Ketentuan layanan (ringkas)

- **Anthropic** ([Commercial Terms](https://www.anthropic.com/legal/commercial-terms)): boleh untuk produk yang disediakan ke pelanggan sendiri; dilarang menjual ulang layanan tanpa persetujuan; konten pelanggan tidak dipakai untuk melatih model.
- **OpenAI** ([Services Agreement](https://openai.com/policies/services-agreement/)): boleh menyediakan aplikasi ke end user; dilarang menjual/menyewakan akses akun atau API key.
- **Google Gemini** ([Terms](https://aistudio.google.com/docs/terms)): tier gratis memakai konten untuk pengembangan produk dan dapat direview manusia; **jangan dipakai untuk data pelanggan**. Tier berbayar tidak dipakai untuk melatih model, tetapi log disimpan sementara untuk deteksi penyalahgunaan.
- Groq, DeepInfra, Together: belum dicek.

## 6. Regulasi: UU PDP (UU 27/2022) Pasal 56

Transfer data pribadi ke luar negeri boleh bila negara tujuan memiliki pelindungan setara atau lebih tinggi; bila tidak, harus ada pelindungan yang memadai dan mengikat; bila keduanya tidak terpenuhi, wajib persetujuan subjek data ([teks UU](https://id.wikisource.org/wiki/Halaman:UU_Nomor_27_Tahun_2022_Tentang_Perlindungan_Data_Pribadi.pdf/24)). Nota/invoice dapat memuat nama dan alamat, sehingga memakai API di luar negeri termasuk transfer lintas batas. Aturan pelaksana (disebut PP 33/2026 oleh [hukumonline](https://www.hukumonline.com/klinik/a/aturan-dan-risiko-transfer-data-pribadi-antarnegara-lt690aac9c5fd49)) belum dicek di sumber resmi.

## 7. Belum terverifikasi

- Tokenizer Claude Haiku 5.5 (bisa ±30% lebih banyak token).
- Status Gemini 2.5 Flash-Lite setelah migrasi model Desember 2026.
- Harga GPU di GCP/AWS L4 region Jakarta; region Asia di RunPod.
- Nomor dan tanggal berlaku PP pelaksana UU PDP (cek JDIH).
