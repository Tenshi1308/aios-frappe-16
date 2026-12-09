# Design Spec v1 — Bidang Marketing AIOS (Pembuatan Gambar Post)

**Tanggal:** 2026-12-07  
**Status:** Disetujui untuk Fase 1 (pembuatan gambar post di Ekasa Desk; belum auto-posting Instagram)  
**Basis Repo:** `apps/aios_v1` (`HEAD c207409`, branch `feat/plugin-mcp-manager`)  
**Menggantikan untuk Fase 1:** `docs/superpowers/plans/2026-11-30-scoping-bidang-marketing.md` *(bagian auto-posting Instagram & App Review Meta di dokumen lama disimpan untuk Fase 2)*  
**Referensi Riset & Uji Kualitas:** `docs/12-bidang-marketing.md`, `docs/superpowers/plans/2026-11-30-riset-provider-gambar-gratis.md`, `docs/assets/marketing-test-2026-11-30/`

---

## 1. Tujuan & Batas Scope

### 1.1 Tujuan Fase 1
Membuka bidang ke-5 di AIOS V1 — **`marketing`** — dengan fokus end-to-end pada **pembuatan poster/gambar produk di Ekasa Desk**, mengikuti pola alur kerja terstruktur ala `mromidev/claude-animated-shorts` (versi gambar statis): ide → foto produk & Design Plan → persetujuan eksplisit client → generate gambar + verifikasi Vision otomatis → delivery di panel chat & tersimpan sebagai Private `File`.

### 1.2 Masuk Scope (Fase 1)
1. **Cabang ke-5 `marketing`** terdaftar di `AIOS Branch Activation` (tunduk ke aktivasi per client, fail-closed, D6 riwayat disembunyikan saat cabang mati).
2. **2 Agent khusus bidang `marketing`:**
   - `marketing-manager` (Orchestrator): pegang percakapan, gali/tawarkan ide, minta foto produk, susun Design Plan, pegang gate persetujuan eksplisit, dan kirim hasil akhir.
   - `poster-designer` (Sub-agent Eksekutor): hanya dipanggil **setelah Design Plan disetujui client**; menyusun brief/prompt ketat dari foto produk + Design Plan dan memanggil tool generator gambar. Tidak menilai karyanya sendiri.
   - *(Catatan: `marketing-specialist` yang sudah ada di cabang `sales` dibiarkan tetap di `sales` karena perannya analitik CRM/segmen penjualan, bukan produksi visual.)*
3. **Alur Interaktif 4 Tahap:**
   - **Tahap 1 — Eksplorasi Ide:** Agent menanyakan apakah client sudah punya ide. Jika sudah, pakai ide client. Jika belum, agent menawarkan 3–5 opsi ide berdasarkan produk + momen/tren terkini (`web_search` bila terkonfigurasi, atau fallback tanggal hari ini + konteks produk). Client bebas memilih, menggabung, atau mengajukan ide sendiri.
   - **Tahap 2 — Foto Produk & Design Plan:** Client mengunggah foto produk lewat tombol lampiran chat di Ekasa Desk (`png`, `jpg`, `jpeg`, `webp`). Agent menyusun **Design Plan** (tema, komposisi, preferensi gaya dari `AIOS Setting.company_context_persona` + tanya singkat, teks poster, rasio aspek) lalu **STOP menunggu persetujuan eksplisit client**.
   - **Tahap 3 — Generate & Verifikasi Vision:** Setelah disetujui, `poster-designer` men-generate gambar via provider aktif di `AIOS Setting`. Server kemudian menjalankan **Vision Verifier** terpisah (`gemini-3.5-flash-lite` via `chat_completion` multimodal `image_url`, JSON Schema ketat) untuk membandingkan foto produk asli vs hasil poster (maks 2x retry otomatis bila gagal verifikasi).
   - **Tahap 4 — Delivery & Penyimpanan:** Poster disimpan sebagai **Private `File`** terikat ke `AIOS Message` dan `AIOS Conversation`, tampil sebagai **kartu preview gambar langsung di panel chat** (bukan Markdown image, patuh Audit Keamanan Ronde 5), serta dapat dibuka penuh & diunduh di `ArtifactWindow.vue`.
4. **Konfigurasi Terpusat di `AIOS Setting` (Single DocType, tanpa DocType baru — D13):**
   - Pengelompokan rapi menggunakan `Section Break` (mengikuti pola `apps/orion_cs/.../orion_settings.json`):
     1. *Company & Quota* (field existing)
     2. *Text LLM Configuration* (field existing)
     3. *Image Generation* (baru — 1 provider gambar aktif yang mudah diganti lewat config tanpa ubah kode)
     4. *Web Search* (baru — opsional untuk pencarian momen/tren live)
5. **Beranda Marketing v1 di Ekasa Desk:**
   - Ringan & fungsional (tanpa memaksakan KPI/DocType ERPNext baru): **Galeri Poster** (menampilkan Private `File` gambar dari percakapan cabang `marketing`) + tombol cepat **"Buat Poster Baru"** yang langsung membuka panel chat Marketing.

### 1.3 Di Luar Scope Fase 1 (Anti-Scope)
- Auto-posting ke Instagram / Meta Graph API / App Review / Business Verification *(Fase 2)*.
- Penjadwalan posting otomatis *(Fase 2)*.
- Kanal Telegram *(tetap melekat ke cabang `sales`)*.
- Auto-fallback multi-provider berlapis *(cukup 1 provider gambar aktif di `AIOS Setting`; bila promo Agnes berakhir, operator tinggal mengganti pilihan provider & API key di `AIOS Setting` ke Cloudflare atau provider OpenAI-compatible lain)*.
- Tingkat fidelity 2 (overlay teks Pillow) dan Tingkat fidelity 3 (cutout `rembg`/Photoroom + compositing) *(ditunda ke iterasi berikut bila diperlukan)*.
- Form/DocType khusus `STYLE_BIBLE` *(v1 cukup memakai `AIOS Setting.company_context_persona` + preferensi gaya singkat di chat)*.
- Memindahkan atau menghapus `marketing-specialist` di cabang `sales`.

---

## 2. Arsitektur Teknis

### 2.1 Struktur `AIOS Setting` (Pengelompokan 4 Section Break)
Meniru pola `orion_settings.json` agar rapi dan mudah dikelola operator:

1. **Section 1 — Company & Quota** *(existing, tidak berubah nama field)*:
   - `default_company`, `company_context_persona`, `site_token_limit`, `site_tokens_used`, `max_users`, `system_ethos`.
2. **Section 2 — Text LLM Configuration** *(existing, tidak berubah nama field)*:
   - `api_key`, `base_url`, `model_name`, `temperature`, `default_max_tokens`, `context_window_limit`, `compact_threshold_percent`.
3. **Section 3 — Image Generation** *(baru)*:
   - `image_provider` (`Select`: `\nagnes_ai\ncloudflare_workers_ai\nopenai_compatible`)
   - `image_base_url` (`Data`, opsional untuk preset default atau custom endpoint)
   - `image_model` (`Data`, mis. `agnes-image-2.5-flash` atau `@cf/black-forest-labs/flux-2-klein-4b`)
   - `image_api_key` (`Password`, terenkripsi via Frappe `get_password()`)
   - `image_account_id` (`Data`, opsional — khusus Cloudflare Workers AI)
   - `image_timeout_seconds` (`Int`, default `90`)
4. **Section 4 — Web Search** *(baru)*:
   - `search_provider` (`Select`: `\ntavily\nserper\nbrave` — atau sesuai provider yang disepakati saat review)
   - `search_api_key` (`Password`)

**Aturan konfigurasi:**
- Tidak ada hardcode API key, URL rahasia, atau model di kode (`AGENTS.md` §7).
- Config Image Generation yang kosong gagal eksplisit dengan pesan aman (tanpa fallback senyap).
- Config Web Search bersifat *optional-graceful*: jika belum diisi, `web_search` mengembalikan status aman agar alur ide Marketing tetap jalan dengan tanggal server + konteks produk.

### 2.2 Support Gambar di Workspace (`aios_v1/lib/workspace.py` & `api/chat.py`)
- Tambah `IMAGE_EXTENSIONS = frozenset({"png", "jpg", "jpeg", "webp"})`.
- Perluas `ATTACHMENT_EXTENSIONS` dan `ARTIFACT_EXTENSIONS` mencakup `IMAGE_EXTENSIONS`.
- **Validasi keamanan wajib saat upload:**
  - Sanitasi nama file (`sanitize_filename`), batas ukuran `MAX_WORKSPACE_BYTES` (10 MB).
  - **Validasi magic-bytes** terhadap isi file:
    - PNG: `\x89PNG\r\n\x1a\n`
    - JPEG: `\xff\xd8\xff`
    - WebP: `RIFF....WEBP`
  - **Blokir SVG** sepenuhnya (cegah XSS).
- Tambah helper `read_private_file_bytes(file_id, conversation_id, user)` yang memverifikasi kepemilikan `conversation.user == user` sebelum membaca bytes gambar untuk generator/verifier.

### 2.3 Image Generation Client (`aios_v1/lib/image_client.py`)
Modul khusus terpisah dari `llm_client.py` dengan kontrak tunggal `generate_image(prompt, reference_images, aspect_ratio="1:1", size="1024x1024") -> dict`:
- **Adapter `agnes_ai` (aktif awal):**
  - `POST {base_url}/v1/images/generations` (JSON body).
  - Model `image_model` (mis. `agnes-image-2.5-flash`).
  - Foto referensi dikirim sebagai array data URI Base64 di field top-level `image` (maks 3 gambar).
  - `response_format` diletakkan di dalam `extra_body` (bukan top-level).
- **Adapter `cloudflare_workers_ai` (siap pakai bila ganti config):**
  - `POST https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}` (wajib `multipart/form-data`).
  - Foto referensi `input_image_0`..`input_image_3` (wajib `< 512x512` — validasi/downscale aman jika tersedia, atau fail-explicit dengan pesan jelas).
- **Adapter `openai_compatible`:**
  - Mendukung endpoint `/images/generations` atau `/images/edits` standar.
- **Keamanan:** Semua error dicatat via `log_exception` dengan masking API key; jangan kembalikan raw HTTP body/key ke LLM atau frontend.

### 2.4 Multimodal Vision Verifier (`llm_client.py` + `aios_v1/lib/marketing_verifier.py`)
- Berdasarkan dokumentasi resmi Gemini OpenAI Compatibility (`https://ai.google.dev/gemini-api/docs/openai`), `chat_completion` di `llm_client.py` sudah meneruskan `messages` ke `/chat/completions` dan mendukung `response_format` + `usage`. Pastikan payload multimodal `content` array (`{"type": "text", ...}` + `{"type": "image_url", "image_url": {"url": "data:image/...;base64,..."}}`) ditangani bersih dan teruji.
- `verify_poster(reference_bytes, reference_mime, generated_bytes, generated_mime, design_plan, user, branch="marketing") -> dict`:
  - Mengirim 2 gambar (foto produk asli + hasil poster) + ringkasan Design Plan ke model teks/vision aktif (`gemini-3.5-flash-lite`) dengan `temperature=0.0` dan `response_format` JSON Schema ketat:
    - `passed: boolean`
    - `product_match: boolean`
    - `label_readable: boolean`
    - `no_garbled_text: boolean`
    - `issues: array[string]`
  - Mencatat pemakaian token ke `AIOS Token Usage` (branch `marketing`, agent `marketing-verifier`).
  - Fail-safe: jika parser JSON gagal atau API vision error, kembalikan `passed=False` dengan catatan jelas (jangan crash dan jangan diam-diam meloloskan tanpa catatan).
- **Realita model kecil:** Vision Verifier berperan sebagai filter kualitas otomatis (mencegah *AI slop*, bentuk/warna melenceng, teks rusak berat); client di panel chat tetap menjadi juri akhir yang bisa menerima atau meminta revisi.

### 2.5 Tool `generate_marketing_poster` & Gate Persetujuan
- Terdaftar untuk cabang `marketing` (role `poster-designer`).
- **Parameter:** `reference_file_id` (Private `File` foto produk dari percakapan aktif), `design_plan_summary`, `prompt`, `approved_by_user` (bool — wajib `True`, ditolak jika `False`), `aspect_ratio` (default `1:1`), `file_name` (opsional, disanitasi).
- **Alur eksekusi server:**
  1. Validasi `is_branch_active("marketing")` dan kepemilikan `reference_file_id` di percakapan user saat ini.
  2. Validasi `approved_by_user == True` (gate kode di atas gate prompt).
  3. Generate via `image_client.generate_image(...)`.
  4. Jalankan `verify_poster(...)`. Jika `passed == False`, ulang otomatis hingga **maks 2x retry** dengan menambahkan catatan `issues` ke prompt koreksi.
  5. Simpan gambar hasil terbaik sebagai **Private `File`** lewat `workspace.save_private_file(...)`, terikat ke `AIOS Conversation` dan `AIOS Message`.
  6. Kembalikan payload artefak bertipe `FILE` (`file_id`, `file_name`, `file_url`, `format`, `size`) + ringkasan status verifikasi ke orchestrator.

### 2.6 Frontend Ekasa Desk
1. **Upload Lampiran (`AgentPanel.vue`):**
   - Perluas `accept` input file mencakup `.png,.jpg,.jpeg,.webp`.
2. **Preview Gambar di Panel Chat (`AgentPanel.vue`):**
   - Tetap pertahankan `md.disable('image')` pada `RichText.vue` (patuh Audit Keamanan Ronde 5).
   - Untuk item di `m.artifacts` dengan `type === 'FILE'` dan format gambar (`png`/`jpg`/`jpeg`/`webp`), tampilkan **kartu preview thumbnail gambar terautentikasi** (URL same-origin `/private/files/...` atau endpoint file aman existing) lengkap dengan tombol buka penuh (`openArtifactChip`) dan unduh.
3. **Pratinjau Penuh (`ArtifactWindow.vue`):**
   - Tambah `mode === 'image'` untuk merender `<img>` penuh dengan nama file, ukuran, dan tombol unduh (tanpa terkena batas `PREVIEW_MAX_BYTES` 2 MB teks/csv, gunakan batas wajar gambar mis. 10 MB sesuai `MAX_WORKSPACE_BYTES`).
4. **Beranda Marketing (`DomainWindow.vue` + `desktop_domains.py`):**
   - Domain `"marketing"` muncul di Desk saat `is_branch_active("marketing")` bernilai `True`, dan disembunyikan/ditolak saat mati (D6).
   - Saat `domainKey === 'marketing'`, tampilkan **Galeri Poster** (memfilter file gambar cabang `marketing` milik user aktif) + tombol cepat **"Buat Poster Baru"** yang membuka panel chat cabang `marketing`.

---

## 3. Acceptance Criteria (Observable)

- **C1 (Konfigurasi):** `AIOS Setting` memiliki 4 grup `Section Break` (*Company & Quota*, *Text LLM Configuration*, *Image Generation*, *Web Search*); config image & search terbaca dinamis tanpa hardcode dan seluruh key bertipe `Password` dengan masking di error log.
- **C2 (Upload & Isolasi Gambar):** User bisa mengunggah foto produk `png`/`jpg`/`jpeg`/`webp` di chat Desk sebagai Private `File`; file `svg` dan file ber-magic-bytes palsu ditolak; user lain tidak dapat membaca file tersebut.
- **C3 (Aktivasi Cabang):** Cabang `marketing` tunduk penuh pada `AIOS Branch Activation` (fail-closed, muncul saat aktif, hilang & ditolak saat mati sesuai D6); `marketing-specialist` di `sales` tidak terganggu.
- **C4 (Alur 4 Tahap & Gate Persetujuan):** `marketing-manager` menanyakan/menawarkan ide, menyusun Design Plan setelah foto diterima, dan `generate_marketing_poster` menolak eksekusi bila belum disetujui.
- **C5 (Generate + Vision Verifier):** `image_client.py` mendukung adapter `agnes_ai`, `cloudflare_workers_ai`, dan `openai_compatible`; `marketing_verifier.py` mengirim 2 gambar multimodal ke `chat_completion`, mem-parse JSON Schema ketat, mencatat token ke `AIOS Token Usage`, dan melakukan retry maks 2x bila gagal verifikasi.
- **C6 (Web Search Optional-Graceful):** `web_search` bekerja bila `search_provider` + `search_api_key` diisi (dengan guard SSRF & taint), dan mengembalikan status aman tanpa crash bila belum dikonfigurasi.
- **C7 (UI Panel Chat & ArtifactWindow):** Hasil poster tampil sebagai kartu preview gambar di panel chat (tanpa membuka Markdown `![](...)`), dapat dibuka penuh & diunduh di `ArtifactWindow.vue`.
- **C8 (Beranda Marketing):** Domain `marketing` tampil di Desk dengan Galeri Poster (Private `File` cabang `marketing`) + tombol "Buat Poster Baru".

---

## 4. Iterasi Polish v1.1 & Rencana Fase 1.5 (Hasil Uji Live 7 Des 2026)

Berdasarkan uji live pertama di `aios-client1.localhost` (basis commit `25a5103`), alur end-to-end sudah berjalan namun output masih cenderung berupa *background swap* polos tanpa elemen iklan utuh dan `marketing-manager` belum melihat warna/isi foto produk. Berikut keputusan peningkatan bertahap yang disepakati bersama Ten:

### 4.1 Masuk Scope v1.1 (Batch Polish Saat Ini — Nol Dependency Baru)
1. **Opsi D — Analisis Visual Foto Produk Otomatis:** Memakai `llm_client.chat_completion` multimodal (ringan, catat token ke `AIOS Token Usage` cabang `marketing`) agar `marketing-manager` mengenali jenis produk, warna dominan kemasan, teks merek utama, dan palet warna yang serasi sebelum menyusun konsep & Design Plan.
2. **Opsi A — Upgrade "Poster Blueprint" (Commercial Art Director Prompting):**
   - `marketing-manager` menggali singkat (maks 1 giliran) info iklan bila belum disebut (promo/keunggulan + pilihan teks poster vs mode *foto produk estetik tanpa teks*) dan memecah Design Plan menjadi elemen iklan konkret (Headline 2–4 kata, Subteks/Badge opsional, Konsep Visual podium/props/pencahayaan, Penempatan Ruang Teks, Rasio).
   - `poster-designer` menyusun prompt Bahasa Inggris bergaya Commercial Art Director dengan zona layout tegas (bukan sekadar ganti latar polos).
   - `marketing_verifier.py` menghormati mode *tanpa teks* agar tidak memaksa retry mencari teks promosi yang tidak diminta.
3. **Perbaikan UX & Teknis Uji Live:**
   - Fix thumbnail gambar pecah di bubble chat `AgentPanel.vue`.
   - Larang penyebutan nama field internal (`verification_passed`, `verification_issues`) di balasan chat `marketing-manager`.
   - Ganti subjudul header Beranda Marketing di `DomainWindow.vue` dari `Bidang · Baca saja` menjadi `Studio Konten & Poster`.
   - Pindahkan autentikasi Tavily di `web_market_research.py` ke header resmi `Authorization: Bearer <api_key>` (tetap dengan masking error; daftar search provider tetap memakai adapter hardcoded demi keamanan SSRF & perbedaan kontrak API tiap provider).

### 4.2 Disimpan untuk Fase 1.5 / Cadangan (Belum Dikerjakan di v1.1)
- **Opsi C (Kandidat Utama Fase 1.5 — Visual AI + Layout HTML/CSS → PNG):** AI gambar hanya menghasilkan visual produk/podium + ruang kosong tanpa teks, lalu layout poster grafis (tipografi, harga `Rp`, badge diskon, CTA) dirender deterministik dari HTML/CSS ke PNG di server (paling dekat dengan filosofi `claude-animated-shorts` bila hasil teks generatif Opsi A masih belum memenuhi ekspektasi).
- **Opsi B (Cadangan — Overlay Teks Pillow):** Alternatif deterministik yang lebih sederhana dari Opsi C apabila hanya membutuhkan penempelan teks/badge dasar.

---

## 5. Iterasi Marketing v1.2 — Katalog Gaya Prompt-Only (2-Sumbu + Blueprint Layout, 8 Des 2026)

Acuan implementasi awal: `docs/superpowers/plans/2026-12-08-marketing-poster-style-references-plan.md`, disempurnakan menjadi **Prompt-Only `styles.json`** setelah uji live Cloudflare `FLUX.2 [klein] 4B` menunjukkan pengiriman gambar latar statis sebagai `image 1` membuat model distilled menyalin wallpaper mentah-mentah (~95%) dan uji live Jalan 1 pada **Agnes AI** di `aios-client1.localhost` lolos bersih (0% typo termasuk harga `Rp 6.999.000` & `Free Ongkir`):

1. **Sumbu Gaya Poster (`aios_v1/skills/marketing/references/styles.json` — Prompt-Only):** 7 arketipe berbasis tujuan (`minimalist-clean`, `promotional-pop`, `luxury-premium`, `lifestyle-ambient`, `conceptual-creative`, `vintage-retro`, `futuristic-tech`) lengkap dengan metadata pemilihan, kamera/lensa & pencahayaan konkret (`35mm`/`50mm`/`85mm`), dan 4 field Blueprint Layout (`layout_pattern`, `product_placement`, `typography_zone`, `badge_placement` bergaya tipografi editorial datar tanpa pill 3D plastik) yang dibaca dinamis oleh `aios_v1/lib/marketing_styles.py`. Mode `style_key` mengirim **1 `reference_images`** (foto produk) + Blueprint ke prompt; mode tanpa teks otomatis melewatkan `typography_zone` dan `badge_placement`. Multi-referensi 2 gambar (`[product_ref, style_ref]`) tetap aktif khusus untuk `style_reference_file_id` unggahan client.
2. **Sumbu Momentum (7 Kategori di `poster-campaign-workflow.md` Tahap 1):** Panduan riset ide tanpa aset gambar untuk `marketing-manager` bersama `get_current_time` dan `web_search`.
3. **Pemilihan Gaya 3 Lapis Deterministik:** `recommended_styles` pada `marketing_vision.py` (cache Redis `aios:marketing:vision:v2:{user}:{file_id}`), Design Plan tetap 6 butir (gaya masuk butir 4, tanpa bias wajib `"podium"`, `style_reference_file_id` > `style_key`), dan suntik `enum` dinamis pada `tool_registry.py` (tanpa pernah menulis `enum: []`) + guard `STYLE_NOT_FOUND` dan `DUPLICATE_REFERENCE_IMAGE`.
4. **Adapter Multi-Provider & Verifier:** `_call_cloudflare` selalu mengirim `multipart/form-data` beserta `width` & `height` (`256–1920`, kelipatan 16) dari `resolved_size`; `generate_marketing_poster` menyusun `base_prompt` 1x sebelum loop retry (penomoran `image 0`/`image 1` untuk Cloudflare vs `first image`/`second image` untuk Agnes/OpenAI-compat saat `style_reference_file_id` dipakai, kalimat positif murni); `_VERIFIER_SYSTEM_PROMPT` mewajibkan `no_garbled_text=false` dan `passed=false` bila headline utama memiliki typo mencolok.
5. **Target Batch v1.3:** *Brand Visual DNA / STYLE_BIBLE per Client* (warna `#HEX`, logo opsional) disimpan untuk iterasi berikutnya.

---

## 6. Pembaruan 9 Des 2026 — Workflow Deterministik, Rasio `W:H` Dinamis, Error Terklasifikasi, Spatial Recompose, & Environment Transfer (`ecbc122`, `fe79ba3`)

Berdasarkan uji live di `aios-client1.localhost` (halusinasi tool-skip pada `gemini-3.5-flash-lite`, rasio fleksibel mis. `4:5`, penolakan vendor yang terlalu generik, serta rotasi 3D objek vs ketahanan latar), beberapa peningkatan deterministik telah diimplementasikan dan lolos uji live:

1. **Structured Output Deterministic Workflow (`aios_v1/lib/marketing_poster_workflow.py` + `BaseManager._run_subagent`):**
   - Eksekusi `poster-designer` diarahkan ke `run_poster_designer_workflow`: memeriksa pre-condition (`conversation_id`, `branch="marketing"`, `_has_prior_assistant_reply`, dan kepemilikan `reference_file_id` dari `context_data` atau auto-resolve bila tepat 1 foto `upload`, fail-closed `REFERENCE_REQUIRED` bila 0 atau >1 foto `upload`), lalu memanggil 1x `chat_completion` dengan `response_format=json_schema` (`strict: True`), memancarkan `trace_subagent_tool`, memanggil `execute_tool` `generate_marketing_poster` + `frappe.db.commit()` sebelum SSE `artifact_created`, serta memverifikasi post-condition tanpa extra LLM call.
   - `aios_v1/lib/marketing_styles.py` menambah `OVERRIDABLE_STYLE_FIELDS`, `is_empty_override_value` (menyaring placeholder `'None'`, `'N/A'`, `'-'`), dan `merge_style_blueprint(style, overrides)` untuk `scene_overrides` pada tool & workflow; `base_manager.py` menyaring fragmen gambar Markdown (`sanitize_marketing_markdown_images`) di cabang `marketing` dan melewatkan `Error Log` `_workspace_artifact_event` ketika tool mengembalikan `success: False`.
2. **Rasio Aspek Universal `W:H`, Self-Discovery Capabilities, & Error Terklasifikasi (`aios_v1/lib/image_client.py`):**
   - Enum 4 rasio statis dihapus; `image_client.py` memvalidasi format `W:H` positif, menghitung dimensi matematis (`_compute_size_for_ratio`, kelipatan `CLOUDFLARE_DIM_STEP = 16` dalam `[256, 1920]`), dan menerapkan *self-discovery* Redis cache (`aios:image_caps:<hash>`, `IMAGE_CAPS_CACHE_TTL_SECONDS = 86400`) dari respons HTTP `400`/`422` vendor beserta 1x retry otomatis ke rasio/ukuran terdekat (`_invoke_with_discovery`, `_remap_from_capabilities`), mengembalikan `aspect_ratio` aktual dan `requested_aspect_ratio`.
   - Error HTTP/timeout lintas adapter diklasifikasikan aman lewat `_raise_classified_http_error` (`UNSUPPORTED_ASPECT_RATIO`, `INVALID_IMAGE_SIZE`, `CONTENT_POLICY_REJECTED`, `IMAGE_PAYLOAD_TOO_LARGE`, `INVALID_REFERENCE_IMAGE`, `RATE_LIMITED`, `IMAGE_PROVIDER_UNAVAILABLE`, `IMAGE_PROVIDER_AUTH_OR_CONFIG_ERROR`, `IMAGE_PROVIDER_REJECTED`) tetap dengan masking kredensial.
3. **Mode Revisi, Spatial Re-Composition, & Transfer Environment `Hasil #1..#N` (`marketing_poster_tool.py`, `marketing_verifier.py`, `workspace.py`):**
   - `revision_mode` (`"initial" | "in_place_edit" | "new_variation"`) & `base_poster_file_id`: untuk edit lokal non-spasial mengirim `[base_poster, product_ref]` (mengabaikan `style_reference_file_id`, menolak `DUPLICATE_REFERENCE_IMAGE`, menjaga ejaan teks via klausa ketajaman teks di `opening_block`).
   - `spatial_recompose: bool`: bila arah hadap/rotasi 3D/posisi produk/sudut kamera berubah, server melepas `base_poster_file_id` dan menempatkan `REQUIRED CAMERA & SPATIAL DIRECTION` di posisi paling awal `opening_block`; `VERIFIER_JSON_SCHEMA` mewajibkan `spatial_observation` sebelum `passed` dengan pembedaan tegas antara posisi kanvas vs arah hadap.
   - Indeks kronologis arsip (`workspace.py::index_generated_poster_files`: `(Hasil #1, pertama)` .. `(Hasil #N, terbaru)`), resolver `environment_poster_index` → `environment_reference_file_id` (`[product_ref, env_poster]`), serta *pairwise second Vision Verifier* (`marketing_verifier.py::verify_poster_environment` ber-`ENV_VERIFIER_JSON_SCHEMA`) untuk memastikan konsistensi latar tanpa membebani VLM kecil dengan 3 gambar sekaligus.
4. **Paste Gambar `Ctrl+V` & Konsistensi Upload (`frontend/`):** `AgentPanel.vue` mendukung paste clipboard ke `uploadSelectedFiles` (tetap mengikuti pembatasan gambar khusus `marketing` via `uploadExtensionsForBranch`), `stores/chat.ts::uploadFiles` menyertakan `{ branch, conversationId }` saat `!fresh`, dan `api/chat.ts::uploadAttachment` memakai `safeMessage` agar `_server_messages` Frappe tampil jelas.
