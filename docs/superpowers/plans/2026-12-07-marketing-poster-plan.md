# Implementation Plan — Bidang Marketing v1 (Pembuatan Gambar Post)

**Tanggal:** 2026-12-07  
**Design Spec Acuan:** `docs/superpowers/specs/2026-12-07-marketing-poster-design.md`  
**Target Repo:** `~/mybench-v16/apps/aios_v1` (branch `feat/plugin-mcp-manager`)  
**Site Pengujian Wajib:** `aios-v16.localhost` *(dilarang menjalankan `run-tests` di `aios-client1.localhost`)*

---

## Global Constraints (Wajib Dipatuhi di Semua Task)

1. **Permission Gate (`~/mybench-v16/AGENTS.md`):** Sebelum mengedit file apa pun atau menjalankan `bench migrate` / `bench run-tests`, wajib merangkum pemahaman + diskusi/klarifikasi dengan Ten terlebih dahulu, lalu tunggu persetujuan eksekusi eksplisit.
2. **Dilarang menyentuh `apps/frappe` atau `apps/erpnext`.**
3. **Nol DocType baru (D13 anti-bloat):** Semua config baru masuk ke Single DocType `AIOS Setting` yang sudah ada (menggunakan `Section Break` ala `orion_settings.json`).
4. **Nol dependency berat baru tanpa izin Ten:** Gunakan stdlib + `requests` / library yang sudah terpasang di environment bench (`pyproject.toml` tidak diubah tanpa izin).
5. **Jalur existing tetap utuh:** Cabang `sales` (termasuk `marketing-specialist`), `finance`, `accounting`, `purchasing`, Telegram Guest State Machine, dan larangan gambar Markdown (`md.disable('image')`) tidak boleh rusak atau dilonggarkan.
6. **Test discipline:** Semua tes backend memakai dummy/mock HTTP (tidak memanggil API eksternal sungguhan di unit test), tidak memanggil `db.commit()` langsung di file `test_*.py`, dan `ruff check` wajib 0 error pada semua file yang disentuh.
7. **Git:** Commit lokal per task setelah verifikasi lulus; **dilarang `git push`**.

---

## Task 1 — Pengelompokan `AIOS Setting` & Config Loaders

**Tujuan:** Merapikan `AIOS Setting` menjadi 4 grup `Section Break` (Company & Quota, Text LLM Configuration, Image Generation, Web Search) dan menyediakan loader config yang fail-explicit & aman.

**File Target:**
- `aios_v1/aios_v1/doctype/aios_setting/aios_setting.json`
- `aios_v1/lib/llm_client.py` (pastikan `get_llm_config()` tidak terpengaruh perubahan layout JSON)
- `aios_v1/lib/image_client.py` (buat `get_image_config()`)
- `aios_v1/lib/web_market_research.py` (buat `get_search_config()`)
- `aios_v1/tests/test_marketing_config.py` *(baru)*

**Langkah TDD:**
1. Tulis unit test di `test_marketing_config.py` untuk:
   - Schema JSON `aios_setting.json` memiliki 4 `Section Break` dan semua field `*_api_key` bertipe `Password`.
   - `get_image_config()` gagal eksplisit bila `image_provider`, `image_model`, atau `image_api_key` kosong; wajib `image_account_id` bila `image_provider == "cloudflare_workers_ai"`.
   - `get_search_config()` mengembalikan `None` (graceful) bila `search_provider` kosong.
2. Implementasikan perubahan `aios_setting.json` + loader.
3. Setelah approval migrate: jalankan `bench --site aios-v16.localhost migrate` lalu `bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_marketing_config`.

---

## Task 2 — Support Gambar Aman di Workspace (`workspace.py` & `api/chat.py`)

**Tujuan:** Mengizinkan upload & penyimpanan Private `File` bertipe `png`, `jpg`, `jpeg`, `webp` dengan validasi magic-bytes dan blokir SVG.

**File Target:**
- `aios_v1/lib/workspace.py`
- `aios_v1/api/chat.py`
- `aios_v1/tests/test_workspace_images.py` *(baru)*

**Langkah TDD:**
1. Tulis unit test di `test_workspace_images.py`:
   - Upload PNG/JPEG/WebP valid berhasil disimpan sebagai Private `File` terikat percakapan.
   - Upload `.svg` ditolak (`FORMAT_UNSUPPORTED`).
   - File `.png` berisi teks HTML/script (spoofed magic-bytes) ditolak (`INVALID_IMAGE_CONTENT`).
   - `read_private_file_bytes()` berhasil untuk pemilik percakapan dan ditolak untuk user lain.
2. Implementasikan `IMAGE_EXTENSIONS`, `_validate_image_magic_bytes()`, dan `read_private_file_bytes()` di `workspace.py`, lalu sambungkan validasi magic-bytes di `api/chat.py::upload_file`.
3. Jalankan `test_workspace_images` + tes workspace existing untuk memastikan nol regresi.

---

## Task 3 — Image Generation Client (`aios_v1/lib/image_client.py`)

**Tujuan:** Menyediakan adapter HTTP terisolasi untuk `agnes_ai`, `cloudflare_workers_ai`, dan `openai_compatible`.

**File Target:**
- `aios_v1/lib/image_client.py`
- `aios_v1/tests/test_image_client.py` *(baru)*

**Langkah TDD:**
1. Tulis unit test mock HTTP di `test_image_client.py`:
   - `agnes_ai`: mengirim JSON dengan `image: ["data:image/png;base64,..."]` di top-level dan `extra_body: {"response_format": ...}`; mem-parse hasil b64/URL menjadi raw bytes + mime.
   - `cloudflare_workers_ai`: mengirim `multipart/form-data` ke `/accounts/{account_id}/ai/run/{model}` dengan `input_image_0`.
   - `openai_compatible`: mengirim payload standar dan menangani error 4xx/5xx/timeout dengan `log_exception` + masking API key (API key tidak pernah muncul di pesan error/return).
2. Implementasikan ketiga adapter dan helper normalisasi response di `image_client.py`.
3. Jalankan `test_image_client`.

---

## Task 4 — Multimodal Vision Verifier (`llm_client.py` + `marketing_verifier.py`)

**Tujuan:** Memverifikasi hasil poster terhadap foto produk asli + Design Plan menggunakan `chat_completion` multimodal (`image_url`) dan JSON Schema ketat.

**File Target:**
- `aios_v1/lib/llm_client.py` *(verifikasi kompatibilitas `messages` multimodal + tes)*
- `aios_v1/lib/marketing_verifier.py` *(baru)*
- `aios_v1/tests/test_marketing_verifier.py` *(baru)*

**Langkah TDD:**
1. Tulis unit test di `test_marketing_verifier.py`:
   - Memverifikasi payload yang dikirim ke `chat_completion` memuat 2 blok `image_url` data URI (foto referensi + poster hasil) dan `response_format` JSON Schema (`passed`, `product_match`, `label_readable`, `no_garbled_text`, `issues`).
   - Kasus `passed=True` dan `passed=False` dengan daftar `issues`.
   - Kasus output non-JSON / error HTTP → fail-safe (`passed=False`, tercatat di `Error Log`, tidak crash).
   - Pemakaian token tercatat via jalur `AIOS Token Usage` (branch `marketing`, agent `marketing-verifier`).
2. Implementasikan `marketing_verifier.py`.
3. Jalankan `test_marketing_verifier` dan `test_llm_client`.

---

## Task 5 — Aktivasi `web_search` Optional-Graceful (`web_market_research.py`)

**Tujuan:** Mengaktifkan tool `web_search` berbasis config `AIOS Setting` agar `marketing-manager` bisa mencari momen/tren terkini secara live, namun tetap aman (SSRF/taint guard) dan graceful jika belum dikonfigurasi.

**File Target:**
- `aios_v1/lib/web_market_research.py`
- `aios_v1/tests/test_web_market_research.py` *(update/tambah test)*

**Langkah TDD:**
1. Tulis unit test untuk:
   - `search_provider` kosong → mengembalikan respons aman (`SEARCH_PROVIDER_NOT_CONFIGURED`) tanpa exception.
   - `search_provider` terisi (mock HTTP) → mengembalikan daftar ringkas `{title, url, snippet}` yang dibatasi jumlah & panjang teksnya.
   - Taint guard (`is_session_sensitive_tainted`) tetap memblokir bila sesi terkontaminasi data sensitif.
   - API key ter-masking bila terjadi error HTTP.
2. Implementasikan pemanggilan provider search di `web_market_research.py`.
3. Jalankan `test_web_market_research`.

---

## Task 6 — Cabang `marketing`, Agent, Skill SOP, & Tool `generate_marketing_poster`

**Tujuan:** Membuka cabang ke-5 `marketing` dan seluruh alur kerja 4 tahap (ide → foto + Design Plan → gate approval → generate + Vision Verifier + simpan Private `File`).

**File Target:**
- `aios_v1/lib/branch_activation.py` (tambah `"marketing"` ke `ACTIVATABLE_BRANCHES`; pastikan `LEGACY_DEFAULT_BRANCHES` tetap 4 cabang lama agar site existing tidak tiba-tiba menyalakan Marketing tanpa izin operator)
- `aios_v1/plugin_manager/registry.py` (tambah definisi branch `marketing`, `marketing-manager`, `poster-designer`, dan update `_ACTIVATABLE_BRANCHES`)
- `aios_v1/skills/marketing/` *(file SOP Markdown untuk `marketing-manager` dan `poster-designer`)*
- `aios_v1/lib/marketing_poster_tool.py` *(baru — tool `generate_marketing_poster`)*
- `aios_v1/managers/base_manager.py` *(cek bagaimana lampiran gambar percakapan/file_id tersedia di konteks agent & bagaimana artifact `FILE` dari tool diteruskan ke stream SSE — baca utuh dulu sebelum edit)*
- `aios_v1/tests/test_marketing_branch.py` *(baru)*

**Langkah TDD:**
1. Tulis unit test di `test_marketing_branch.py`:
   - Cabang `marketing` fail-closed saat tidak aktif, muncul & aktif saat dinyalakan di `AIOS Branch Activation`, dan tidak mengganggu `marketing-specialist` di `sales`.
   - `generate_marketing_poster` menolak bila `approved_by_user` tidak `True`.
   - `generate_marketing_poster` memanggil `generate_image` → `verify_poster`; saat gagal verifikasi melakukan retry maks 2x dengan menyertakan `issues`; menyimpan hasil ke Private `File` dan mengembalikan payload artifact `FILE`.
2. Implementasikan modul, registry, skill SOP, dan wiring tool.
3. Jalankan `test_marketing_branch` + tes aktivasi cabang existing (`test_branch_activation*`, `test_plugin_manager`).

---

## Task 7 — Backend Domain Marketing & Galeri Poster (`desktop_domains.py` & `api/desktop.py`)

**Tujuan:** Mendaftarkan beranda ringan `marketing` di Desk yang tunduk ke `AIOS Branch Activation` (D6) dan menyediakan daftar poster gambar milik user aktif di cabang `marketing`.

**File Target:**
- `aios_v1/lib/desktop_domains.py`
- `aios_v1/api/desktop.py` (atau `api/chat.py` / `workspace.py` — reuse `list_my_files` bila sudah cukup agar tidak menambah endpoint baru yang tidak perlu)
- `aios_v1/tests/test_marketing_domain.py` *(baru)*

**Langkah TDD:**
1. Tulis unit test:
   - Domain `marketing` muncul di `bootstrap`/katalog domain saat cabang `marketing` aktif, dan hilang/ditolak saat mati.
   - Daftar poster hanya mengembalikan Private `File` gambar milik user aktif dari percakapan cabang `marketing`.
2. Implementasikan registrasi domain `marketing` dan proyeksi galeri.
3. Jalankan `test_marketing_domain` + tes domain Desk existing.

---

## Task 8 — Frontend Ekasa Desk (Upload, Preview Chat, `ArtifactWindow`, & Beranda Marketing)

**Tujuan:** Menyelesaikan pengalaman visual end-to-end di Ekasa Desk tanpa melonggarkan `md.disable('image')`.

**File Target:**
- `frontend/src/components/agent/AgentPanel.vue` (accept file gambar + render kartu thumbnail preview untuk artifact `FILE` bertipe gambar)
- `frontend/src/components/windows/ArtifactWindow.vue` (tambah `mode === 'image'` untuk pratinjau penuh + unduh)
- `frontend/src/components/domain/DomainWindow.vue` (render Galeri Poster + tombol "Buat Poster Baru" saat `domainKey === 'marketing'`)
- `frontend/src/types/` *(jika perlu memperluas tipe format gambar)*

**Verifikasi:**
- `cd apps/aios_v1/frontend && npm run build` + type check (sesuai script di `frontend/package.json`) harus bersih tanpa error.
- Cek manual di browser/Desk: upload foto produk → diskusi ide → Design Plan → setuju → thumbnail poster muncul di chat → klik buka penuh di `ArtifactWindow` → cek Galeri di Beranda Marketing.

---

## Review Focus (Untuk `/ponytail-review` & `/security-audit` Setelah Implementasi)
1. Validasi magic-bytes upload gambar & blokir SVG (tidak ada jalur XSS).
2. `md.disable('image')` tetap utuh — preview poster hanya lewat komponen Vue terautentikasi dari `Private File`.
3. Isolasi kepemilikan `Private File` lintas user pada `read_private_file_bytes` dan Galeri Poster.
4. Masking `image_api_key` & `search_api_key` di seluruh jalur `except` / `Error Log`.
5. `LEGACY_DEFAULT_BRANCHES` tetap 4 cabang agar upgrade tidak menyalakan `marketing` secara diam-diam pada site klien yang belum berlangganan.
