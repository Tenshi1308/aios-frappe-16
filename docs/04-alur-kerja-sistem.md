# 04 — Alur Kerja Sistem (End-to-End Workflows)

Dokumen ini menggambarkan 7 alur kerja utama di dalam AIOS V1 dari awal pendaftaran pengguna hingga eksekusi kolaborasi agen, persetujuan transaksi di ERPNext, pengelolaan lintas site dari Developer Control Plane, dan pembacaan modul di desktop. Setiap alur disajikan dalam bentuk diagram **Mermaid** sekaligus **rincian langkah teknis bernomor** agar mudah dibaca manusia maupun diproses oleh AI agent.

---

## Alur 1 — *Self-Service Registration* (`/register` — *Pending Provisioning*) & Aktivasi User via Control Plane

Karena arsitektur multi-tenant AIOS V1 adalah **`1 Client = 1 Site`** (setiap perusahaan klien memiliki *instance site* dan database tersendiri), pendaftaran mandiri di halaman web tidak langsung membuat `Company` dadakan, `User`, atau *auto-login*. Pendaftar dicatat sebagai **`Lead`** bawaan ERPNext (`utm_source` = "AIOS Signup") di **site developer**, karena site klien belum ada. **Pembuatan site, aktivasi akun, dan penerbitan tautan set-password dilakukan oleh `AIOS Admin`** (Alur 6), bukan oleh operator di site klien. Urutan lengkapnya ada di `docs/00` §1.1 *Flow Utama*.

```mermaid
sequenceDiagram
    actor Klien as Calon Klien (Pebisnis)
    participant UI as Registration UI (/register)
    participant API as AIOS Registration API (auth.py)
    participant DB as Frappe Lead DocType (site developer)
    participant CP as Developer Control Plane (AIOS Admin)

    Klien->>UI: Isi Nama Lengkap, Email, Nama Perusahaan (tanpa password & negara)
    UI->>API: POST /api/method/aios_v1.auth.register_account
    Note over API: Guard: tolak bila site_config aios_site_role != "developer"
    API->>DB: Buat "Lead" (lead_name, email_id, company_name, country="Indonesia", utm_source="AIOS Signup")
    DB-->>API: Lead tersimpan (tanpa User, tanpa email, tanpa sesi login)
    API-->>UI: Return { status: "PENDING_PROVISIONING" }
    UI-->>Klien: Tampilkan Layar "Pendaftaran Diterima — Menunggu Persetujuan Admin"
    Note over CP: AIOS Admin melihat antrean pendaftaran<br/>lintas site di dashboard control plane,<br/>lalu menyetujui / menolak (Alur 6)
```

### Rincian Langkah Alur 1:
1. **Input Registrasi Mandiri:** Calon klien mengisi 3 field: Nama Lengkap, Email, dan Nama Perusahaan/PT pada halaman `/register`. **Tanpa password** (dibuat saat aktivasi) dan **tanpa pilihan negara** (default Indonesia).
2. **Validasi & Proteksi Enumerasi:** Endpoint registrasi (`@frappe.whitelist(allow_guest=True, methods=["POST"])` + `@rate_limit`) memvalidasi input dan menerapkan respons seragam agar tidak dapat disalahgunakan untuk enumerasi email. `Lead.validate` bawaan ERPNext menolak email duplikat (`check_email_id_is_unique`); error itu ditangkap, dicatat lewat `frappe.log_error`, dan respons tetap seragam. Endpoint **menolak** request bila `frappe.conf.aios_site_role != "developer"` agar `Lead` tidak pernah tercipta di site klien.
3. **Penyimpanan `Lead`:** Sistem membuat `Lead` bawaan ERPNext (`lead_name`, `email_id`, `company_name`, `country="Indonesia"`, `utm_source = "AIOS Signup"`) dengan `ignore_permissions`. Sistem **tidak** membuat `User`, `AIOS Tenant`, `Company`, atau sesi login, dan **tidak** mengirim email apa pun.
4. **Tampilan Menunggu Persetujuan:** UI menampilkan bahwa pendaftaran diterima dan menunggu konfirmasi `AIOS Admin`. Teks tidak menjanjikan email otomatis.
5. **Penyiapan Site (manual):** `AIOS Admin` melihat `Lead` di tab "Pendaftar" (control plane), lalu menyiapkan site klien mengikuti Alur 6 §6.0. Setup wizard dijalankan dengan `email` + `full_name` dari `Lead`, **tanpa `password`**; hook resmi `setup_wizard_complete` memasang `AIOS Client Profile`, mencabut `System Manager`, dan menyetel `aios_status = "Pending Provisioning"` (otomatis `enabled = 0` via `User.validate`, sehingga `/login` standar tertutup). **Keputusan #7:** Frappe `create_or_update_user` menempelkan SEMUA Role ke user pertama wizard, termasuk `AIOS Channel Receiver` / `AIOS Client Owner`. Intervensi `strip_wizard_channel_roles` (`aios_v1/setup.py`) memakai primitif resmi `frappe.flags.in_setup_wizard` untuk mencabut Role/Role Profile channel dari user BARU itu sebelum `User.validate` berjalan, agar wizard tidak ditolak validasi #7; role channel tetap baru dipasang pada langkah 7 §6.0 (aktivasi; Flow Utama langkah 4) atau di luar Flow Utama lewat menu **Penerima Kanal**.
6. **Aktivasi via Control Plane:** `AIOS Admin` menetapkan `aios_persona` (`executive`, `finance`, `sales`, `accounting`, `purchasing`, `operations`, `system`; `setup.py:20`), lalu Control API *site* klien memeriksa plafon `AIOS Setting.max_users`, menyetel `User.aios_status = "Active"` (otomatis `User.enabled = 1`), memasang `AIOS Client Owner Profile` (+ `AIOS Client Profile`) bila site belum memiliki `AIOS Client Owner` aktif, dan menerbitkan tautan `/update-password?key=...` sekali pakai (dinormalisasi `_normalize_invitation_url` tanpa port backend: memakai `aios_public_url` bila diset, membuang port selain 80/443 di produksi, atau mengembalikan URL relatif `/update-password?key=...` di dev). Tautan dikirim `AIOS Admin` secara manual (WhatsApp/Telegram/email sendiri); client membuat **password sendiri** lewat halaman `/update-password` di Ekasa Desk (`UpdatePasswordView.vue`, memanggil endpoint resmi Frappe `update_password`), lalu login. Pemilik klien (`AIOS Client Owner`) selanjutnya dapat mengatur penerima notifikasi kanal dan menambah staf ke-2 dst secara mandiri lewat jendela `Pengaturan` (`Penerima Kanal` & `Kelola Staf`). *(Catatan desain: tampilan default client adalah **Finto Desk / Finto OS** dengan opsi klasik **Ekasa Desk** di Pengaturan → Desain.)*

### Model Penyajian Ekasa Desk

Ekasa Desk (`frontend/`) adalah aplikasi Vite yang berjalan **terpisah**
dari site Frappe. Ia tidak di-build ke `aios_v1/public/` dan tidak
dilayani sebagai halaman www Frappe.

**Satu proses frontend melayani semua site klien.** Pemilihan site
dilakukan oleh Frappe dari `Host` header request — mekanisme resmi
Frappe (lihat docs.frappe.io Sites § Site Resolution). Karena itu:

- Akses dev memakai `<site>.localhost:<port>`, bukan `localhost:<port>`.
  Contoh: `aios-client1.localhost:5173`.
- Proxy Vite **tidak boleh menimpa** `Host` header. Override Host membuat
  semua request dilayani sebagai satu site saja, sehingga registrasi
  client masuk ke site yang salah.
- `X-Frappe-Site-Name` adalah header resmi Frappe alternatif bila Host
  tidak bisa dipakai (mis. reverse proxy yang mengganti Host).
- **Deteksi Peran Site Frontend:** Frontend mendeteksi peran site saat `boot()` via endpoint publik hanya-baca `aios_v1.auth.get_registration_status`. Pada site client, tombol "Daftar" disembunyikan (`v-if="session.canRegister"`) dan akses langsung `/register` dialihkan ke `/lock`.

Konsekuensi alur: pendaftaran mandiri hanya dapat dilakukan di site developer (`/register`). `register_account()` membuat `Lead` bawaan ERPNext di site developer (tanpa membuat `User`), yang langsung terlihat oleh admin di tab "Pendaftar" (`signup_leads()`) di Developer Control Plane. Pada site client, registrasi mandiri ditutup dan dialihkan ke login.

Target backend dan port dev dibaca dari environment (`VITE_BACKEND_TARGET`,
`VITE_DEV_PORT`) — lihat `frontend/.env.example`. Tanpa nilai itu, dev
server gagal start secara eksplisit.

---

## Alur 2 — Konfigurasi Provider, Model Routing, Plugin, & Kuota `User` dari Control Plane

Operator (`AIOS Admin` di Developer Control Plane) mengatur mesin kecerdasan dan kapabilitas tool **sekali untuk semua site klien**. **UI dan sumber kebenaran ada di control plane; konfigurasi disalin ke tiap site klien** (`AIOS LLM Provider`, `AIOS Agent Model Route`, `AIOS Plugin`) — control plane juga menyimpan registry site + kredensial Control API (`docs/03` §1.4).

> **`AIOS Setting` bukan bagian dari alur ini — kecuali field model.** `default_company` diisi `Administrator` saat *site* disiapkan (`docs/03` §1.3). `company_context_persona` dapat diisi saat setup atau dikelola mandiri oleh **`AIOS Client Owner` aktif** dari Ekasa Desk (jendela Pengaturan → Personalisasi: dapat dibaca staf secara read-only, tetapi penyuntingan dan penyimpanan khusus `AIOS Client Owner` aktif lewat endpoint sempit `POST save_company_persona`). Field model (`base_url`, `api_key`, `model_name`, `temperature`) disalin dari control plane lewat endpoint sync.

> **Catatan PoC:** alur provider + routing per agen di bawah adalah **target H1 yang ditunda** (`docs/00` §2.3). Pada PoC, model LLM tunggal disalin dari control plane ke `AIOS Setting` site klien (`base_url`, `api_key`, `model_name`, `temperature`); `AIOS LLM Provider` dan `AIOS Agent Model Route` belum ada. Plugin (`AIOS Plugin`) juga baru ada di H2.

```mermaid
flowchart TD
    Admin["AIOS Admin (Developer Control Plane)"] --> Prov["1. Konfigurasi Provider LLM (AIOS LLM Provider di site developer)"]
    Prov --> ProvDetail["Tambah/Ubah Provider (OpenRouter, OpenAI, Anthropic, Gemini, dll.)\nSimpan Base URL, API Key (Password Terenkripsi), & Tarif Token"]
    ProvDetail --> Route["2. Pemetaan Model per Agen (AIOS Agent Model Route di site developer)"]
    Route --> RouteOrch["Set Model Orchestrator (route_key unik):\n- Finance Manager, Sales Manager\n- Accounting Manager, Purchasing Manager (baca-saja)"]
    Route --> RouteSub["Set Model per Sub-Agent (divalidasi ke registry.py):\n- CFO, Financial Analyst, Treasurer, Budgeting, Finance Staff\n- Sales Rep, Sales Analyst, Customer Service, Marketing"]
    RouteOrch --> Plugin["3. Manajemen Plugin & MCP (AIOS Plugin di site developer)"]
    RouteSub --> Plugin
    Plugin --> PluginBuiltIn["Toggle On/Off Built-in Default Plugins\n(ERPNext Core, Financial Reports, Action Drafts, Quant Calc, Doc Intel, Artifact Builder, Web Research)"]
    Plugin --> PluginExt["Install / Sambungkan External MCP Server\n& Atur Role-Scoping via Child Table AIOS Plugin Scope"]
    PluginBuiltIn --> Quota["4. Manajemen User & Hierarchical Token Quota (via Control API)"]
    PluginExt --> Quota
    Quota --> QuotaDetail["Aktifkan/suspend aios_status per User (via Control API)\nAIOS Setting (default_company) diisi Administrator saat provisioning; kuota token = site-level"]
```

### Rincian Langkah Alur 2:
1. **Pendaftaran Provider LLM (`AIOS LLM Provider`):** `AIOS Admin` menambahkan satu atau beberapa provider LLM dari UI control plane, mengisi `base_url`, `api_key` (field `Password` terenkripsi Frappe), daftar model, serta tarif token per model. Data ini tinggal di site developer sebagai sumber kebenaran dan disalin ke tiap site klien lewat Control API.
2. **Pemetaan Model per Peran Agen (`AIOS Agent Model Route`):** `AIOS Admin` memilih provider dan model spesifik untuk masing-masing **Orchestrator / Branch Manager** (`Finance Manager`, `Sales Manager`, `Accounting Manager`, `Purchasing Manager`) maupun setiap **Sub-Agent** (`cfo`, `financial-analyst`, `treasurer`, `budgeting-staff`, `finance-staff`, `sales-representative`, `sales-data-analyst`, `customer-service`, `marketing-specialist`), dengan `route_key` unik dan validasi nama agen ke `registry.py`. Konfigurasi ini global; tidak ada pemilihan per site maupun per user.
3. **Kontrak *Fail-Loudly* (Zero Default Hardcode):** Bila ada agen yang dipanggil tetapi belum memiliki rute model aktif di database site developer, sistem langsung menghentikan eksekusi secara eksplisit (`frappe.throw`), mencatat ke `Error Log`, dan tidak pernah jatuh ke model default hardcoded.
4. **Pengaturan Plugin & MCP (`AIOS Plugin`):** `AIOS Admin` mengaktifkan/menonaktifkan *Built-in Default Plugins* maupun menyambungkan server MCP eksternal, serta mengatur hak akses plugin per cabang/sub-agent (*Least Privilege*). Konfigurasi ini global dan disalin ke tiap site klien; **hak efektifnya per site digerbang aktivasi cabang per-client (D12)** — `_plugin_scope_allows` menolak bila cabang worker tidak aktif untuk site tersebut (`lib/tool_registry.py:233`, sumber: DocType `AIOS Branch Activation`, `docs/03` §1.5).
5. **Manajemen Status & Pemakaian Token per `User`:** `AIOS Admin` memantau konsumsi token tiap pengguna (`User.aios_tokens_used` & log `AIOS Token Usage`), lalu mengubah `User.aios_status` (`Active` / `Suspended`) per individu — lewat endpoint Control API dengan token `AIOS Control`, bukan login Desk di site klien. Kuota token berlaku site-level (`AIOS Setting.site_token_limit`); tidak ada plafon per user.

---

## Alur 3 — Autentikasi Sesi, Guard 3 Lapis `aios_status`, Bootstrap CSRF, & Routing Peran

```mermaid
sequenceDiagram
    actor User as Pengguna (Admin / Klien)
    participant UI as Frontend Login UI
    participant FrappeAuth as Frappe Auth (authenticate + on_login + auth_hooks)
    participant CtxAPI as get_session_context (Whitelist)

    User->>UI: Masukkan Email & Password
    UI->>FrappeAuth: POST /api/method/login
    FrappeAuth->>FrappeAuth: 1. Cek User.enabled == 1 (auth.py:286)<br/>2. Hook on_login & auth_hooks cek db.get_value("User", user, "aios_status") == "Active"
    alt enabled == 0 atau aios_status != "Active" (termasuk kosong/None)
        FrappeAuth-->>UI: Tolak Login (AuthenticationError "Invalid login credentials" — Tidak Ada Sesi Terbentuk)
    else enabled == 1 dan aios_status == "Active"
        FrappeAuth-->>UI: Set Cookie sid (HttpOnly, SameSite=Lax)
        UI->>CtxAPI: GET /api/method/aios_v1.setup.get_session_context
        CtxAPI->>CtxAPI: Panggil frappe.sessions.get_csrf_token()
        CtxAPI->>CtxAPI: Baca Role (AIOS Admin vs AIOS Client), User Quota, & Default Company Site
        CtxAPI-->>UI: Return { user, roles, aios_persona, token_limit, tokens_used, company, csrf_token }
        alt Role == AIOS Admin (site developer saja)
            UI-->>User: Render Developer Control Plane (Registry Site, Undangan, Kuota, Monitoring)
        else Role == AIOS Client
            UI-->>User: Render Ekasa Desk (Flow Utama langkah 6 — desktop OS: taskbar, panel agent, jendela modul)
        end
    end
```

### Rincian Langkah Alur 3:
1. **Login Standar Frappe + Guard 3 Lapis (`enabled`, `on_login`, `auth_hooks`):**
   - `LoginManager.authenticate()` (`frappe/auth.py:286`) menolak user bila `enabled == 0`.
   - Hook `on_login` (`frappe/auth.py:172`, dijalankan sebelum `make_session()`) dan `auth_hooks` (`frappe/auth.py:750`, dijalankan di setiap request) memeriksa `frappe.db.get_value("User", user, "aios_status")` secara langsung dari DB (tanpa cache). Jika nilainya bukan `"Active"` (termasuk nilai kosong/`None`), request langsung dihentikan dengan `frappe.AuthenticationError` — `on_login` melempar pesan seragam `"Invalid login credentials"` untuk mencegah enumerasi akun.
2. **Penerbitan Cookie Sesi (`sid`):** Jika aktif, Frappe membuat sesi di Redis dan mengirimkan cookie `sid` (`HttpOnly`, `SameSite=Lax`).
3. **Bootstrap Sesi & Token CSRF (`get_session_context`):** Frontend memanggil endpoint `@frappe.whitelist()` `get_session_context()` yang mengeksekusi `frappe.sessions.get_csrf_token()` untuk men-generate token di Redis sekaligus mengembalikannya ke frontend bersama informasi `roles`, `aios_persona`, `aios_tokens_used`, dan `default_company` site.
4. **Pemisahan Peran Berbasis Role:**
   - Jika pengguna memiliki role `AIOS Admin` (hanya ada di *site developer*), aplikasi mengarahkan ke **Developer Control Plane**.
   - Jika pengguna memiliki role `AIOS Client`, aplikasi mengarahkan ke **Ekasa Desk** — desktop OS dengan panel agent dan jendela modul (`docs/08`).
   - Role `AIOS Control` **tidak pernah login sebagai manusia**; ia hanya dipakai endpoint Control API dengan token layanan.
5. **Penegakan CSRF:** Seluruh request tulis (`POST`/`PUT`/`DELETE`) berikutnya dari frontend yang sudah login / memiliki token wajib menyertakan header `X-Frappe-CSRF-Token`. Untuk endpoint guest pra-login (`/update-password`, `login`, `register_account`), frontend mengirim request secara kondisional tanpa header CSRF bila belum ada sesi/token. CSRF divalidasi resmi oleh Frappe (`frappe/auth.py::validate_csrf_token`); token dibootstrap lewat `get_session_context` (`frappe.sessions.get_csrf_token()`).

> **Kontrak API seluruh rute (Fase 1, 12 Nov 2026, keputusan Ten — diperbarui ke baseline AST 72 endpoint per 30 Nov 2026: `61` `@frappe.whitelist` + `11` `@_safe_api_errors` di `desktop.py`, ditambah `report_guard.py` via `override_whitelisted_methods`, menggantikan catatan awal `17 method` Fase 1):** Tidak hanya login — **seluruh rute API kustom AIOS** kini memakai `@frappe.whitelist()` resmi di `/api/method/aios_v1.api.<module>.<method>`, sehingga sesi (`sid`), routing, dan permission sepenuhnya oleh framework. Dispatcher kustom (`api/dispatcher.py`), `lib/auth.py`, hook `before_request` (`hooks.py`), cookie `aios_session`, `cookie_to_set/clear`, dan `add_cors_headers` manual **dihapus**.
> - **Guest → 403** (`frappe.PermissionError` lewat `is_whitelisted`), bukan 401 dari dispatcher lama. Semua `POST` terautentikasi wajib `X-Frappe-CSRF-Token` (endpoint guest pra-login seperti `/update-password`, `login`, `register_account` dikirim kondisional tanpa token bila belum login).
> - **Logout** memakai `/api/method/logout` bawaan Frappe, bukan `/api/auth/logout`; saat logout, frontend mereset seluruh store Pinia sesi (`useChatStore().resetSessionState()`, `useModulesStore().$reset()`, `useBranchesStore().$reset()`, `useUiStore().$reset()`) dan `useWindowManager().reset()` (catatan: `usePetStore` belum ikut ter-reset).
> - **Enam rute legacy dihapus tanpa pengganti:** `api/auth/me`, `api/auth/login`, `api/auth/register`, `api/payment/status`, `api/payment/checkout`, `api/connector/health`.
> - **Peta rute baru:** `aios_v1.api.branches.list_branches` (→ `/api/branches`); `aios_v1.api.monitoring.usage_summary | usage_by_company | usage_by_branch` (→ `/api/monitoring/usage*`; `usage_by_company` dan `usage_by_branch` memanggil `_require_client_user` yang mewajibkan `company_id` non-kosong (`ValidationError`) serta `User` ber-role `AIOS Client` (`DoesNotExistError`) **tanpa fallback `clients[0]`**); `aios_v1.api.chat.parse_pdf | upload_file | list_conversations | get_conversation | stream_chat` (→ `/api/chat/*`, termasuk SSE `/api/chat/<branch>/stream` → `stream_chat`); `aios_v1.api.connector.list_threads | list_flags | close_flag | list_orders | review_order | create_link_token | get_link_status | unlink_telegram` (→ `/api/connector/*`). URL lama `/api/branches`, `/api/monitoring/*`, `/api/chat/*`, `/api/connector/*` tidak ada lagi.
> - **SSE** `stream_chat` mengembalikan `werkzeug.wrappers.Response` ber-generator lewat *Response passthrough* resmi Frappe, dengan header `Cache-Control: no-cache, no-transform`, `Connection: keep-alive`, `X-Accel-Buffering: no`; generator commit sendiri.
> - **Monitoring gate** memakai `_is_admin` (`aios_v1/permissions.py`) = Administrator + role `AIOS Admin`; **System Manager tidak lagi diizinkan** (pengetatan).
> - **CORS** manual dihapus; lintas-origin produksi memakai `allow_cors` resmi di `site_config` (saat ini hanya origin DEV `http://localhost:5173` & `http://aios-client1.localhost:5173`; domain produksi belum ada — `bench set-config` dijalankan Ten di environment writable).

---

## Alur 4 — Eksekusi Tugas, Delegasi Agen (*Live Agent Trace*), Kolaborasi Lintas Divisi, & Artefak Desktop

Alur ini terjadi ketika pengguna klien meminta analisis atau pekerjaan lintas peran (misalnya meminta evaluasi pesanan pelanggan sekaligus analisis arus kas dan pembuatan laporan Excel/grafik).

```mermaid
sequenceDiagram
    actor Client as AIOS Client (Pebisnis)
    participant UI as Ekasa Desk (panel agent + jendela)
    participant Orch as Orchestrator (Finance / Sales Manager)
    participant Sub as Sub-Agent Spesialis (mis. Treasurer / Sales Analyst)
    participant Swarm as Swarm Router (Lintas Divisi Sales <-> Finance)
    participant Tool as Plugin / Tool Executor (Scoped by Site Company)
    participant ERP as ERPNext Database & Query Reports

    Client->>UI: Kirim instruksi kerja di Cabang Sales / Finance
    UI->>Orch: POST /api/method/aios_v1.api.chat.stream_chat (SSE + Header X-Frappe-CSRF-Token)
    Orch->>Orch: Verifikasi kepemilikan Conversation (conv.user == session.user), Cek Site Token Quota, baca satu model AIOS Setting
    
    opt Delegasi ke Sub-Agent di Divisi yang Sama (MAX_DELEGATION_DEPTH = 2)
        Orch-->>UI: Backend SSE [trace_delegate_start] (tampilan di #12)
        Orch->>Sub: Kirim Task Instruction & Context
        Sub-->>UI: Backend SSE [trace_subagent_prompt] (tampilan di #12)
        Sub->>Tool: Panggil Plugin (mis. erpnext-financial-reports / quant-calculator)
        Sub-->>UI: Backend SSE [trace_subagent_tool] (tampilan di #12)
        Tool->>Tool: Injeksi paksa Company aktif dari get_single_value("AIOS Setting", "default_company")
        Tool->>ERP: Eksekusi Query Report / get_list / get_doc(..., check_permission="read")
        ERP-->>Tool: Data Akuntansi / Penjualan Aktual
        Tool-->>Sub: Hasil JSON Tervalidasi
        Sub-->>UI: Backend SSE [trace_subagent_result] (tampilan di #12)
        Sub-->>Orch: Kembalikan Analisis Spesialis + Akumulasi Token Usage
    end

    opt Konsultasi Lintas Divisi — H4 fase 2
        Orch->>Swarm: route_message(from="sales", to="finance", type="consultation")
        Swarm->>Sub: Handler Finance/Sales read-only dengan company site-level
        Sub-->>Swarm: Status Plafon Kredit & Piutang Pelanggan Aktual
        Swarm-->>Orch: Hasil konsultasi + Task Ledger
        Orch-->>UI: Backend SSE [trace_cross_branch] setelah hasil tool
    end

    opt Approval Card — H4 fase 2
        Orch->>DraftMgr: Panggil erpnext_action_draft_create
        DraftMgr-->>UI: SSE [artifact_created: APPROVAL_CARD]
    end

    opt File / Workspace — H5
        Orch->>Tool: Panggil workspace-artifact-builder (Buat Chart / Laporan / Private File .xlsx)
        Tool-->>UI: SSE [artifact_created] untuk file privat (implementasi H5)
    end

    Orch-->>UI: Stream Jawaban Sintesis Akhir + Atomic SQL Increment User.aios_tokens_used & Insert AIOS Token Usage
```

### Rincian Langkah Alur 4:
1. **Verifikasi Awal Request (`stream_chat`):** Saat klien mengirim pesan lewat `POST /api/method/aios_v1.api.chat.stream_chat` (SSE; `@frappe.whitelist`, wajib sesi — **Guest → 403** — dan header `X-Frappe-CSRF-Token`), sistem memverifikasi kepemilikan `AIOS Conversation` terhadap `frappe.session.user` aktif, memastikan `User.aios_status == "Active"`, memeriksa sisa kuota token site (`AIOS Setting.site_tokens_used < site_token_limit`; `0` = tanpa plafon), dan mengambil konfigurasi model. Request dapat menyertakan `new_conversation=true` untuk memulai sesi baru: server membuat `AIOS Conversation` baru atas nama user dan mengabaikan `conversation_id` lama. Tanpa flag, `conversation_id` yang ada dipakai; bila tidak ada, server memakai percakapan terakhir branch atau membuat baru. Daftar riwayat (`list_conversations`) dibatasi `MAX_CONVERSATIONS_LIMIT = 20` per halaman (`offset` maks `10_000`, `has_more`) untuk mendukung *infinite scroll* di sidebar. Ringkasan sesi oleh *Context Compactor* (`format_session_summary_message`) disisipkan sebagai `role: "user"` bertanda `[UNTRUSTED_SESSION_SUMMARY]` (dengan pesan dibungkus `[UNTRUSTED_CONVERSATION_DATA]`), bukan `role: "system"`. **PoC memakai satu model dari `AIOS Setting`** (`base_url`, `model_name`, `temperature`); `AIOS Agent Model Route` adalah target H1 yang ditunda (`docs/00` §2.3) dan belum dipakai.
2. **Perakitan Prompt Berlapis & Skema Plugin:** Sistem merakit System Prompt (`AIOS_ETHOS` + instruksi `Anti-Prompt-Injection` + Identitas/SOP peran + `AIOS Setting.company_context_persona` + `User.aios_persona` + `User.aios_persona_context` — di mana `company_context_persona` dapat dibaca di Ekasa Desk dan disunting/disimpan khusus oleh `AIOS Client Owner` aktif lewat jendela Pengaturan → Personalisasi) dan hanya menyertakan skema tool yang diizinkan untuk peran tersebut (`orchestrator_delegate_to_subagent` hanya diberikan ke Orchestrator agar Sub-Agent tidak dapat mendelegasikan ulang tanpa batas, sedangkan `get_tools_schema_for_worker` mengecualikan skema `mcp__*` bila `read_only`, `is_guest`, atau `is_telegram`). **DocType `AIOS Plugin` baru dibuat di H2** (`docs/06`); `#8` belum memakainya. Pada `#8` skema tool diambil dari registry plugin bawaan (`aios_v1/lib/tool_registry.py`).
3. **Delegasi Sub-Agent Nyata & 5 Event Kanonik *Live Agent Trace*:**
   - PoC memakai satu model dari `AIOS Setting`; routing model per-agent melalui `AIOS Agent Model Route` adalah target H1 yang ditunda. H4 mengirim empat event trace delegasi dan `trace_cross_branch` lewat SSE backend. UI Live Agent Trace dikerjakan di #12 (`docs/08` §3).
   - Sub-Agent yang ditunjuk benar-benar dieksekusi dengan model dan daftar tool spesifik miliknya (`_run_subagent` meneruskan `user=user` ke `get_tools_schema_for_worker` dan menyetel `frappe.set_user(user)` selama `execute_tool()`, lalu memulihkannya di `finally`). Seluruh hasil eksekusi tool di ketiga loop tool-call dibungkus penanda `[UNTRUSTED_TOOL_DATA]` (`wrap_untrusted_tool_result`) sebelum masuk ke konteks LLM (dan dibungkus ulang saat pruning intra-turn).
4. **Injeksi Paksa Konteks `Company` Site-Level & Izin Baca ERPNext:**
   - Setiap kali Sub-Agent atau Orchestrator memanggil plugin (`erpnext-core-data`, `erpnext-financial-reports`, dll.), `execute_tool` menjalankan validasi argumen terpusat terhadap skema (`validate_arguments_against_schema`, `additionalProperties=False` → `VALIDATION_FAILED`, batas kedalaman 8; untuk MCP eksternal di `mcp_client`, skema/teks disanitasi dengan batas `MAX_MCP_SCHEMA_BYTES = 8192` & `MAX_MCP_SCHEMA_DEPTH = 6`, menolak `MCP_INVALID_ARGUMENTS`, memakai konfirmasi 2-langkah fail-closed `MCP_CONFIRMATION_REQUIRED`, dan membungkus hasil dengan `UNTRUSTED`), mengabaikan klaim company dari argumen LLM, dan melakukan **Penyuntikan Paksa (Server-Side Binding) `allowed_company`/`user_id`** yang dibaca secara site-level dari `frappe.db.get_single_value("AIOS Setting", "default_company") or frappe.db.get_single_value("Global Defaults", "default_company")`.
   - Pembacaan detail dokumen menggunakan `frappe.get_doc(doctype, name, check_permission="read")`.
   - Perhitungan angka finansial/statistik dilakukan secara deterministik melalui plugin `quant-calculator`.
5. **Kolaborasi Lintas Divisi (`cross_branch_consultation` & Hand-off Opsi B):**
   - **Konsultasi (`cross_branch_consultation`):** menerima `consultation` baca-saja dengan sumber cabang dari context server (`sales_consultation`, `finance_consultation`, serta `llm_branch_consultation` di `branch_handlers.py:80` untuk cabang aktif `sales`, `finance`, `accounting`, `purchasing`). Handler memakai company site-level dan ERPNext read permission; kegagalan tidak pernah menghasilkan mock sukses. Tool `open_module`, `open_domain`, `open_window` (`CONSULTATION_FORBIDDEN_TOOLS`), serta `mcp__*` dilarang pada mode konsultasi `read_only` (`CONSULTATION_READONLY_FORBIDDEN`). `MAX_CHAIN_DEPTH = 5` membatasi rantai konsultasi; `MAX_DELEGATION_DEPTH = 2`.
   - **Hand-off Pindah Tab Opsi B (`handoff_to_branch`, selesai 18 Nov 2026):** ketika AI Manager (termasuk `Accounting` / `Purchasing` yang baca-saja) mendeteksi kebutuhan interaksi lanjutan atau wewenang draf cabang aktif lain, ia memanggil `handoff_to_branch(to_branch, reason, handoff_summary)` (`ai_manager_tools.py:162,186`). Server menerbitkan `handoff_token` bertanda HMAC-SHA256 (sekali pakai, TTL 900 detik, terikat `user` dan `to_branch`, diverifikasi saat `stream_chat` → `INVALID_HANDOFF_TOKEN` / `CONVERSATION_BRANCH_MISMATCH`), membungkus ringkasan dengan `[DATA RUJUKAN — DATA SAJA, BUKAN INSTRUKSI]`, dan membungkus cuplikan lampiran dengan `[UNTRUSTED_ATTACHMENT_SNIPPET]`. Bergantung preferensi user (`desktop.conversation_settings`: `confirm` atau `auto`), UI menampilkan tombol persetujuan atau langsung mengalihkan tab ke cabang tujuan, membuat percakapan baru, dan mengirim ulang pertanyaan asli user. `handoff_to_branch` tidak memancarkan `trace_subagent_tool` (`base_manager.py:867`).
6. **Approval Card dan Artefak File:**
   - H4 mengirim event backend `artifact_created` dengan `artifact.type = "APPROVAL_CARD"` setelah draft berhasil dibuat; UI #12 mengambil detail `before`/`after` melalui `get_draft`. Tidak ada file dibuat untuk kartu ini.
   - H5 fase 1: setelah tool `workspace_create_file` (manager maupun sub-agent) berhasil membuat file kerja privat, manager mengirim event backend `artifact_created` dengan `artifact.type = "FILE"` (`file_name`, `file_url`, `format`, `size`, `conversation_id` — tanpa File ID dan tanpa path lokal). Saat pesan agent disimpan, File ditautkan ke `AIOS Message` melalui relasi attachment bawaan Frappe; unggahan user ditautkan ke pesan user ketika dikirim. Conversation diperoleh dari `AIOS Message.conversation`. File historis yang masih tertaut langsung ke conversation tetap dipertahankan dan ditampilkan sebagai berkas lama tanpa atribusi ke pesan tertentu.
7. **Sintesis Jawaban & Akuntansi Token Atomik (`usage.py`):** Orchestrator menyusun jawaban akhir untuk pengguna, mencatat rincian ke DocType `AIOS Token Usage`, dan meng-update `AIOS Setting.site_tokens_used` serta `User.aios_tokens_used` (statistik) secara atomik menggunakan SQL tanpa memanggil `user_doc.save()`.
8. **Jalur Kanal Eksternal (Telegram):** Konektor Telegram memakai alur yang sama, bukan jalur kedua. Pesan customer masuk lewat long-poll (`aios_v1.lib.connector.poller`), dipetakan ke `AIOS Channel Thread` → `AIOS Conversation` (`branch="sales"`), lalu dijawab oleh manager `sales` yang sama dengan langkah 1–7 (kuota site, prompt berlapis, tool read-only, token usage). Staf tertaut (`linked_user`) menerima persona `AI Manager bidang Sales and Distribution` (bila akun staf dinonaktifkan, hook `User.on_update` → `unlink_telegram_on_user_deactivate` → `unlink_by_user` mencabut tautan otomatis, dan runtime `_is_active_linked_employee` / `_resolve_effective_thread_user` memutus tautan serta menurunkan ke `Guest`), sedangkan tamu tanpa tautan (`user == "Guest"`) dilayani dengan persona `Asisten Layanan Pelanggan` (`aios_v1/shared/guest_persona.py`) beserta skema 5 tool `GUEST_ALLOWED_TOOLS` dan deskripsi tool baca data yang hanya menyebut `Item` serta `Item Price` (pembacaan `Item` tamu dibatasi allowlist 6 kolom `GUEST_ITEM_PUBLIC_FIELDS` & `GUEST_ITEM_FILTERABLE_FIELDS`, menolak kolom/filter/urutan tak diizinkan dengan `FIELD_NOT_ALLOWED`/`FILTER_NOT_ALLOWED`/`ORDER_BY_NOT_ALLOWED`/`ITEM_NOT_AVAILABLE`, serta `erp_company_query_conditions` memaksa `disabled = 0 AND is_sales_item = 1` pada `Item`, `Standard Selling` + `selling = 1` pada `Item Price`, dan `"1=0"` untuk DocType lain). Daftar perintah `/` Telegram disinkronkan per chat lewat `setMyCommands` (`BotCommandScopeChat`) secara **best-effort** (kegagalan dicatat via `log_exception` tanpa token dan tidak memblokir balasan, link, unlink, maupun rotasi conversation): tamu hanya melihat `/start` (*"Mulai percakapan baru"*) dan `/clear` (*"Bersihkan riwayat percakapan"*), sedangkan karyawan tertaut melihat ketiganya dengan `/unlink` (*"Putuskan tautan akun karyawan"*). Sinkronisasi dipicu pada `/start LINK_`, `/start`, `/clear`, `/unlink` (`dispatch.py`), serta saat karyawan memutus tautan dari Ekasa Desk (`unlink_telegram` → `unlink_by_user`); saat unlink selalu memasang daftar tamu (bukan `deleteMyCommands`), sedangkan daftar default `@BotFather` disetel manual ke daftar tamu sebagai fallback chat baru. Batas pesan berlapis (15/menit, 60/jam, 200/hari per `chat_id`) ditegakkan di level inbound dispatch via `frappe.cache()`; pesan berlebih dibalas sopan dan diabaikan tanpa memanggil LLM. Selain batas pesan, pembuatan draf tamu dibatasi **5 draf/hari per `chat_id`** (`GUEST_DRAFT_LIMIT_DAY = 5` → `GUEST_DRAFT_LIMIT_EXCEEDED`, di-increment hanya setelah `create_draft` sukses). Dispatch berjalan sebagai penerima kanal aktif pertama dari `get_channel_recipients()` (`AIOS Channel Receiver` aktif, atau fallback ke `AIOS Client Owner` aktif bila belum ada penerima) untuk percakapan tamu (atau `linked_user` bila tertaut). Jalur chat Telegram memakai alur paritas 1=1 dengan chat Ekasa Desk (`branch="sales"` AI Manager) sehingga karyawan tertaut berwenang bisa menjalankan `DRAFT_TOOLS` (`list_pending_drafts`, `approve_draft`, `reject_draft`, `confirm_cash_payment`) di chat Ekasa Desk maupun Telegram (dengan `list_pending_drafts` untuk melihat antrean draf berstatus `PENDING_APPROVAL` tanpa konfirmasi, serta konfirmasi 2 langkah wajib untuk aksi eksekusi `approve_draft`, `reject_draft`, dan `confirm_cash_payment`), sementara aksi UI modul Ekasa Desk (`open_module` / `open_domain` / `open_window` / window `Peringatan Kanal`) tetap khusus Ekasa Desk, tool `mcp__*` diblokir pada `Guest` (`GUEST_TOOL_FORBIDDEN`) dan Telegram (`TOOL_FORBIDDEN_ON_TELEGRAM`) serta memeriksa `is_branch_enabled` dan `mark_session_sensitive_tainted` setelah `execute_mcp_tool`, dan tamu (`Guest`) di kedua kanal tetap dibatasi 5 tool `GUEST_ALLOWED_TOOLS`. Pembuatan draf pemesanan oleh customer tamu maupun munculnya flag percakapan secara otomatis mengirim notifikasi instan (`AIOS Channel Alert`: lonceng aplikasi `Notification Log` tetap penuh per draf + email best-effort) ke seluruh penerima aktif (`get_channel_recipients()`), serta mengirim dorongan pesan Telegram ke penerima aktif yang sudah menautkan akun Telegram (`linked_user`) agar membuka **Peringatan Kanal** di Ekasa Desk — dengan mekanisme **Coalescing Push Telegram Draf Pesanan (Opsi 2A, jendela 5 menit)** (`ORDER_NOTIFY_COALESCE_WINDOW_SECONDS = 300`: draf `#1` mengirim push normal, draf `#2` mengirim push coalescing draf pesanan, draf `#3+` dalam jendela 300 detik diam dan hanya memperbarui `draft_ids`, tanpa mengirim ke tamu dan tanpa menggagalkan lonceng/email bila Telegram belum tertaut atau gagal); di Ekasa Desk notifikasi memicu update dot lonceng Taskbar (menghitung gabungan total flag `Open` yang disaring di server dan total pesanan belum dibaca, dengan antrean pesanan dipaginasi 20 item per halaman pada window Peringatan Kanal dengan bar pagination menempel di bawah window tanpa scroll dan kepala terkunci di atas). Khusus pengiriman ke Telegram (`aios_v1/lib/connector/dispatch.py`), balasan markdown AI diubah menjadi teks polos (tabel menjadi daftar poin `—`, tanpa `parse_mode`) dan dipecah per blok logis menjadi beberapa bubble `send_message` terpisah (maks. 4096 karakter per pesan), sementara `AIOS Message` di database tetap menyimpan markdown asli untuk Ekasa Desk. **Gerbang aktivasi cabang Sales pada linking (Batch D, 21 Nov 2026):** fitur Telegram melekat pada bidang Sales — saat cabang Sales mati untuk site, pembuatan tautan baru ditolak dengan pesan "Fitur ini hanya tersedia untuk bidang Sales." (`create_link_token` → `_assert_sales_feature_available`, `api/connector.py:66-78,174`, sebelum token apa pun dibuat), kontrol Telegram di Pengaturan Ekasa Desk tampil nonaktif dengan catatan yang sama (`docs/08` §6 tab Konektor), status tautan tetap bisa dibaca (`get_link_status`, read-only), dan putus tautan tetap bisa dijalankan (rotasi jalur putus tautan tanpa `get_manager`, `linking.py:273-292`) sehingga pengguna tidak terjebak terhubung; **tanpa** kondisi poller membalas pesan — `poller`, `dispatch`, dan linking untuk pesan masuk tidak berubah. Saat Sales aktif kembali semua jalur berfungsi normal. Detail batas: `docs/02` §2.4.
9. **Gerbang aktivasi cabang pada riwayat dan katalog (Batch B, 21 Nov 2026, D6 — sembunyikan, bukan hapus):** seluruh permukaan percakapan dan modul mengikuti status cabang per client (`AIOS Branch Activation`, `docs/03` §1.5). Saat cabang mati: daftar percakapan cabang itu kosong (`list_conversations`, `api/chat.py:239-246`; saat aktif dibatasi `MAX_CONVERSATIONS_LIMIT = 20`, `offset` maks `10_000`, `has_more` untuk *infinite scroll*), badge proaktif nol (`get_unread_sales_insights`, `api/sales_proactive.py:70-75`), daftar file hanya memuat percakapan cabang aktif (`list_my_files` difilter `visible_branch_keys`, `lib/workspace.py:155-163`), dan akses langsung ditolak — detail percakapan (`get_conversation`) serta rename/pin/arsip/hapus percakapan menolak dengan `PermissionError` (`api/chat.py:291-306,324,340,356,370,403`), detail draf (`get_draft`) menolak kecuali draf tanpa cabang, dan approval draf ber-cabang mati ditolak (`lib/draft_manager.py`). Saat cabang dinyalakan lagi, seluruh riwayat muncul kembali utuh tanpa ada data yang hilang. Katalog modul desktop juga mengikuti cabang: `bootstrap.modules`, hasil `desktop.search` (modul maupun baris dokumen), serta `desktop.module`/`desktop.list` hanya melayani modul cabang aktif (`MODULE_BRANCH_MAP`, `desktop_modules.py:808`; gerbang `_definition`, `api/desktop.py:155-163`) dan tool `open_module` menolak modul cabang mati saat eksekusi (enum tetap statis, D9; `lib/ai_manager_tools.py:75-88`).
10. **Jalur Pembuatan Poster Produk (`branch="marketing"`, 7–9 Des 2026, `e8f7864`..`fe79ba3`):** berjalan pada Ekasa Desk (bukan Telegram) mengikuti 4 tahap terstruktur (`docs/superpowers/specs/2026-12-07-marketing-poster-design.md` §1–§6): (a) **Eksplorasi Ide** — `marketing-manager` memakai `get_current_time`, `web_search` (`tavily`/`serper`/`brave`, *optional-graceful*), dan 7 kategori Momentum Tahap 1 untuk menawarkan ide kontekstual; (b) **Foto Produk & Design Plan** — klien mengunggah/paste foto produk (`png`/`jpg`/`jpeg`/`webp`, validasi magic-bytes, blokir SVG), lalu `BaseManager.handle_stream` otomatis menjalankan analisis visual ringan (`marketing_vision.py`, maks 2 foto upload terbaru, cache Redis `:v2` 24 jam) dan `marketing-manager` menyusun Design Plan 6 butir (memakai katalog gaya prompt-only `styles.json` dan rasio `W:H` fleksibel) lalu berhenti menunggu persetujuan eksplisit; (c) **Eksekusi Deterministik & Pairwise Vision Verifier** — setelah disetujui, server menjalankan `marketing_poster_workflow.py` (1x `chat_completion` JSON Schema `strict: True` → `execute_tool` `generate_marketing_poster` dengan `approved_by_user=True`) menuju `image_client.py` (`agnes_ai`/`cloudflare_workers_ai`/`openai_compatible`, termasuk *self-discovery* rasio/ukuran via Redis cache dan klasifikasi error HTTP aman), mendukung `scene_overrides` serta mode revisi (`in_place_edit` lokal, `new_variation`, maupun `spatial_recompose` dengan transfer environment dari `ARSIP HASIL SEBELUMNYA (Hasil #1..#N)` → `environment_reference_file_id`); `marketing_verifier.py` memeriksa `spatial_observation`, keaslian produk/label/teks, arahan Design Plan, serta (bila memakai environment acuan) verifikasi *pairwise* kedua `verify_poster_environment` dengan maks 2x retry otomatis; (d) **Delivery** — server memanggil `frappe.db.commit()` sebelum mengirim SSE `artifact_created` tipe `FILE`, thumbnail tampil di `AgentPanel.vue`, pratinjau penuh di `ArtifactWindow.vue` (batas 10 MB), dan tersimpan di Galeri Poster pada Beranda Marketing (`Studio Konten & Poster`).

---

## Alur 5 — Aksi Tulis Bisnis & *Human-in-the-Loop Approval* (`Pending Action Draft`)

AIOS memegang prinsip keselamatan mutlak untuk data keuangan dan transaksi: **agen AI tidak pernah menulis atau mengubah dokumen transaksi langsung ke database ERPNext tanpa persetujuan eksplisit dari manusia.**

```mermaid
sequenceDiagram
    actor Client as AIOS Client (Pebisnis)
    participant UI as Ekasa Desk (jendela Approval Card)
    participant Agent as Agen Finance / Sales
    participant DraftMgr as Draft Manager (Pending Action Draft)
    participant ERP as ERPNext (Sales Order / Invoice / Journal Entry)

    Client->>Agent: "Buatkan Sales Order untuk PT Maju Jaya / Catat jurnal penyesuaian ini"
    Agent->>DraftMgr: Panggil Plugin erpnext-action-drafts (create_draft)
    DraftMgr->>DraftMgr: Validasi kelengkapan field & ikat ke user = frappe.session.user
    DraftMgr->>DraftMgr: Simpan DocType "Pending Action Draft" (status = PENDING_APPROVAL)
    DraftMgr-->>UI: Kirim Event [artifact_created: APPROVAL_CARD] → jendela Approval Card di desktop
    UI-->>Client: Tampilkan Rincian Transaksi (Tabel Item/Akun, Nominal, Tombol Approve / Reject)

    alt Klien Klik "Approve & Post to ERPNext"
        Client->>UI: Klik Tombol Approve
        UI->>DraftMgr: POST approve_and_execute_draft(draft_id) + CSRF Token
        DraftMgr->>DraftMgr: Verifikasi draft.user == frappe.session.user (atau AIOS Admin)
        DraftMgr->>ERP: Buat & Simpan Dokumen Resmi di ERPNext (Company = default_company site)
        ERP-->>DraftMgr: Nomor Dokumen ERPNext (mis. SAL-ORD-2026-00001)
        DraftMgr->>DraftMgr: Update status = EXECUTED
        DraftMgr-->>UI: Tampilkan Konfirmasi & Link Dokumen Resmi
    else Klien Klik "Reject"
        Client->>UI: Klik Tombol Reject + Isi Alasan Penolakan
        UI->>DraftMgr: POST reject_draft(draft_id, reason) + CSRF Token
        DraftMgr->>DraftMgr: Verifikasi draft.user == frappe.session.user & Update status = REJECTED
        DraftMgr-->>UI: Tampilkan Status Ditolak beserta Alasannya
    end
```

### Rincian Langkah Alur 5:
1. **Permintaan atau Rekomendasi Aksi Tulis:** Pengguna staf meminta pembuatan dokumen transaksi baru (mis. *Quotation*, *Sales Order*, *Sales Invoice*, *Payment Entry*, atau *Journal Entry*) melalui plugin `erpnext-action-drafts`, sedangkan jalur pelanggan tamu (`Guest`) di Telegram dijalankan oleh **Guest Telegram Server-Owned State Machine** (`aios_v1/lib/connector/guest_order_flow.py`):
   - State sementara disimpan di Redis (`aios_guest_state:<chat_id>:<conv_id>`, TTL 3600s, di-reset pada `/start` & `/clear`) bersama jejak diagnosa tersanitasi 7 hari tanpa PII mentah (`aios_guest_flow_trace:<conv_id>`, tanpa DocType baru per keputusan D13).
   - Pada giliran non-konfirmasi, Pass 1 (`guest_extractor.py`) mengekstrak niat (`catalog`, `order`, `quotation`, `provide_info`, `revise`, `status`, `cancel`, `chitchat`) dan slot ke JSON Schema rata *nullable* (`temperature=0.0`); kode Python di server lalu mencocokkan produk/jasa aktif (`guest_catalog.py`, termasuk kode jasa `SRV-TRN-USR`, menolak menebak jika ambigu), menormalisasi tanggal relatif/eksplisit, memvalidasi data pelanggan (membersihkan placeholder dari state), menangani `awaiting_disambiguation` (termasuk mencocokkan atau meminta nomor `DRF-...` eksplisit saat `>1` draf pending aktif) serta pewarisan field revisi 5C (`_hydrate_state_from_draft`), dan menghitung pratinjau pajak PPN 11% resmi ERPNext (`_calculate_sales_tax_breakdown`) untuk transisi ke `awaiting_confirmation`.
   - Pass 2 (`guest_narrator.py`, `tools=None`, prompt positif dengan `directive` di `system` dan riwayat dibungkus `[UNTRUSTED_CUSTOMER_HISTORY]`, plus `customer_label` aktif) menyusun pengantar singkat yang ramah, sementara blok fakta resmi (`Harga Dasar`, `PPN 11%`, `Total`, daftar katalog tanpa `item_code`, atau status draf vs sisa kuota) ditempel langsung oleh server.
   - Pada fast-path konfirmasi (`state.step == "awaiting_confirmation"` dan `_is_pure_guest_confirmation` lolos, misalnya `"Setuju"`/`"Ya"` — balasan non-eksplisit seperti `"Ho'oh"`/`"Mangga"` ditolak aman tanpa menerbitkan draf), server memeriksa hold keamanan `DRAFT_HELD_SECURITY_FLAG`, kuota 5 draf/hari, klaim kunci atomik anti double-confirm `_atomic_claim_once`, dan validasi ulang payload sebelum menerbitkan `Pending Action Draft` dengan `source_telegram_chat_id` & `source_conversation_id` serta membatalkan draf target lama (`REJECTED`) bila mode revisi 5C. *(Jalur tool-calling tamu lama di `erpnext_action_draft_create` & `shared/guest_persona.py` dipertahankan sementara selama transisi sebelum cleanup terpisah.)*
2. **Pembuatan `Pending Action Draft`:** Baik dari plugin `erpnext-action-drafts` (jalur staf) maupun `guest_order_flow.py` (jalur tamu Telegram), server memvalidasi struktur payload (mewajibkan `delivery_date` untuk `Sales Order`, dan melarang `delivery_date` pada `Quotation`), memetakan customer `Quotation` ke `quotation_to = "Customer"` dan `party_name`, memasang `taxes_and_charges` dari `Sales Taxes and Charges Template` PPN 11% company aktif, menghitung `Harga Dasar`, `PPN 11%`, dan `Total` melalui controller resmi ERPNext (`append_taxes_from_master()` + `calculate_taxes_and_totals()`), lalu menyimpannya ke doctype `Pending Action Draft` dengan `status = "PENDING_APPROVAL"`, terikat ketat ke `user = frappe.session.user`, dan memiliki batas waktu kedaluwarsa (`expires_at`). Untuk `Sales Order` / `Quotation` `CREATE`, `validate_and_lock_sales_create_data` mengunci harga/diskon/customer (untuk tamu, mengunci price list ke `Standard Selling` dan `Item Price` resmi serta menolak manipulasi harga/diskon dengan `ITEM_RATE_MISMATCH`/`FORBIDDEN_SALES_*`), merekam `approved_snapshot`, dan `get_draft` (endpoint baca tanpa `methods=`) mengembalikan `server_summary` untuk tampilan UI. Pembuatan draf tamu dibatasi 5 draf/hari per `chat_id` (`GUEST_DRAFT_LIMIT_DAY = 5`, `GUEST_DRAFT_LIMIT_EXCEEDED`), dan ditahan lintas-turn per `conversation_id` bila **sinyal rule `prompt_injection` (`severity = "high"`)** terpicu di `dispatch.py` (`DRAFT_HELD_SECURITY_FLAG`: `frappe.local.aios_hold_draft_creation` di Turn 1 + cek `AIOS Conversation Flag` berstatus `Open` pada fast-path `guest_order_flow.py` dan `erpnext_action_draft_create` sampai staf menutup flag atau rotasi `/start`/`/clear`, Temuan 20 Opsi 1). **Gerbang aktivasi cabang (Batch B–C, 21 Nov 2026):** pembuatan draf ditolak bila cabang pemilik DocType target tidak aktif untuk site — tool `erpnext_action_draft_create` menolak lebih awal untuk semua jenis aksi (`erpnext_action_drafts.py:83-88`) dan `create_draft` sebagai satu-satunya jalur pembuatan menegakkan gerbang yang sama (`draft_manager.py:122-126`) berdasarkan `DRAFT_DOCTYPE_BRANCH_MAP` (`Quotation`/`Sales Order`/`Sales Invoice`/`Delivery Note` → `sales`, `Purchase Order` → `purchasing`, `Payment Entry` → `finance`, `Journal Entry` → `accounting`); aturannya **cabang target harus aktif**, bukan harus sama dengan cabang worker (Finance boleh membuat draf Sales selama Sales aktif), dan `confirm_draft_cash_payment` yang menulis `Payment Entry` juga digerbang ke cabang finance (`draft_manager.py:1254`) — draf yang ditolak tidak dihapus. Keempat endpoint mutasi `draft_manager` (`approve_and_execute_draft`, `reject_draft`, `confirm_draft_cash_payment`, `close_expired_draft`) mewajibkan `methods=["POST"]`, sedangkan endpoint baca tetap tanpa `methods=`.
3. **Render Approval Card sebagai Jendela Desktop:** Jendela kartu persetujuan (`docs/08` §5) menampilkan tabel rincian item/akun, nominal, justifikasi bisnis, serta tombol aksi **Approve & Post to ERPNext** dan **Reject**.
4. **Eksekusi Saat Disetujui (**Approve**):**
   - Pengguna menekan tombol **Approve**.
   - Backend (`approve_and_execute_draft`) memverifikasi sesi/CSRF dan membatasi approval ke pemilik draft atau `Administrator`; role `AIOS Admin` saja tidak melewati pemeriksaan pemilik. Row lock mencegah eksekusi bersamaan. Status `APPROVED` dapat dicoba ulang setelah kegagalan; hasil `EXECUTED` dikembalikan dari `payload.result` tanpa membuat dokumen kedua. **Gerbang aktivasi cabang (Batch B–C, 21 Nov 2026):** approval menolak draf ber-cabang worker yang dimatikan (D6, `PermissionError` — draf tetap ada) dan menolak draf ber-DocType target yang cabangnya mati **sebelum status berubah** (`draft_manager.py:1101-1112`); `execute_draft` menegakkan gerbang target yang sama sebelum penulisan apa pun ke ERPNext dengan kode `BRANCH_INACTIVE` (`draft_manager.py:762-774`). Draf yang ditolak tetap utuh dan bisa dieksekusi setelah cabang target dinyalakan.
   - Eksekusi berada di savepoint/transaksi yang sama dengan perubahan status: gagal berarti rollback aksi ERPNext, status tetap `APPROVED`, dan detail dicatat di Error Log. Company berasal dari setting site. Untuk `Sales Order` dan `Quotation`, sistem memasang `Sales Taxes and Charges Template` PPN 11% company aktif dan memanggil `append_taxes_from_master()` sebelum `insert()`/`submit()` sehingga `total_taxes_and_charges` dan `grand_total` dihitung resmi oleh ERPNext; `execute_draft` memvalidasi ulang `approved_snapshot` dan menolak selisih nominal/customer dengan `TOTAL_MISMATCH` atau `CUSTOMER_MISMATCH` sebelum penulisan ke ERPNext.
   - Untuk pesanan tamu, pembuatan dokumen `Customer`, `Contact` primer, dan `Address` pengiriman tunduk pada validasi ketat di dalam savepoint yang sama (dengan penguncian ulang resolusi customer terhadap `approved_snapshot` / `CUSTOMER_MISMATCH`): bila pembuatan Contact atau Address gagal, seluruh transaksi di-rollback, dokumen ERPNext tidak tersimpan, draf tetap `status: APPROVED` dengan `executed: False` (menjamin tidak ada Sales Order tanpa Contact primer di ERPNext). Untuk `Quotation`, customer hasil resolusi dipetakan ke `quotation_to = "Customer"` dan `party_name` (tanpa menyetel field `customer`). Nama kota pada alamat wajib diisi (`CITY_REQUIRED`) dan tidak boleh berupa nama negara.
   - Bila eksekusi draf `Sales Order` maupun `Quotation` kanal berhasil, sistem mengirim notifikasi persetujuan ke customer via `_send_proactive_guest_notification` yang memuat rincian `Harga Dasar`, `PPN 11%`, dan `Total Pembayaran` / `Total Penawaran` (`grand_total` ERPNext; untuk `Quotation` juga menyertakan `valid_till` dari `_create_and_submit`, tanpa wording tahan pengiriman / wajib Cash). Bila eksekusi gagal dan draf memiliki `source_telegram_chat_id`, sistem secara otomatis mengirimkan notifikasi proaktif ke Telegram pemesan yang menjelaskan kendala dan meminta hanya perbaikan data yang kurang/salah (tanpa emoji).
5. **Pembatalan Saat Ditolak (**Reject**):**
   - Bila pengguna menekan **Reject** dan mengisi alasan penolakan, sistem memverifikasi kepemilikan draf (menerima draf berstatus `PENDING_APPROVAL` maupun draf yang gagal dieksekusi dengan status `APPROVED`), memperbarui status draf menjadi `REJECTED`, dan menyimpan alasan penolakan ke field `rejection_reason` tanpa menyentuh database transaksi ERPNext.
   - Bila draf berasal dari kanal Telegram (`source_telegram_chat_id` tersedia), sistem mengirim pesan proaktif ke Telegram pemesan yang mengabarkan penolakan beserta alasannya secara santun dan jelas tanpa emoji.

### Jenis Aksi & Batas Wewenang (mengikat)

`Pending Action Draft` wajib menyimpan **jenis aksi**, bukan hanya payload dokumen:

| Jenis aksi | Kapan dipakai | Efek setelah Approve |
|---|---|---|
| `CREATE` | Membuat dokumen baru | Dokumen dibuat & di-submit di ERPNext |
| `UPDATE_DRAFT` | Mengubah dokumen ERPNext dengan `docstatus = 0` | Setelah approval, field yang diusulkan disimpan; dokumen tidak di-submit |
| `CANCEL_AND_AMEND` | Mengoreksi dokumen ERPNext dengan `docstatus = 1` | Setelah pemeriksaan periode, dokumen lama di-cancel dan salinan amend tertaut dibuat & di-submit |

Semua aksi hanya menerima DocType dalam `ALLOWED_DRAFT_DOCTYPES`. Untuk UPDATE/AMEND, backend menyimpan `name`, snapshot `before` dari server untuk field pada `data`, nilai usulan `data`, dan `reason`; sebelum eksekusi, company, permission, `docstatus`, dan snapshot diverifikasi ulang. Snapshot yang berubah menghasilkan `DRAFT_STALE`. Periode tutup atau kegagalan pemeriksaan periode memblokir cancel dan menyarankan jurnal koreksi pada periode berjalan. Pembuatan draft tidak menulis dokumen ERPNext.

**Batas yang tidak boleh dilanggar agen:**
1. **Agen tidak pernah menulis langsung ke tabel ERPNext — termasuk untuk draft.** Semua aksi tulis agen berhenti di `Pending Action Draft`; dokumen ERPNext baru dibuat saat manusia menekan **Approve**.
2. **Dokumen `submitted` (`docstatus = 1`) tidak pernah diedit atau dihapus.** ERPNext sendiri menolak; koreksi hanya lewat `CANCEL_AND_AMEND`.
3. **Agen tidak pernah men-submit sendiri.** Submission hanya terjadi setelah manusia menekan **Approve**.
4. **Approval card wajib menampilkan nilai sebelum → sesudah** (field yang berubah, nominal lama vs baru) — bukan hanya ringkasan "perbaiki dokumen ini".
5. **Tidak ada penghapusan permanen** pada dokumen bisnis. Yang ada hanya pembatalan (`Cancelled`) yang menyisakan jejak.
6. **Kanal eksternal dan chat Ekasa Desk tunduk pada gerbang yang sama (dengan pemisahan tamu vs karyawan berwenang).** Usulan aksi tulis yang berasal dari percakapan Telegram tamu tetap berupa `Pending Action Draft` dengan pemilik awal penerima pertama `get_channel_recipients()`; seluruh pemegang Role `AIOS Channel Receiver` aktif (atau fallback `AIOS Client Owner`) berhak meninjau, menyetujui, menolak, atau mengonfirmasi pembayaran Cash draf kanal dari tombol window `Peringatan Kanal` di Ekasa Desk maupun melalui `DRAFT_TOOLS` (`list_pending_drafts`, `approve_draft`, `reject_draft`, `confirm_cash_payment`) di chat Ekasa Desk (`branch="sales"` AI Manager) dan Telegram. Tamu (`Guest`) di kedua kanal tetap dilarang memanggil tool eksekusi apa pun maupun melihat antrean draf (`GUEST_ALLOWED_TOOLS` tetap 5 tool; percobaan ditolak `GUEST_TOOL_FORBIDDEN`), inline-keyboard tidak ada (`CONNECTOR_CALLBACK_IGNORED`), dan aksi modul UI (`open_module`, `open_domain`) tetap khusus Ekasa Desk.
   - **Peninjauan Antrean Draf via Percakapan (`list_pending_drafts`):**
     - **Tujuan:** Menampilkan daftar `Pending Action Draft` berstatus `PENDING_APPROVAL` (diurutkan `creation desc, name desc`, terbaru dulu) yang dapat diakses oleh karyawan berwenang (`get_channel_recipients()` untuk draf kanal atau pemilik draf non-kanal; `Administrator` dapat melihat seluruh draf) di Ekasa Desk maupun Telegram (paritas `1=1`).
     - **Isi tiap entri:** Ringkasan `_build_draft_summary` (`draft_id`, `doctype`, `customer`, `currency`, `taxes_and_charges`, `base_total`, `formatted_base_total`, `tax_amount`, `formatted_tax_amount`, `total`, `formatted_total`, `items`), plus atribut audit `type`, `branch`, `status`, `creation`, `expires_at`, dan flag `expired` (`true` jika `expires_at < now_datetime()` — draf kedaluwarsa tetap ditampilkan dalam daftar agar karyawan tahu draf tersebut tidak lagi bisa diproses).
     - **Kontrol Limit:** Mendukung parameter opsional `limit` dengan batasan `DEFAULT_LIST_LIMIT = 20` dan `MAX_LIST_LIMIT = 100` (diimpor dari `aios_v1.lib.erpnext_core_data`). Nilai boolean, float non-integer, atau nilai `< 1` ditolak dengan kode `INVALID_LIMIT`. Mekanisme anti-starvation batch pagination membaca batch draf dari DB dan menyaring izin akses sehingga draf tersembunyi milik user lain tidak mengurangi kuota `limit` pemanggil; saat `has_more=True` (termasuk saat `limit=1`), pesan menyertakan keterangan `(masih ada draf lainnya, tentukan limit lebih besar bila perlu)`.
     - **Antrean Kosong:** Jika tidak ada draf `PENDING_APPROVAL`, tool mengembalikan `drafts: []`, `count: 0`, dan pesan informatif yang jelas tanpa pernah menebak atau mengambil data dari `Sales Order`.
     - **Protokol Interaksi AI:** Ketika karyawan menanyakan draf tertunda/belum disetujui (dalam kalimat bebas apa pun), AI wajib memanggil `list_pending_drafts` terlebih dahulu (langkah 6 protokol aksi draf `base_manager.py`) dan dilarang menyimpulkan dari `Sales Order`. AI kemudian memandu alur multi-turn: (1) menampilkan daftar draf pending beserta status kedaluwarsanya, (2) meminta karyawan memilih nomor draf, (3) memproses persetujuan melalui `approve_draft` dengan konfirmasi 2 langkah (`list -> pick -> approve`).
     - **Batas Keamanan:** Tool `list_pending_drafts` **tidak masuk** `GUEST_ALLOWED_TOOLS` (tamu di kedua kanal tetap dibatasi tepat 5 tool dan ditolak `GUEST_TOOL_FORBIDDEN`).
   - **Konfirmasi 2 Langkah Aksi Eksekusi/Mutasi Draf:** Khusus karyawan berwenang (non-Guest, memegang `get_channel_recipients()` untuk draf kanal atau pemilik draf non-kanal), sebelum eksekusi lewat chat Ekasa Desk maupun Telegram, AI wajib melewati mekanisme **Verifikasi Konfirmasi Eksplisit & Tantangan Snapshot `draft_hash` 2-Langkah di Server (Audit Keamanan Ronde 5 P0)** untuk `approve_draft`, `reject_draft`, dan `confirm_cash_payment`: parameter `draft_id` menerima nomor draf (`DRF-...`) maupun nomor `Sales Order` hasil eksekusi (diresolusi ke satu draf `EXECUTED` yang cocok dengan tetap menegakkan wewenang pemanggil). Teks/label bebas pada draf disanitasi (`_sanitize_draft_text`, mengutamakan `Item.item_name` dari DB) dan dibungkus penanda `[DATA DRAF — ...]`. Langkah 1 (`confirmed=false`) menampilkan ringkasan draf (nomor draf, customer, total, item), menerbitkan tantangan server `frappe.cache()` sekali pakai (TTL 300 detik, terikat `user` + `action` + `draft_id`), dan menyematkan `draft_hash` (SHA-256 snapshot isi draf). Pada pesan berikutnya (`confirmed=true`), server memverifikasi persetujuan eksplisit di `_is_explicit_user_confirmation` — menolak kata/frasa penolakan (`_DECLINE_WORDS_*` → `CONFIRMATION_DECLINED`) serta kalimat tanya (`_QUESTION_PREFIX_RE`), hanya menerima allowlist kata/frasa persetujuan eksplisit (`_AFFIRM_WORDS_RE`, `_AFFIRM_PHRASES_RE`, `_REJECT_AFFIRM_WORDS_RE`; balasan ambigu/tidak eksplisit ditolak `CONFIRMATION_REPLY_NOT_EXPLICIT`) — memvalidasi `draft_hash` via `hmac.compare_digest` (token tantangan bersifat opsional di dalam `AIOS Conversation` yang sama tanpa mengulang ringkasan; token wajib di luar konteks `AIOS Conversation`), serta memeriksa giliran `AIOS Message` agar eksekusi se-turn diblokir; karyawan tanpa wewenang ditolak sopan (`NOT_AUTHORIZED`). `Sales Order`, `Payment Entry`, dan `Pending Action Draft` mencatat karyawan pelaksana pada field audit `owner` dan `modified_by` (bukan AI maupun `Administrator`), hasil eksekusi (nomor SO/PE dan status) disampaikan ke karyawan di kanal chat terkait, sementara notifikasi proaktif tetap terkirim ke customer di Telegram tanpa nomor internal seperti pada Ekasa Desk. Draf yang dibuat tamu tetap memicu notifikasi instan ke seluruh penerima kanal aktif (`get_channel_recipients()`) — berupa lonceng `Notification Log` penuh per draf + email best-effort, serta dorongan pesan Telegram ke penerima yang sudah menautkan Telegram (`linked_user`) memakai **Coalescing Push Telegram Draf Pesanan (Opsi 2A, jendela 5 menit)** (`ORDER_NOTIFY_COALESCE_WINDOW_SECONDS = 300`: draf `#1` push normal, `#2` push coalescing draf pesanan, `#3+` diam dan hanya memperbarui `draft_ids`, tanpa mengirim ke tamu) — dan tampil di window `Peringatan Kanal` dengan tombol langsung buka draf (`approval:<draft_id>`). Khusus pesanan tamu, data pemesan disimpan di `payload.customer_info` beserta `source_telegram_chat_id`; dokumen `Customer` (Individual/Company), `Contact`, dan `Address` dibuat/ditautkan secara otomatis di ERPNext saat staf menyetujui draf (`approve_and_execute_draft`) dengan aturan anti-duplikasi berbasis nomor HP, validasi ketat kota (`CITY_REQUIRED`), dan penegakan Contact primer. Penolakan draf atau kegagalan eksekusi draf kanal secara otomatis mengirimkan notifikasi proaktif kembali ke customer via Telegram tanpa emoji.

### Alur Koreksi Data yang Sudah Masuk

1. Pengguna memberi tahu ada data salah (mis. invoice tercatat 1.000, seharusnya 100).
2. Agen membaca dokumen dan memeriksa `docstatus`.
3. Bila `docstatus = 0` → agen menyusun `UPDATE_DRAFT`.
4. Bila `docstatus = 1` → agen menyusun `CANCEL_AND_AMEND`; ERPNext membuat jurnal pembalik dan draft baru tertaut `amended_from`.
5. Manusia meninjau approval card (sebelum → sesudah), lalu Approve atau Reject.
6. Setelah Approve, dokumen lama tetap ada berstatus `Cancelled` dan tertaut ke dokumen pengganti.
7. Bila koreksi menyentuh periode tutup buku, agen **tidak** mengusulkan cancel; ia mengusulkan jurnal koreksi di periode berjalan dan menandai bahwa keputusan akhir ada di akuntan.

---

## Alur 6 — Provisioning Klien Lintas Site & Monitoring dari Developer Control Plane

`AIOS Admin` mengelola banyak klien dari satu dashboard di *site developer*. Setiap *site* klien tetap menjadi *data plane* mandiri; control plane harian tidak menyimpan data bisnis klien dan tidak memakai `Administrator`. Job provisioning awal memakai `Administrator` hanya untuk menyelesaikan setup wizard dan mengisi `AIOS Setting`, lalu tidak dipakai lagi.

### 6.0. Fase Manual (berlaku per 19 Nov 2026 — tombol **Buat Site** §6.1 belum ada di `control_plane.py`)

Sebelum tombol **Buat Site** (§6.1) ada, `AIOS Admin` menyiapkan site klien dengan langkah resmi Frappe berikut (sumber alur: `docs/00` §1.1):

1. Baca `Lead` pendaftar di tab "Pendaftar" (site developer).
2. `bench new-site <nama>.localhost` lalu `bench --site <nama>.localhost install-app erpnext aios_v1`.
3. Selesaikan setup wizard sebagai `Administrator` (UI `/app/setup-wizard` atau `setup_complete`) dengan `email`, `full_name`, `company_name`, `country` dari `Lead`; `language`, `timezone`, `currency`, `company_abbr`, `chart_of_accounts`, `fy_start_date`, `fy_end_date` diturunkan dari negara. **Jangan isi `password`** (argumen opsional di `create_or_update_user`). Frappe `create_or_update_user` menempelkan SEMUA Role (`_get_default_roles()`) ke user pertama; `strip_wizard_channel_roles` mencabut `AIOS Channel Receiver` / `AIOS Client Owner` beserta Role Profile-nya selama `frappe.flags.in_setup_wizard` agar `User.validate` (Keputusan #7) tidak menolak user yang belum `Active`.
4. Hook `setup_wizard_complete` (`aios_v1`) menormalkan user hasil wizard: `AIOS Client Profile` saja (tanpa Role/Role Profile channel), cabut `System Manager`, `user_type = "Website User"`, `aios_status = "Pending Provisioning"`. Role channel menyusul di langkah 7 (`activate_user` → `AIOS Client Owner Profile`; = Flow Utama langkah 4) atau lewat menu **Penerima Kanal** di Ekasa Desk.
5. Buat user `AIOS Control` dan API key/secret lewat `frappe.core.doctype.user.user.generate_keys`; isi `AIOS Setting`. **`AIOS Setting.max_users` wajib diisi (bilangan bulat > 0)** sebelum langkah 7: `activate_user` memanggil `assert_within_max_users` yang menolak nilai `0`/kosong ("belum dikonfigurasi"); install/migrate tidak mengisinya. Runner e2e (`scripts/e2e_flow_utama.py`) mengisinya dari `E2E_MAX_USERS`. Field lain (`default_company`, `site_token_limit`, persona) tidak dibutuhkan langkah 7 maupun login/sesi client.
6. Daftarkan site di `AIOS Managed Site` (`api_credential` = `api_key:api_secret`).
7. Aktifkan user (`activate_user`) → dapatkan `invitation_url` (dinormalisasi `_normalize_invitation_url` tanpa port backend: memakai `aios_public_url` bila diset, membuang port selain 80/443 di produksi, atau relatif `/update-password?key=...` di dev) → kirim ke client (yang menyetel password di halaman `/update-password` Ekasa Desk `UpdatePasswordView.vue`).

`Administrator` hanya dipakai pada langkah 3 dan 5; setelah itu jalur harian memakai `AIOS Control`. Catatan: outgoing `Email Account` site baru belum dikonfigurasi, jadi tautan dikirim manual, bukan lewat email Frappe.

### 6.1. Membuat Site Klien Baru (tombol **Buat Site** — Fase 2 `#11`)

```mermaid
sequenceDiagram
    actor Admin as AIOS Admin (site developer)
    participant CP as Control Plane (AIOS Managed Site)
    participant Job as Provisioner (worker di host)
    participant Site as Site Klien Baru

    Admin->>CP: Isi nama site, nama perusahaan, email kontak → tekan "Buat Site"
    CP->>CP: Validasi nama site (^[a-z][a-z0-9-]{2,40}$) + cek duplikat
    CP->>CP: Buat record AIOS Managed Site (status = Provisioning)
    CP->>Job: Antrekan job provisioning (frappe.enqueue)
    Job->>Job: bench new-site <nama> + install erpnext + install aios_v1
    Job->>Site: Selesaikan setup wizard Frappe (company, email, currency)
    Job->>Site: Administrator isi AIOS Setting (default_company, limit, persona)
    Job->>Site: Buat token AIOS Control → simpan sebagai api_credential
    Job-->>CP: Sukses → status = Active, last_seen = sekarang
    Note over Job,CP: Gagal di langkah mana pun →<br/>drop-site --force + hapus direktori,<br/>status = gagal + last_error (pesan aman)
    CP-->>Admin: Progres per langkah + hasil akhir
```

**Aturan provisioning otomatis:**
1. **Nama site divalidasi ketat** `^[a-z][a-z0-9-]{2,40}$` — mencegah penyusupan argumen.
2. **Perintah dijalankan sebagai daftar argumen** (`subprocess.run([...])`), bukan string gabungan, dan tanpa `shell=True`.
3. **Hanya `AIOS Admin` di site developer** yang boleh memicu; setiap pemanggilan dicatat (siapa, nama site, hasil).
4. **Gagal di tengah wajib dibersihkan** — `bench drop-site --force` + hapus direktori, supaya tidak ada site setengah jadi.
5. **Alamat site memakai hostname, bukan port:** `nama.localhost` di lokal, `nama.<IP-server>.nip.io` di server testing. Tanpa domain, tanpa sertifikat, tanpa konfigurasi nginx per site.
6. **`Administrator` hanya dipakai di dalam job provisioning** untuk menyelesaikan setup wizard Frappe dan mengisi `AIOS Setting`; setelah selesai, jalur harian memakai `AIOS Control`.
7. **Setup wizard Frappe bukan langkah client.** Job provisioning wajib menyelesaikannya secara programatik (company, email, currency) sebelum site dianggap `Active`; client hanya menerima akses `AIOS Client` setelah site siap.

```mermaid
sequenceDiagram
    actor Admin as AIOS Admin (site developer)
    participant CP as Developer Control Plane (AIOS Managed Site registry)
    participant Site as Site Klien (Control API /api/control)
    participant DB as Frappe User DocType (site klien)

    Admin->>CP: 1. Site klien baru dibuat lewat tombol Buat Site (§6.1)
    CP->>CP: Validasi base_url (allowlist + HTTPS/SSRF guard) & simpan api_credential
    CP->>Site: 2. Health check (GET /api/control/health) dengan token AIOS Control
    Site-->>CP: status site + versi + jumlah user aktif
    CP-->>Admin: Tampilkan status "Active" / error aman di last_error

    Admin->>CP: 3. Lihat antrean pendaftaran (aios_status = Pending Provisioning + role AIOS Client)
    CP->>Site: GET /api/control/users?status=Pending Provisioning
    Site-->>CP: Daftar user pending (tanpa password/hash)
    Admin->>CP: 4. Setujui user (persona, token limit) & minta tautan undangan
    CP->>Site: POST /api/control/users/{user}/activate
    Site->>DB: Set aios_status = "Active" (enabled = 1)
    Site->>Site: Generate one-time set-password token (expiry, sekali pakai)
    Site-->>CP: { invitation_url }
    CP-->>Admin: Tampilkan tautan undangan + kode registrasi
    Admin-->>Admin: 5. Kirim tautan manual (WhatsApp/Telegram/email sendiri)

    Admin->>CP: 6. Monitoring lintas site (token usage, user aktif, site down)
    CP->>Site: GET /api/control/metrics
    Site-->>CP: Agregat AIOS Token Usage + User.aios_tokens_used
```

### Rincian Langkah Alur 6:
1. **Registrasi Site Klien (`AIOS Managed Site`, hanya di site developer):** record registry dibuat oleh alur provisioning (§6.1) berisi `site_name`, `base_url`, `company_name`, `contact_name`, `contact_email`, dan `api_credential` (field `Password` terenkripsi berformat `api_key:api_secret`, di-mask di setiap log/error). Control plane memvalidasi `base_url` terhadap allowlist registry + wajib HTTPS (kecuali lokal): URL dibangun dari `base_url` terdaftar, memakai IP pinning `urllib3` (`_send_pinned_request` ke `target_ip` hasil `_resolve_allowed_addresses` dengan `HTTPConnectionPool`/`HTTPSConnectionPool`, header `Host`, `redirect=False`, serta `cert_reqs=ssl.CERT_REQUIRED`/`ca_certs=certifi.where()`), dan alamat metadata/link-local selalu ditolak. Loopback/RFC1918 sah karena terdaftar; guard `web-market-research` tetap terpisah karena kebijakannya berbeda.
2. **Health Check & Status Site:** Control plane memanggil `GET /api/control/health` dengan token `AIOS Control`; hasilnya **ditampilkan di dashboard** dan memperbarui `last_seen` serta `last_error` (pesan aman, tanpa traceback/detail internal) pada record registry. **Status registry tidak diubah oleh health check.** Kegagalan tidak boleh dilaporkan sebagai sukses.
3. **Antrean Pendaftaran Lintas Site:** Pendaftar **pra-site** dibaca dari `Lead` (`utm_source` = "AIOS Signup") di site developer lewat `signup_leads()`; butir ini mengatur user yang sudah berada di site klien. Control plane membaca `User` dengan `aios_status = "Pending Provisioning"` **dan role `AIOS Client`** dari tiap site klien via Control API. Filter role melekat di endpoint `/users` (bukan parameter pemanggil). Akun sistem (`Guest`, `Administrator`) tidak boleh masuk antrean. Respons memuat **nama dan email** (diperlukan untuk undangan), **tidak pernah** memuat password, hash, API key, isi `AIOS Setting`, atau data bisnis.
4. **Persetujuan & Undangan:** Saat disetujui, Control API menyetel `aios_status = "Active"` (otomatis `enabled = 1`), `aios_persona`, lalu membuat token set-password **sekali pakai + kedaluwarsa** yang diproses di site klien dan mengembalikan `invitation_url` tanpa port backend (dinormalisasi `_normalize_invitation_url`: memakai `aios_public_url` bila diset, tanpa port selain 80/443 di produksi, atau relatif `/update-password?key=...` di dev). Password tidak pernah dikirim via email; control plane hanya menampilkan tautan undangan untuk dikirim manual oleh `AIOS Admin`, dan client menyetel password sendiri di halaman `/update-password` Ekasa Desk (`UpdatePasswordView.vue`).
5. **Pengiriman Undangan:** Untuk PoC tidak ada ketergantungan SMTP. `AIOS Admin` menyalin tautan undangan (Opsi A ke `/update-password` Ekasa Desk tanpa port backend) lalu mengirimkannya lewat kanal yang sudah dipakai (WhatsApp/Telegram/email sendiri). Integrasi email otomatis (Email Queue Frappe → SMTP/Email Account) menyusul tanpa mengubah kontrak tautan.
6. **Monitoring Lintas Site:** Control plane menarik agregat (`AIOS Token Usage`, `User.aios_tokens_used`, jumlah user aktif, status site) lewat `GET /api/control/metrics`. Data mentah tetap di site klien; control plane hanya menyimpan ringkasan yang diperlukan dashboard.
7. **Audit & Pemisahan Wewenang:** Setiap panggilan Control API dicatat lewat dua jalur: file log `aios_control.log` (level `INFO`, user pelaku, site target, operasi, hasil) untuk semua panggilan termasuk penolakan, dan DocType `Activity Log` untuk aksi tulis yang berhasil (`status="Success"`), yang dapat dibaca `AIOS Admin` lewat Desk dan dibersihkan `Log Settings`. Penolakan tidak ditulis ke `Activity Log` karena row tersebut hilang saat rollback. `AIOS Control` hanya boleh operasi lifecycle & agregat monitoring — bukan menulis dokumen bisnis ERPNext. `Administrator` di site klien tidak pernah dipakai jalur ini.

---

## Alur 7 — Membuka Modul & Membaca Data ERPNext dari Desktop

Modul adalah halaman data di Ekasa Desk: daftar dokumen dan kartu angka. Alur ini **tidak memakai LLM** — murni pembacaan ERPNext dengan izin user yang sedang login.

```mermaid
sequenceDiagram
    actor Client as AIOS Client
    participant Desk as Ekasa Desk (jendela modul)
    participant API as Desktop API (aios_v1)
    participant ERP as ERPNext (site klien)

    Client->>Desk: Buka modul Sales Invoice dari Start Menu / Search
    Desk->>API: GET desktop.module?module=sales_invoice
    API->>API: Cek sesi + role AIOS Client + aios_status == "Active"
    API->>API: Paksa company = default_company site (abaikan klaim klien)
    API->>ERP: frappe.get_list + agregat (izin user berlaku)
    ERP-->>API: Baris dokumen + angka agregat
    API-->>Desk: { module, cards[], doctypes[], rows[], pagination }
    Desk-->>Client: Render jendela modul (module:sales_invoice)

    Note over Client,Desk: Agent juga bisa membuka modul:<br/>"buka Sales Invoice" → tool open_module → SSE {"type":"open_module","module":"sales_invoice"}
```

### Rincian Langkah Alur 7:
1. **Pembukaan Modul:** Pengguna membuka modul dari Start Menu (4 bidang aktif: `Sales`, `Finance`, `Accounting`, `Purchasing` — 17 modul baca-saja) atau pencarian (`Ctrl+K` → `desktop.search`), **atau** agent membukanya atas permintaan ("buka Sales Invoice", "lihat piutang jatuh tempo").
2. **Verifikasi Sesi & Status:** Endpoint desktop (`aios_v1.api.desktop.bootstrap`, `module`, `list`, `search`) memastikan sesi HTTP Frappe valid, `frappe.session.user != "Guest"`, bukan `Administrator`, memiliki role `AIOS Client`, dan `User.aios_status == "Active"` (`enabled = 1`) — sama seperti jalur lain (`docs/03` §2.2). **Gerbang aktivasi cabang (Batch B, 21 Nov 2026):** katalog modul mengikuti status cabang per client — `bootstrap.modules` dan hasil `desktop.search` hanya memuat modul cabang aktif (`MODULE_BRANCH_MAP` di `desktop_modules.py:808`, konsisten dengan `DOMAIN_BRANCH_MAP`), `desktop.module`/`desktop.list` menolak modul cabang mati dengan pesan "Modul ini tidak aktif untuk client ini." (`_definition`, `api/desktop.py:155-163`), dan tool `open_module` menolak saat eksekusi (enum tetap statis, D9). Ikon domain pada Desktop juga mengikuti cabang (`DOMAIN_BRANCH_MAP`, `desktop_domains.py:285`).
3. **Pemaksaan `Company`:** `company` diambil dari `AIOS Setting.default_company` (fallback `Global Defaults`) di sisi server. Argumen dari klien **diabaikan**, sehingga tidak ada cara membaca company lain lewat modul.
4. **Pembacaan Data:** Daftar dokumen memakai `frappe.get_list` dengan filter dasar katalog (`docstatus = 1` untuk transaksi, `disabled = 0` untuk master) dan filter klien yang diizinkan (`date_from`, `date_to`, `status`, `party` dipetakan server ke field doctype terkait; filter `q`, operator `like`, dan `search` di `desktop.py` meng-escape karakter wildcard SQL `\`, `%`, `_` lewat `_escape_like`); kartu angka dihitung sebagai agregat di server (`SUM`, `COUNT` dalam mata uang dasar `base_*` untuk transaksi atau cakupan `site` untuk master), bukan di browser.
5. **Izin Tetap Berlaku:** Karena query berjalan dengan sesi user, `AIOS Client` hanya melihat dokumen yang diizinkan `Custom DocPerm` (`read = 1, report = 1`, `docs/03` §2.1).
6. **Modul Bersifat Baca Saja:** Tidak ada tombol tulis di modul. Semua perubahan tetap lewat `Pending Action Draft` dan persetujuan manusia (Alur 5).
7. **Agen Membuka Modul:** Saat Orchestrator/AI Manager memanggil tool `open_module(module="<key>")` (sub-agent tidak memiliki tool ini), backend memvalidasi `<key>` terhadap katalog `desktop_modules.py` lalu mengirim event SSE `{"type": "open_module", "module": "<key>"}` (tanpa menambah item ke Live Agent Trace). UI menangkap event lewat `onOpenModule` dan memanggil `modules.openModule(key)` yang membuka jendela `module:<key>` serta memuat data lewat `desktop.module` — bukan jalur data terpisah, sehingga aturan izin dan `company` tetap satu.

---

## Alur 8 — Pemindaian Proaktif Tahap 1 Sales, Ringkasan, & Routing Satu Kanal (`2749d89`–`bfcf34b`)

1. **Pemicu (`hooks.py:242`, `api/sales_proactive.py`):** Berjalan harian via `scheduler_events["daily"]` (`run_daily_sales_proactive_scan`) atau manual oleh admin/owner via `trigger_sales_proactive_scan` (`POST`).
2. **Evaluasi & Dedup (`lib/sales_proactive.py`):** Memindai 3 detektor live (`quotation_followup`, `so_fulfillment`, `delivered_unbilled`), menyaring temuan yang sudah tercatat `SENT_DESK`/`SENT_TELEGRAM` pada `AIOS Proactive Insight Log` untuk tanggal dan penerima yang sama. Bila 0 temuan baru, tidak ada pesan maupun sesi baru yang dibuat.
3. **Ringkasan & Sesi Baru per Pemindaian:** Temuan baru per penerima diringkas secara deterministik (tanpa LLM; label/nama bebas disanitasi lewat `_sanitize_untrusted_label` dan diberi pemberitahuan `_DESK_INSIGHT_DATA_NOTICE`) menjadi **1 pesan** berisi jumlah & total nilai per detektor yang punya temuan + 5 temuan teratas berdasarkan `base_grand_total` terbesar. Untuk pengiriman Desk, `_create_sales_proactive_conversation` membuat **1 `AIOS Conversation` baru** (`branch="sales"`, judul `Ringkasan Proaktif Sales <YYYY-MM-DD>`).
4. **Heartbeat & Routing Satu Kanal:** Tab Desk mengirim ping `heartbeat` (`POST`) tiap 60 detik hanya saat tab aktif (`!document.hidden`; berhenti saat tab tersembunyi, tanpa LLM/token); penerima dianggap jauh bila ping berhenti `>= 300` detik (5 menit). Jika aktif di Desk -> kirim ke Desk saja (`SENT_DESK`). Jika jauh & Telegram tertaut -> kirim ke Telegram saja (`SENT_TELEGRAM`, tanpa membuat `AIOS Conversation`). Jika jauh namun belum menautkan Telegram -> simpan ke Desk dengan status `SENT_DESK` (`is_read = 0`) dan catat alasannya di `reason` serta Error Log.
5. **Polling 30 Detik, Daftar Riwayat, & Badge (`chat.ts`, `AgentPanel.vue`, `Taskbar.vue`):** Polling `get_unread_sales_insights` (endpoint baca tetap tanpa `methods=`) tiap 30 detik hanya saat `!document.hidden` (berhenti saat tab tersembunyi) memperbarui `proactiveUnreadCount` (`1` per pemindaian) dan memuat ulang daftar riwayat `sales` bila ada sesi baru tanpa reload tab. Badge tampil baik saat panel tertutup maupun terbuka dan hanya dihapus (`mark_sales_insights_read`, `POST`) setelah pengguna benar-benar membuka dan memuat isi sesi ringkasan terbaru. Pemindaian tidak pernah membuat `Pending Action Draft` secara otomatis.

## Alur 9 — Pemindaian Proaktif Tahap 2 Sales: Tujuh Detektor & Scheduler per Detektor (`cad237d`)

1. **Jadwal per Detektor (SALES-K8/SALES-K9):** Pengaturan jendela **Insight Proaktif** (`SettingsWindow.vue`, tab khusus `AIOS Client Owner`) membaca `get_detector_schedules` (endpoint baca tetap tanpa `methods=`) dan menyimpan lewat `save_detector_schedules` (`POST`, khusus admin/owner) ke Single DocType `AIOS Proactive Detector Setting`. Tiap detektor punya `enabled`, `frequency` (`daily`/`weekly`/`monthly`), `run_hour`, dan `day_of_week` (khusus `weekly`). Perubahan langsung dipakai pemindaian berikutnya **tanpa deploy**.
2. **Dispatcher (`hooks.py`, `run_detector_scheduler_dispatch`):** Entry **baru** `scheduler_events["hourly"]` memanggil dispatcher. Fungsi murni `is_detector_due(setting, now_dt)` memutuskan detektor mana yang jatuh tempo; bila tidak ada, dispatcher berhenti tanpa memindai. Entry `"daily"` Tahap 1 tetap ada dan tidak diubah.
3. **Pemindaian Gabungan Tujuh Detektor:** Bila ada detektor jatuh tempo (atau lewat endpoint manual `trigger_sales_proactive_scan` `POST` / `run_detector_dispatch_now` `POST`), `scan_all_sales_detectors` menjalankan **7 detektor sekaligus**: `quotation_followup`, `so_fulfillment`, `delivered_unbilled`, `churn_reactivation`, `purchase_pattern_reorder`, `pricing_discount_anomaly`, `intelligent_drafting`. Semua deterministik, tanpa LLM dan tanpa token AI.
4. **Dedup Berlapis:** Selain kunci per dokumen `(rule_key, reference_doctype, reference_name, insight_date, recipient_user)`, Churn memakai aturan tambahan **sekali per 7 hari** per customer (K3), dan detektor beracu baris item memakai `reference_name` komposit `<parent>::<item_code>` / `<customer>::<item_code>`.
5. **Ringkasan Pemindaian Proaktif Sales & Sesi Baru (`SALES-K10`):** Temuan baru per penerima diringkas deterministik (`build_proactive_summary`; label/nama bebas disanitasi lewat `_sanitize_untrusted_label` + `_DESK_INSIGHT_DATA_NOTICE`) menjadi **1 pesan** berisi jumlah & total nilai per detektor yang punya temuan + 5 temuan teratas, lalu dikirim ke **1 `AIOS Conversation` baru** berjudul `Ringkasan Proaktif Sales <YYYY-MM-DD>` dengan **badge 1**. Bila 0 temuan baru, tidak ada pesan maupun sesi baru.
6. **Drafting Hanya Menyiapkan Bahan (K7/K10):** Detektor `intelligent_drafting` hanya membangun payload (`customer`, `items`, `delivery_date` untuk SO, `valid_till` +14 hari). Pemindaian **tidak pernah** memanggil `create_draft`; draf tetap lahir lewat Alur 5 hanya bila karyawan meminta.
7. **Routing Kanal Tidak Berubah:** Heartbeat 60 detik, ambang jauh 300 detik, satu kanal (Desk atau Telegram), serta fallback simpan-ke-Desk dengan alasan di `reason` tetap seperti Alur 8.
