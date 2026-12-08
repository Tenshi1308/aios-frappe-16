# Implementation Plan (v2) — Katalog Gaya & Referensi Poster Marketing (2-Sumbu + Blueprint Layout)

**Tanggal:** 2026-12-08 *(Direvisi pasca review arsitektur & diskusi 2-sumbu Gaya × Momentum)*  
**Acuan Flow Utama:** `docs/00-poc-target.md` §1.1 Langkah 6 (cabang `marketing` pada Ekasa Desk / Finto Desk)  
**Acuan Bidang Marketing:** `docs/12-bidang-marketing.md` & `docs/superpowers/specs/2026-12-07-marketing-poster-design.md`  
**Target Repo:** `~/mybench-v16/apps/aios_v1` (branch `feat/plugin-mcp-manager`, basis `HEAD 513825a`)  
**Site Pengujian Wajib:** `aios-v16.localhost` *(dilarang menjalankan `run-tests` di `aios-client1.localhost`)*  

---

## Keputusan Desain Terkunci (Hasil Review & Diskusi 8 Des 2026)

1. **Sistem 2 Sumbu (Single Source of Truth, Nol Migrasi DB — D13):**
   - **Sumbu Gaya Poster (`aios_v1/skills/marketing/references/styles.json` + 7 *style-frame* orisinal):** Menentukan *tujuan marketing, bahasa visual, dan blueprint layout poster*. Satu-satunya sumber kebenaran; seluruh prompt, rekomendasi Vision Opsi D, dan `enum` tool membaca secara dinamis dari `styles.json` (tanpa hardcode di kode Python/SOP).
   - **Sumbu Momentum (7 Kategori di Tahap 1 — tanpa aset gambar):** Disimpan terpusat di `poster-campaign-workflow.md` sebagai panduan riset ide bersama `get_current_time` + `web_search`:
     1. Hari Raya & Perayaan Keagamaan (Natal, Idulfitri, Iduladha, Imlek, Nyepi, Waisak, Deepavali)
     2. Perayaan Umum & Momen Kehidupan (Tahun Baru, Ulang Tahun, Wisuda, Pernikahan, Anniversary)
     3. Hari Nasional & Peringatan Internasional (Kemerdekaan RI, Hari Pahlawan, Kartini, Hardiknas, Hari Bumi/Lingkungan/Kesehatan)
     4. Musim & Perubahan Aktivitas (Musim hujan/kemarau, Liburan sekolah, Back to School, Mudik)
     5. Momentum Komersial & Belanja (Harbolnas, 9.9–12.12, Black Friday, Payday Sale, Anniversary/Clearance Sale)
     6. Event, Hiburan & Olahraga (Piala Dunia, Olimpiade, Konser, Festival budaya/kuliner, Esports)
     7. Tren Sosial & Fenomena Aktual (Tren viral media sosial, budaya pop, gaya hidup, AI)
2. **7 Starter Gaya Poster Berbasis Tujuan Marketing (`styles.json`):**
   - `minimalist-clean` — Membangun citra merek (gradasi bersih serasi produk, ruang atas luas, tipografi tipis/elegan, produk tegak rapi)
   - `promotional-pop` — Mendorong penjualan / promo (warna vibran kontras, komposisi dinamis/miring + elemen aksen, headline besar 2–4 kata + 1 badge promo tegas)
   - `luxury-premium` — Persepsi nilai eksklusif (gelap dramatis, *backlight*/*rim light* hangat/emas, refleksi permukaan, atmosfer mewah)
   - `lifestyle-ambient` — Kedekatan keseharian (permukaan kayu/batu natural, latar ruangan hangat *bokeh*, layout asimetris — fleksibel untuk tech, F&B, skincare)
   - `conceptual-creative` — Menarik perhatian & *storytelling* (metafora visual / panggung tematik imajinatif, cocok untuk produk inovatif atau kampanye event besar)
   - `vintage-retro` — Karakter & nostalgia (tekstur *grain* hangat, palet cream/cokelat/mustard, tipografi retro tegas)
   - `futuristic-tech` — Menonjolkan inovasi & teknologi (studio gelap-modern dengan aksen cahaya neon/cyan/biru elektrik, sudut hero dinamis)
   - *(Catatan Anti-Scope: Jenis **Informative / Infographic** dan poster promo padat teks/kupon diparkir ke **Fase 1.5 — Opsi C HTML/CSS → PNG** karena batas teks kecil pada `FLUX.2 [klein] 4B`.)*
3. **Blueprint Layout 4-Field + Aset *Style-Frame* Orisinal:**
   - Setiap entri `styles.json` wajib memuat metadata pemilihan (`key`, `label`, `goal`, `best_for`, `avoid_when`) + kamera/cahaya (`camera_angle`, `lighting`) + **4 field Blueprint Layout** (`layout_pattern`, `product_placement`, `typography_zone`, `badge_placement`) + `prompt_guidance` *(padat 1–2 kalimat)* + `image_file`.
   - Aset *style-frame* wajib **orisinal** (aman lisensi komersial, tidak membundel poster pihak ketiga berhak cipta), **bersih dari teks/angka/logo asing** (sesuai BFL *Pose & Layout Guidance*: *"Use clean, uncluttered reference images for structural guidance"*, mencegah *text leakage* & `AiError 3030` Cloudflare), berpalet netral/terkendali agar tidak melawan `recommended_palette` kemasan, dan berukuran efisien (`512x512`–`768x768`, `< 200 KB`/file).
4. **Mekanisme Pemilihan Gaya 3 Lapis (Deterministik untuk `gemini-3.5-flash-lite`):**
   - **Opsi D (`marketing_vision.py`):** Tambah field `recommended_styles` (2–3 `style_key` valid dari `enum` dinamis `styles.json`), nol panggilan LLM tambahan, bump cache Redis ke `aios:marketing:vision:v2:{user}:{file_id}`.
   - **Design Plan tetap 6 butir:** Pilihan gaya masuk ke **butir 4 (Konsep Visual Iklan)** sekaligus menghapus bias wajib `"podium"`. Prioritas: `style_reference_file_id` (foto referensi unggahan user) > `style_key` eksplisit sesuai tujuan/tawaran 2–3 opsi `recommended_styles`. Saat revisi *"ganti gaya / jangan mirip sebelumnya"*, pilih `style_key` berbeda dari percobaan sebelumnya.
   - **Kunci Server:** `tool_registry.py::get_tools_schema_for_worker` menyuntikkan `enum` dinamis ke `style_key` pada `generate_marketing_poster` (tanpa pernah menulis `enum: []`), ditambah guard `STYLE_NOT_FOUND` dan `DUPLICATE_REFERENCE_IMAGE` (`style_reference_file_id == reference_file_id`).
5. **Perbaikan Adapter Multi-Provider & Prompting FLUX.2:**
   - `image_client.py::_call_cloudflare` mengirim `width` dan `height` hasil parse `resolved_size` (`256–1920`, kelipatan 16) dan **selalu** memakai `multipart/form-data` (bahkan saat `refs` kosong, sesuai Cloudflare Workers AI FLUX.2 klein 4B docs).
   - Penomoran referensi disesuaikan per provider (tanpa negative prompt karena FLUX.2 tidak mendukung negative prompt):
     - `cloudflare_workers_ai`: `image 0` (produk) & `image 1` (referensi gaya) sesuai `input_image_0`/`input_image_1`.
     - `agnes_ai` & `openai_compatible`: `first image` (produk) & `second image` (referensi gaya).
   - Urutan prompt (*word order*): susun `base_prompt` satu kali sebelum loop retry (`[1–2 kalimat peran multi-referensi + adaptasi rasio target] + [prompt utama poster-designer] + [Blueprint Layout & prompt_guidance padat]`), lalu `correction_notes` hanya ditempel di akhir pada percobaan retry.
   - Teks poster dibatasi **headline 2–4 kata** dikutip persis `"..."`, subteks/badge opsional 2–4 kata.
6. **Vision Verifier & Kejujuran:** `verify_poster` tetap membandingkan Foto produk asli (`image 0`) vs Poster hasil + Design Plan (tanpa mengirim *style-frame* ke verifier), sambil mempertegas typo/huruf kacau mencolok pada **headline utama / teks promo yang diminta** wajib `no_garbled_text = false` dan `passed = false`.

---

## Global Constraints

1. **Approval Gate (`AGENTS.md` §5):** Baca ulang konteks & diskusikan bila ada pertanyaan/usulan sebelum eksekusi; tunggu perintah eksekusi eksplisit dari user sebelum mengubah file kode/aset atau menjalankan `bench run-tests`.
2. **Zero Hardcode & Zero Silent Errors:** Seluruh daftar gaya dibaca dinamis dari `references/styles.json`; kegagalan baca/validasi path/gambar gagal eksplisit dan tercatat via `log_exception`.
3. **Aturan Positive Wording (`test_marketing_branch.py:463-469`):** Seluruh teks pada `registry.py` (cabang `marketing`), `poster-campaign-workflow.md`, dan `poster-generation.md` dilarang memuat `"jangan"`, `"true"`, `"false"`, `"verification_passed"`, `"verification_issues"`, atau `"verification passed"`. Jaga juga kontrak assertion `test_marketing_branch.py:442-447` (`"Design Plan 6 butir secara utuh"`, `"Commercial Art Director"`, `"commercial advertising layout"`, `"floating pill/ribbon badge"`).
4. **Keamanan:** Jangan melonggarkan `WEB_SEARCH_TAINT_DENIED` (guard Ronde 5 P0); wajib cek kepemilikan file lewat `read_private_file_bytes`, guard anti-path-traversal (`Path.resolve()`), dan `validate_image_magic_bytes`.

---

## Task 0 — Kurasi Visual 7 Starter *Style-Frame* (Gate User)

**File Target:**
- `aios_v1/skills/marketing/references/<style_key>.png` *(atau `.jpg`/`.webp`, 7 file orisinal)*

**Rincian:**
1. Generate 7 *style-frame* orisinal rasio `1:1` (resolusi efisien `512x512`–`768x768`, `< 200 KB`/file) yang bersih tanpa teks/angka/logo dan tanpa produk pesaing, dengan pencahayaan, tekstur, dan kedalaman studio yang kaya (hindari bidang datar steril) untuk ke-7 kunci:
   `minimalist-clean`, `promotional-pop`, `luxury-premium`, `lifestyle-ambient`, `conceptual-creative`, `vintage-retro`, `futuristic-tech`.
2. Sajikan ke user untuk inspeksi visual sebelum commit akhir.

---

## Task 1 — Katalog Dinamis (`styles.json` & `marketing_styles.py`)

**File Target:**
- `aios_v1/skills/marketing/references/styles.json` *(baru)*
- `aios_v1/lib/marketing_styles.py` *(baru)*

**Rincian Implementasi:**
1. Susun `styles.json` berisi array 7 objek dengan field wajib:
   `key`, `label`, `goal`, `best_for`, `avoid_when`, `camera_angle`, `lighting`, `layout_pattern`, `product_placement`, `typography_zone`, `badge_placement`, `prompt_guidance`, `image_file`.
2. Buat `aios_v1/lib/marketing_styles.py`:
   - `list_poster_styles() -> list[dict]`: baca `styles.json` dinamis; validasi setiap `image_file` tetap di dalam direktori `references/` (`Path.resolve()` anti-traversal) dan ekstensinya lolos `IMAGE_EXTENSIONS`.
   - `list_poster_style_keys() -> list[str]`: helper ringkas daftar `key` valid (dipakai `tool_registry.py` dan `marketing_vision.py`).
   - `get_poster_style(style_key: str) -> dict | None`
   - `load_style_reference_image(style_key: str) -> dict`: kembalikan `{"bytes", "mime", "file_name", "style"}` setelah validasi `validate_image_magic_bytes`; lempar `WorkspaceError` / `ValueError` eksplisit jika tidak ditemukan atau rusak.
   - `format_poster_styles_prompt() -> str`: format ringkas *routing matrix* (`key`, `label`, `goal`, `best_for`, `avoid_when`) untuk `marketing-manager`.
   - `format_style_blueprint_prompt(style: dict) -> str`: format padat Blueprint Layout (`layout_pattern`, `product_placement`, `typography_zone`, `badge_placement`, `camera_angle`, `lighting`, `prompt_guidance`) untuk disisipkan ke prompt generator.

---

## Task 2 — Adapter `image_client.py` & Multi-Reference `marketing_poster_tool.py`

**File Target:**
- `aios_v1/lib/image_client.py`
- `aios_v1/lib/marketing_poster_tool.py`
- `aios_v1/tests/test_image_client.py`

**Rincian Implementasi:**
1. **`image_client.py::_call_cloudflare`:**
   - Terima `size` (`resolved_size`, mis. `"1024x1280"`), parse `width` & `height` (validasi integer `256–1920`, kelipatan 16).
   - Kirim `prompt`, `width`, `height`, dan `input_image_0..3` **selalu sebagai `multipart/form-data`** (termasuk bila `refs` kosong, misalnya dengan menempatkan field teks sebagai tuple `(None, str(val))` di `files=` atau memastikan multipart terpicu).
2. **`marketing_poster_tool.py::generate_marketing_poster`:**
   - Tambah parameter opsional `style_key: str | None = None` dan `style_reference_file_id: str | None = None`.
   - Guard eksplisit: jika `style_reference_file_id` diisi dan sama dengan `reference_file_id`, kembalikan `safe_error(..., "DUPLICATE_REFERENCE_IMAGE")`.
   - Resolusi `style_ref`:
     - Prioritas 1: `style_reference_file_id` → baca lewat `read_private_file_bytes(style_reference_file_id, conversation_id, user_id)`.
     - Prioritas 2: `style_key` → muat lewat `load_style_reference_image(style_key)`; jika tidak dikenal, kembalikan `safe_error(..., "STYLE_NOT_FOUND")` beserta daftar `style_key` tersedia.
   - Penyusunan `base_prompt` **satu kali sebelum loop retry**:
     - Jika `style_ref` ada: tentukan label referensi sesuai `get_image_config()["provider"]` (`image 0` / `image 1` untuk `cloudflare_workers_ai`; `first image` / `second image` untuk `agnes_ai` & `openai_compatible`), susun 1–2 kalimat positif murni di awal prompt (peran produk vs peran struktur/cahaya/komposisi + adaptasi alami ke `{aspect_ratio}` target), diikuti `clean_prompt`, lalu `format_style_blueprint_prompt(style)` bila dari katalog.
     - Saat retry, tempel `correction_notes` hanya di akhir `base_prompt` tanpa menggandakan blok multi-referensi.

---

## Task 3 — Rekomendasi Vision Opsi D (`marketing_vision.py`) & Kunci `enum` (`tool_registry.py`)

**File Target:**
- `aios_v1/lib/marketing_vision.py`
- `aios_v1/lib/tool_registry.py`
- `aios_v1/tests/test_marketing_vision.py`

**Rincian Implementasi:**
1. **`marketing_vision.py`:**
   - Bangun JSON schema secara dinamis (`_build_product_vision_schema()`) dengan tambahan field `recommended_styles` (`array` of `string`, `enum` diisi dinamis dari `list_poster_style_keys()` bila tidak kosong).
   - Sertakan ringkasan daftar gaya dinamis pada `_VISION_SYSTEM_PROMPT` agar model Vision merekomendasikan 2–3 `style_key` paling pas berdasarkan tampilan fisik produk.
   - Naikkan versi key cache Redis di `_vision_cache_key` menjadi `aios:marketing:vision:v2:{user}:{file_id}`.
   - Parse `recommended_styles` secara defensif (filter hanya key valid dari `list_poster_style_keys()`, maks 3) dan tampilkan di `format_product_vision_summary`.
2. **`tool_registry.py::get_tools_schema_for_worker`:**
   - Untuk `t_name == "generate_marketing_poster"` saat `"style_key" in parameters`, isi `parameters["style_key"]["enum"] = style_keys` secara dinamis dari `list_poster_style_keys()` (hanya bila `style_keys` tidak kosong — hindari `enum: []`).

---

## Task 4 — Prompt, SOP & Konteks Multi-Upload Marketing

**File Target:**
- `aios_v1/managers/base_manager.py`
- `aios_v1/plugin_manager/registry.py`
- `aios_v1/skills/marketing/marketing_manager/poster-campaign-workflow.md`
- `aios_v1/skills/marketing/poster_designer/poster-generation.md`

**Rincian Implementasi:**
1. **`base_manager.py::handle_stream`:**
   - Saat `self.branch.get("key") == "marketing"`, sisipkan `format_poster_styles_prompt()` ke `system_sections`.
   - Perjelas petunjuk konteks gambar saat terdapat >1 gambar unggahan (`upload`) agar `marketing-manager` membaca maksud pesan user untuk membedakan foto produk (`reference_file_id`) vs foto inspirasi gaya (`style_reference_file_id`).
2. **`registry.py`, `poster-campaign-workflow.md`, `poster-generation.md`:**
   - Hapus bias wajib `"podium"`.
   - Tambahkan panduan ringkas **7 Kategori Momentum** di Tahap 1 (`poster-campaign-workflow.md`).
   - Masukkan pemilihan gaya ke **Design Plan butir 4 (Konsep Visual Iklan)** — jaga **tetap 6 butir** agar kontrak `test_marketing_branch.py:442` utuh.
   - Terapkan alur 3 jalur (foto inspirasi user > gaya sesuai tujuan + 1 alternatif > tawarkan 2–3 opsi dari `recommended_styles`) serta aturan memilih `style_key` berbeda saat client meminta variasi baru pada revisi.
   - Perketat teks poster: headline 2–4 kata dikutip `"..."`, subteks/badge opsional 2–4 kata; pastikan 100% lulus cek *positive wording* (`test_marketing_branch.py:463-469`).

---

## Task 5 — Ketegasan Vision Verifier

**File Target:**
- `aios_v1/lib/marketing_verifier.py`
- `aios_v1/tests/test_marketing_verifier.py`

**Rincian Implementasi:**
1. Perbarui `_VERIFIER_SYSTEM_PROMPT` di `marketing_verifier.py`: tegaskan bahwa huruf kacau, terpotong, atau salah eja mencolok pada **headline utama / teks promosi yang diminta** wajib membuat `no_garbled_text = false` dan `passed = false` (tetap menerima 2 gambar: Foto produk asli + Poster hasil + Design Plan).
2. Pastikan `poster-designer` melaporkan kekurangan secara jujur dalam kalimat Indonesia natural bila pemeriksaan kualitas belum lolos.

---

## Task 6 — TDD, Verifikasi Penuh, Uji A/B & Sinkronisasi Docs

1. **Regression-Before-Fix (`aios-v16.localhost`):**
   - Tambah tes pada `test_image_client.py` (`width`/`height` + multipart bahkan saat `refs=[]`), `test_marketing_styles.py` *(baru: load dinamis, anti-traversal, magic-bytes)*, `test_marketing_branch.py` (`style_key` 2 `reference_images`, `enum` dinamis di schema tool, `STYLE_NOT_FOUND`, `DUPLICATE_REFERENCE_IMAGE`, isolasi `style_reference_file_id`, kontrak 6 butir & *positive wording*), `test_marketing_vision.py` (`recommended_styles` + cache `:v2`), dan `test_marketing_verifier.py`.
   - Jalankan sebelum perbaikan dan buktikan gagal pada kondisi yang diuji.
2. **Verifikasi Pasca-Edit Terakhir (`aios-v16.localhost`):**
   - `bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_marketing_styles`
   - `bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_image_client`
   - `bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_marketing_branch`
   - `bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_marketing_vision`
   - `bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_marketing_verifier`
   - Regresi: `test_marketing_config`, `test_workspace_images`, `test_marketing_domain`, `test_tool_execution_loop`.
   - `ruff check` pada seluruh file baru/tersentuh + `pytest -q` (suite statis).
3. **Uji A/B Live & Sinkronisasi Docs:**
   - Lakukan uji A/B singkat (1 foto produk sama: tanpa `style_key` vs dengan `style_key`) di Cloudflare & Agnes AI bersama user untuk memvalidasi ketajaman label & variasi layout.
   - Perbarui `docs/12-bidang-marketing.md`, `docs/superpowers/specs/2026-12-07-marketing-poster-design.md`, dan `worklog/status.md` sebelum commit lokal.

---

## Acceptance Criteria

- **C1:** `styles.json` menjadi satu-satunya sumber kebenaran 7 gaya + Blueprint Layout; anti-path-traversal & magic-bytes aktif (`test_marketing_styles`).
- **C2:** `_call_cloudflare` selalu mengirim `multipart/form-data` dengan `width`/`height` sesuai `aspect_ratio` (`test_image_client`).
- **C3:** `generate_marketing_poster` meneruskan 2 `reference_images`, memformat indeks sesuai provider, menolak `STYLE_NOT_FOUND` & `DUPLICATE_REFERENCE_IMAGE`, serta menjaga isolasi kepemilikan `style_reference_file_id` (`test_marketing_branch`).
- **C4:** `tool_registry.py` mengunci `style_key` via `enum` dinamis; `marketing_vision.py` mengembalikan `recommended_styles` valid dengan cache `:v2` (`test_marketing_branch`, `test_marketing_vision`).
- **C5:** Persona & SOP bebas bias `"podium"`, memuat 7 Momentum Tahap 1, Design Plan tetap 6 butir, dan lulus cek *positive wording* (`test_marketing_branch`).
- **C6:** Vision Verifier menggagalkan typo mencolok pada headline utama (`test_marketing_verifier`).
- **C7:** 7 *style-frame* lulus inspeksi visual user + uji A/B live membuktikan variasi layout meningkat tanpa merusak label produk.

---

## Sumber Resmi Eksternal
- Cloudflare Workers AI FLUX.2 [klein] 4B: `https://developers.cloudflare.com/changelog/post/2026-01-15-flux-2-klein-4b-workers-ai/`
- Cloudflare Workers AI FLUX.2 [klein] 9B (multi-reference `input_image_0`/`input_image_1`): `https://developers.cloudflare.com/changelog/post/2026-01-28-flux-2-klein-9b-workers-ai/`
- Black Forest Labs Overview FLUX.2: `https://docs.bfl.ml/flux_2/flux2_overview`
- Black Forest Labs Prompting Guide FLUX.2: `https://docs.bfl.ml/guides/prompting_guide_flux2`
- Black Forest Labs Multi-Reference Editing: `https://docs.bfl.ml/guides/prompting_editing_multi_reference`
- Black Forest Labs Pose & Layout Guidance: `https://docs.bfl.ai/guides/usecases_editing_controlnets`
- Black Forest Labs Style, Aesthetics & Text: `https://docs.bfl.ml/guides/prompting_unified_style`
