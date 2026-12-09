# Bidang Marketing AIOS — Poster/Gambar Produk + Posting

> Versi repo, disesuaikan 7 Des 2026 dari catatan workspace Muse — path workspace diganti path repo; isi tidak diubah selain itu.

Catatan fitur, alur, dan ide bidang Marketing AIOS. Sumber: diskusi Ten dengan Pak Oscar + brainstorming Ten–Muse, 30 Nov 2026 sore.
Status: LAMPU HIJAU sudah (Ten, 30 Nov 2026). Ini akan jadi kerjaan selanjutnya.

## Latar

- Pak Oscar mau AIOS buka bidang Marketing — agen bisa bikin poster/gambar terkait produk client dan posting. (Ten, 30 Nov 2026; "sepertinya" — belum diputuskan.)
- Bidang baru berarti buka freeze Lapis B (19 Nov 2026: bidang baru STOP, fokus Sales). Karena yang mengusulkan Pak Oscar sendiri, dia yang bisa buka kuncinya — perlu klarifikasi sebelum scoping.
- AIOS: jualan utama AI Agent, satu agent per bidang. Marketing akan jadi bidang baru (agent Marketing sendiri).

## Alur (dari Ten)

1. AI kasih list keyword berdasarkan produk yang dijual + berita/kondisi terkini. Contoh: client mau bikin tanggal 10 November → salah satu opsinya Hari Pahlawan (10 Nov = Hari Pahlawan); plus hal lain yang berkaitan dengan kondisi akhir-akhir ini atau konsep yang relevan.
2. Client pilih dari list, atau mengajukan keyword sendiri.
3. AI minta foto produk/jasa yang dijual.
4. Setelah foto diberikan, AI bikin plan/concept.
5. Jika disetujui client → langsung dieksekusi, bikin gambar.
6. Posting (ke media sosial client).

Syarat hasil gambar (dari Ten): konsisten/sama persis, tema sesuai produk + keyword, bersih, tidak AI slop.

## Pembagian kerja: orchestrator vs sub-agent

- Orchestrator pegang: percakapan, keyword list, plan/concept, persetujuan, verifikasi hasil akhir.
- Sub-agent eksekusi gambar dari brief ketat (foto produk + keyword + tema dikunci).
- Yang bikin gambar tidak boleh nilai karyanya sendiri — hasil dicek dulu vs foto produk + konsep sebelum ditunjukin ke client.
- Posting itu efek luar dan tidak bisa dibatalin → perlu persetujuan client dulu (kayak persetujuan draf).
- Nyambung dengan keputusan 18 Nov 2026: tiap agent cuma kerjain bidangnya sendiri; lintas bidang di-hand off.

## Referensi pola: skill animasi pendek Claude

Referensi utama (yang Ten maksud): mromidev/claude-animated-shorts — https://github.com/mromidev/claude-animated-shorts [sudah dicek, 30 Nov 2026, bukti: README repo dibaca langsung]

- 5.647 star, 1.135 fork, MIT, dibuat 1 Nov 2026; skill gratis dari video "How to Make Viral Animated Shorts Using Claude (Full Workflow)".
- Bikin short vertikal 55-70 detik (karakter 2D di dunia 3D, three.js + Remotion, tanpa AI video generator).
- Pipeline: topic and facts → script → voice → shot plan (story.ts) → stills → renders; agents cek frame hasil vs reports + reference frames; hasil akhir render 2K + sound mix.
- Isi: SKILL.md, templates/bridge+audio+scripts, references/STYLE_BIBLE.md (formula visual diukur dari 20 short referensi), 7 laporan terukur, 38 frame referensi, 20 contact sheet (1.200 frame).
- Pemetaan: stills = poster (deliverable Marketing); agents cek frame = verifikasi orchestrator; STYLE_BIBLE = kunci brand/style per client.
- Ten konfirmasi 30 Nov 2026: "Betulll, aku mau bikin kyk gitu bgt" — pola skill ini target desainnya.

Pendukung (dicek Muse 30 Nov 2026, dari pencarian web):

- cth9191/animate — https://github.com/cth9191/animate — ~2.332 star; intake → story check → look check → storyboard → build → delivery; aturan "No animating before the storyboard is approved" + "Look at references before drawing anything".
- Rourke Heath, "Claude Opus 5.5: How To Make Motion Graphics" — https://www.youtube.com/watch?v=cDb-wPq0Iyk — 4 langkah: ingredients → approve storyboard → build → sound; skill gratis di https://rourkeideas.com/downloads/claude-opus-motion-graphics. Skill komunitas motion-ad-director membungkus workflow ini (brief → ingredients → storyboard bernomor → STOP persetujuan → build diserahkan ke skill build).
- Docs resmi Anthropic soal skill: https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview

Catatan: skill referensi bikin VIDEO; Marketing Ten bikin gambar statis. Yang dicopy adalah skeleton-nya (pipeline + gate persetujuan + QA), mesin build-nya diganti image generation, bukan render Remotion.

## Tambahan teknis yang dibutuhkan

- API LLM untuk generate image — AIOS sekarang cuma punya LLM teks (llm_client.py: chat_stream/chat_completion), jadi perlu: config provider image baru + tool generate_image + penanganan foto referensi + penyimpanan hasil + pencatatan biaya per gambar.
- Syarat kunci: API gambar harus terima foto produk sebagai input (image-to-image/edit) — kalau tidak, konsistensi tidak mungkin.
- Kandidat model gambar (diperbarui 30 Nov 2026 — koreksi dari riset awal): model yang Muse sebut pertama (`gemini-2.5-flash-image`, Nano Banana original) SUDAH DEPRECATED — shutdown 15 Mar 2027 menurut tabel deprecation Google, jangan dipakai untuk kerjaan baru. Kandidat saat ini: Nano Banana 2.1 (`gemini-nano-banana-2.1`, $0.0336/gambar 1K, direkomendasikan Google) atau Nano Banana 2 Lite (`gemini-3.1-flash-lite-image`, $0.0336/gambar 1K); Nano Banana 2/2.1 terima sampai 14 gambar referensi (4 karakter + 10 objek). [sudah dicek, 30 Nov 2026, bukti: pencarian web — LaoZhang (merujuk halaman harga resmi Gemini API, update 19 Okt 2026), taku.ai, OutputWeekly, Litmus (cek ulang 9 Nov 2026)]
- CATATAN PENTING soal free tier: halaman harga resmi Gemini API bilang TIDAK ADA free tier untuk model image — semua model Nano Banana di API itu paid-only (~$0.034/gambar, 2.1/Lite). Free tier cuma ada di aplikasi Gemini (konsumen, buat dipakai manual), bukan API. [sudah dicek, 30 Nov 2026, bukti: pencarian web — LaoZhang, taku.ai, Litmus, semua merujuk halaman harga resmi Gemini API] **TES LANGSUNG Ten (30 Nov 2026, gemini-3.1-flash-lite-image, API key free tier): 429 RESOURCE_EXHAUSTED — kuota free tier limit: 0 (requests per day, requests per minute, input tokens per minute — ketiganya limit 0). Paid-only TERKONFIRMASI via tes langsung.** Retry delay 20j18m di error tidak ada artinya: limitnya 0, bukan kuota yang habis terpakai — coba lagi besok tetap gagal. Keputusan biaya belum diputuskan Ten.
- Keyword dari berita/kondisi terkini butuh sumber: berita + kalender/hari libur & momen (mis. Hari Pahlawan) — sumbernya belum diputuskan.

## Kandidat provider gratis (riset web, 30 Nov 2026)

Ringkasan riset: tidak ada provider gratis yang sempurna untuk kerjaan ini. Satu-satunya yang benar-benar gratis tiap hari, tanpa kartu, bisa dipanggil dari server, DAN terima foto produk: **Cloudflare Workers AI + FLUX.2 klein-4B**. [riset web, 30 Nov 2026, bukti: laporan riset docs/superpowers/plans/2026-11-30-riset-provider-gambar-gratis.md]

1. **Cloudflare Workers AI (FLUX.2 klein-4B)** — pilihan utama. Gratis 10.000 Neuron/hari (reset 00:00 UTC), tanpa kartu; terima sampai 4 gambar referensi via multipart POST; ~80-95 poster/hari. Kekurangan: input dibatasi di bawah 512×512 (detail label bisa melembut); model distilled, bukan frontier. Lisensi komersial: **TERVERIFIKASI 30 Nov 2026 — FLUX.2 klein-4B itu Apache 2.0, boleh dipakai komersial tanpa lisensi tambahan** (bukti: kartu model resmi black-forest-labs/FLUX.2-klein-4B di Hugging Face — "Fully open under Apache 2.0", "Open weights available for commercial use" — plus empat tulisan lain yang sepakat; yang non-komersial itu varian lain: klein-9B dan dev-32B). Catatan: kalau dipanggil lewat Cloudflare Workers AI, tetap tunduk ke ketentuan Cloudflare + ketentuan API Black Forest Labs; hasil gambarnya sendiri boleh dipakai komersial.
2. **Pollinations gen API (FLUX.1 Kontext Pro)** — model edit yang paling cocok buat "produk tetap sama, scene diganti" ($0.03/gambar, dibayar pakai Quest Pollen gratis) — tapi saldo gratisnya kecil dan aturannya masih beta (sumber bertentangan: quest sekali pakai vs 5 Pollen/hari); belum ada pernyataan izin komersial. Jadi sumber kedua, bukan tulang punggung.
3. **Agnes AI (agnes-image-2.5-flash)** — saat ini $0, sampai 3 gambar referensi, OpenAI-compatible — tapi ini promo/trial dari lab kecil, bisa berakhir sewaktu-waktu, tanpa jaminan komersial/uptime. Buat dites, jangan diandalkan.

Gugur: Qwen-Image-Edit via ModelScope (editor gratis terbaik, tapi NON-KOMERSIAL — dilarang buat kerjaan client); Hugging Face Inference (akun gratis sekarang $0 kredit); OpenRouter (tidak ada model image :free); Together AI (promo gratis berakhir); Replicate/fal.ai/Stability/Segmind/DeepAI (kredit sekali pakai atau berbayar); Zhipu CogView-3-Flash gratis tapi text-to-image saja (tidak terima foto produk).

Peringatan soal kesamaan produk: tidak ada edit generatif yang menjamin produk 100% sama persis — kalau client minta produk benar-benar tidak berubah, arsitekturnya harus potong-tempel (cutout + template), bukan edit generatif.

Rencana tes yang disarankan riset: jalankan 5-10 foto produk yang sama lewat ketiga kandidat dengan prompt ketat yang sama, nilai keterbacaan label + bentuk produk, baru pilih pemenang per kategori produk.

## Hasil uji kualitas (30 Nov 2026, Cloudflare klein-4B)

- Foto dari Ten (internet): 2 makanan (Saynara Keripik Singkong rasa Seblak, Saynara Keripik Pisang rasa Milk) + 1 sepatu (Skechers). Ketiganya sudah di bawah 512x512, langsung bisa dipakai sebagai referensi.
- Prompt sama untuk ketiganya (prompt ketat: produk harus persis sama, hanya background diganti studio terang minimal; tanpa teks/logo/objek tambahan). Output 1024x1024.
- Singkong + pisang BERHASIL. Bentuk, warna, maskot, dan isi kemasan terjaga dengan baik; background studio bersih + bayangan lembut. Judul besar ("KERIPIK SINGKONG", "KERIPIK PISANG") masih kebaca dengan cacat huruf kecil. Tapi SEMUA teks kecil hancur jadi huruf ngaco: logo "Saynara", "CASSAVA CHIPS"/"BANANA CHIPS", "#BikinOrangHappy", "SEBLAK"/"MILK", teks kecil di bawah kemasan. File: docs/assets/marketing-test-2026-11-30/cloudflare-hasil-singkong.png, cloudflare-hasil-pisang.png.
- Sepatu GAGAL 3x (2 prompt berbeda): filter keamanan Cloudflare menandai outputnya (AiError code 3030, "Your output has been flagged"). Bukan masalah kuota, bukan salah prompt — foto sepatu ini konsisten ditolak filternya. Kemungkinan penyebab (laporan komunitas Cloudflare, Nov 2026): filter ini memblokir foto yang menampilkan logo brand terkenal — kasus pakaian berlogo Nike selalu kena 3030, logonya dihapus dari foto baru lolos; sepatu ini menampilkan logo "S" + tulisan SKECHERS. [sudah dicek, 30 Nov 2026, bukti: forum komunitas Cloudflare]
- Biaya tes: 2 gambar 1024x1024 ≈ 220 Neuron dari jatah 10.000/hari — tidak berarti.
- Kesimpulan: jalur gratis ini cukup untuk poster yang mengandalkan bentuk/warna produk + judul besar, tapi TIDAK bisa menjaga teks kecil di label. Kalau client butuh label 100% sama, jalurnya potong-tempel (compositing) atau overlay teks asli, bukan edit generatif. Plus risiko operasional: filter keamanan bisa menolak sebagian produk begitu saja (sepatu di tes ini). Jangan dicampur: lisensi klein-4B tetap Apache 2.0 (boleh komersial) — yang memblokir logo itu filter keamanan layanan, kemungkinan soal merek dagang, bukan soal lisensi.
- Keputusan lanjut (Ten, 1 Des 2026): **uji banding hanya Agnes + Cloudflare — Pollinations tidak ikut. Uji banding penuh (5–10 foto) DILEWATI — hasil uji cepat 30 Nov sudah sangat jelas Agnes yang menang (3/3 vs 2/3, teks label jauh lebih bagus), jadi tidak perlu diuji lagi.**

## Hasil uji banding: Agnes AI agnes-image-2.5-flash (30 Nov 2026)

- Foto dan prompt SAMA PERSIS dengan tes Cloudflare (2 snack Saynara + sepatu Skechers; prompt ketat yang sama; output 1K 1:1 ≈1024x1024). Kunci API dari Ten, konektor custom.agnes-ai milik Muse (bukan kode repo; endpoint POST https://apihub.agnes-ai.com/v1/images/generations; referensi dikirim sebagai data URI Base64 di array `image` top-level; response_format di dalam extra_body).
- Hasil: 3/3 BERHASIL di percobaan pertama — termasuk sepatu yang diblokir Cloudflare 3x. File: docs/assets/marketing-test-2026-11-30/agnes-singkong.png, agnes-pisang.png, agnes-sepatu.png.
- Teks label JAUH lebih bagus dari klein-4B: "CASSAVA CHIPS", logo "Saynara", "KERIPIK SINGKONG"/"KERIPIK PISANG", "#BikinOrangHappy", "SEBLAK"/"MILK" — semuanya kebaca. Bentuk, warna, maskot terjaga. Sepatu: bentuk, tali, sol, logo "S" utuh; tulisan "SKECHERS" di lidah sedikit cacat tapi kebaca. Yang masih belum sempurna: teks paling kecil di bawah kemasan (keterangan isi/berat) masih sebagian ngaco, dan "100% REAL" di bawah kadang terbaca "SOOK REAL".
- Catatan: Agnes saat ini $0 karena promo — bisa berakhir atau berubah harga tanpa pemberitahuan, dan belum ada pernyataan izin komersial. Jadi kualitas menang, keandalan jangka panjang belum pasti.
- Perbandingan singkat: Agnes menang kualitas (teks + 3/3 lolos); Cloudflare menang keandalan gratis (10.000 Neuron/hari, lisensi klein-4B Apache 2.0 jelas). Opsi arsitektur: Agnes utama + Cloudflare cadangan, atau sebaliknya.
- Keputusan lanjut: **Agnes utama, Cloudflare cadangan** (Ten, 30 Nov 2026).

## Pertanyaan terbuka (jawaban Ten, 30 Nov 2026)

- Pak Oscar sudah lampu hijau, atau masih wacana? → **Sudah lampu hijau** (Ten, 30 Nov 2026).
- Posting ke mana dulu — Instagram? → **Rencana: Instagram** (Ten, 30 Nov 2026). Detail teknis posting (API Instagram, akun bisnis) belum dibahas.
- Model gambar pakai apa? → Ten: "API Key free tier gemini kyknya?" (tentatif). Ten cek via curl (30 Nov 2026): key-nya menampilkan semua model image (2.1, 2 Lite, 2, Pro, 2.5-flash-image). TES SATU PANGGILAN generateContent (30 Nov 2026, gemini-3.1-flash-lite-image): 429, kuota free tier limit 0 — paid-only terkonfirmasi. Riset provider gratis selesai 30 Nov 2026 — kandidat utama Cloudflare Workers AI (FLUX.2 klein-4B), lihat seksi di atas. Pilihan: pakai yang gratis (lisensi sudah jelas, Apache 2.0) atau aktifkan billing Gemini (~$0.034/gambar); siapa yang bayar (client vs Ekasa) jadi pertanyaan scoping. **Keputusan Ten (30 Nov 2026): pakai yang full gratis — Cloudflare; uji kualitas dulu.**
- Sumber keyword berita/momen pakai apa? → Ten: "I dont know" (30 Nov 2026) — tetap terbuka.

## Status

- 30 Nov 2026: wacana + konsep + referensi dicatat di file ini; MEMORY.md menunjuk ke sini. Ten jawab 4 pertanyaan terbuka (30 Nov 2026): lampu hijau sudah, rencana posting Instagram, model gambar "API key free tier Gemini kyknya?" (tentatif — lihat catatan free tier), sumber keyword "I dont know" (tetap terbuka). Ten cek model via curl dengan key free tier-nya (30 Nov 2026): semua model image tampil di daftar (2.1, 2 Lite, 2, Pro, 2.5-flash-image); tes satu panggilan generateContent (gemini-3.1-flash-lite-image): 429, kuota free tier limit 0 — paid-only terkonfirmasi. Riset provider gambar gratis selesai 30 Nov 2026 (kandidat utama: Cloudflare Workers AI + FLUX.2 klein-4B). Status 30 Nov 2026 malam: dokumen scoping selesai (docs/superpowers/plans/2026-11-30-scoping-bidang-marketing.md, 318 baris, sudah Muse verifikasi isinya) — menunggu review + jawaban Ten atas pertanyaan terbuka (paling mendesak: siapa yang urus aplikasi Meta + App Review; sumber berita keyword — gratisnya ternyata tidak boleh dipakai komersial). Ten, 30 Nov 2026 malam: kerjaan dipecah-pecah, tidak 1x run implementasi semua; pertanyaan di dokumen scoping dijawab besok.
- **7 Des 2026 — Fase 1 (Pembuatan Gambar Post di Ekasa Desk) SELESAI & LOLOS UJI LIVE (`e8f7864`..`c3813eb`):** Acuan teknis resmi Fase 1 pindah ke `docs/superpowers/specs/2026-12-07-marketing-poster-design.md` (mencakup 4 Section Break `AIOS Setting`, multi-provider `image_client.py`, Opsi D analisis visual foto produk `marketing_vision.py`, Opsi A Poster Blueprint + Strategi 1 revisi, Vision Verifier `marketing_verifier.py`, `web_search` Tavily/Serper/Brave, dan UI `Studio Konten & Poster` + Galeri Poster). Terverifikasi live di `aios-client1.localhost` pada kedua provider: Agnes AI (`poster_festival_12_125b9722.png`) dan Cloudflare Workers AI (`pure-natural-care-zen-spa-posterdf9760.jpg`).
- **8 Des 2026 — Marketing v1.2 (Katalog Gaya Prompt-Only `styles.json` + 2-Sumbu Gaya × Momentum):** Awalnya dicoba memakai 7 *style-frame* `.jpg` sebagai `image 1`, namun uji live di Cloudflare `FLUX.2 [klein] 4B` menyalin piksel latar mentah-mentah (~95%). Arsitektur dikunci ke **Prompt-Only `styles.json`** (1 `reference_images` produk + Blueprint Layout 4-field + referensi lensa & pencahayaan konkret + tipografi editorial datar tanpa tombol pill 3D plastik), sementara multi-referensi 2 gambar (`style_reference_file_id`) dipertahankan khusus untuk foto inspirasi unggahan client. Menambahkan pula sumbu 7 Momentum di SOP Tahap 1, `_call_cloudflare` `multipart/form-data` + `width`/`height`, `recommended_styles` + cache `:v2` di `marketing_vision.py`, kunci `enum` dinamis `style_key` di `tool_registry.py`, penghapusan bias `"podium"`, serta ketegasan typo headline utama di `marketing_verifier.py`. Uji live **v1.2** di `aios-client1.localhost` pada **Agnes AI** lolos sangat baik (`minimalist-clean` & `promotional-pop` kontras, pencahayaan menyatu, teks 0% typo termasuk harga `Rp 6.999.000` & `Free Ongkir`). **Batch v1.3** menyimpan *Brand Visual DNA / STYLE_BIBLE per Client* (warna `#HEX`, logo opsional), **Fase 1.5** menyimpan Opsi C (HTML/CSS → PNG), dan **Fase 2** (auto-posting Instagram / Meta App Review) menyusul terpisah.
- **9 Des 2026 — Workflow Deterministik, Rasio `W:H` Dinamis, Spatial Recompose, Transfer Environment, & Paste Clipboard (`ecbc122`, `fe79ba3` + frontend upload):** Menambahkan workflow JSON Schema terstruktur `marketing_poster_workflow.py` untuk `poster-designer`, parser rasio universal `W:H` + *self-discovery* Redis cache (`aios:image_caps:<hash>`) + klasifikasi error HTTP aman di `image_client.py`, `scene_overrides` & 3 mode revisi (`initial`/`in_place_edit`/`new_variation` + `spatial_recompose`), arsip kronologis `Hasil #1..#N` + `environment_reference_file_id` + *pairwise* `verify_poster_environment` (serta `spatial_observation` wajib di verifier utama), serta paste clipboard `Ctrl+V` di panel chat Marketing (`AgentPanel.vue`). Lolos uji live di `aios-client1.localhost` (rotasi laptop ke kanan dengan environment poster acuan identik `poster_1212_laptop_futuristic9c16b2.png` → `poster_1212_laptop_futuristic_right54ede2.png`, rasio `4:5`→`3:4`, dan paste gambar di layar awal Marketing); rincian lengkap pada spec §6.
