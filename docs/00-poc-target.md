# 00 — Target PoC AIOS V1 (Kontrak Acuan)

**Status:** kontrak scope PoC, 2026-10-22. **Baca dokumen ini pertama.**
**Sifat:** acuan scope/prioritas, bukan spesifikasi perilaku. Perilaku produk tetap di `docs/01`–`docs/04`; desain UI di `docs/08`; status eksekusi di `docs/05.1` §1.

Dokumen ini menjawab tiga hal yang paling sering ditanyakan ulang:

1. PoC selesai bila apa?
2. Apa yang masuk dan apa yang tidak masuk PoC?
3. Istilah yang dipakai di dokumen lain artinya apa?

---

## 1. Definisi PoC

**PoC AIOS V1** adalah satu site klien dengan data ERPNext Sales/Finance yang bisa dipakai orang bisnis dari awal sampai akhir:

> user `AIOS Client` login ke **Ekasa Desk** (Vue), membuka modul Sales/Finance, berdialog dengan tim agent, agent membaca data ERPNext lewat plugin, menyusun draft transaksi, manusia menyetujui, dokumen benar-benar masuk ERPNext, semua langkah terlihat di **Live Agent Trace**, file/artefak tersimpan di **workspace private**, token/biaya tercatat, dan `AIOS Admin` mengelola site/user/kuota dari **Developer Control Plane**.

PoC **bukan** “semua fitur di docs selesai”. PoC adalah alur end-to-end di atas yang terbukti jalan.

---

## 1.1 Flow Utama (kontrak dari owner)

**Satu-satunya definisi alur klien dari daftar sampai pakai.** Dokumen lain merujuk ke sini dan tidak menyalinnya. Fase provisioning saat ini **manual dengan sengaja**; otomatisasi menyusul di `#11` (`docs/04` §6.1).

1. **Client registrasi** di halaman `/register` (Vite). Hanya mengisi 3 hal esensial: nama lengkap, email, nama perusahaan. **Tanpa password dan tanpa pilihan negara** (negara disetel default Indonesia). Sistem membuat `Lead` (`utm_source` = "AIOS Signup") di **site developer**. (*Catatan:* pendaftaran mandiri dan tombol Daftar hanya ada di site developer; di site client tombol disembunyikan dan akses `/register` dialihkan ke login).
2. **Client menunggu** konfirmasi `AIOS Admin` (layar "Pendaftaran Diterima").
3. **`AIOS Admin` melihat pendaftar** (tab "Pendaftar" di `/aios-admin`), lalu menyiapkan site **secara manual**: `bench new-site` → install `erpnext` + `aios_v1` → setup wizard dengan email + nama client tanpa `password` (negara, mata uang, zona waktu, singkatan, COA, tahun fiskal diturunkan dari data pendaftar) → hook `setup_wizard_complete` menormalkan user client → buat user `AIOS Control` + API key/secret (`generate_keys`) → daftarkan di `AIOS Managed Site` (**aios manage site**).
4. **`AIOS Admin` mengaktifkan** user (`aios_status = "Active"`), sistem memasang `AIOS Client Owner Profile` (Role `AIOS Client Owner`) pada user pemilik pertama di site itu dan menerbitkan tautan undangan sekali pakai menuju halaman set-password di Ekasa Desk (`/update-password?key=...`, tanpa port backend — memakai `aios_public_url` atau path relatif), lalu admin mengirimnya ke client (WhatsApp/Telegram/email) bahwa app siap dipakai.
5. **Client login** dengan password yang ia buat sendiri lewat tautan itu.
6. **Client memakai app** (Ekasa Desk) di site-nya sendiri (termasuk mengatur penerima notifikasi kanal `AIOS Channel Receiver` dan menambahkan staf perusahaan dalam batas `AIOS Setting.max_users` dari jendela Pengaturan).

```mermaid
flowchart LR
    A["1. Client isi /register"] --> B["Lead di site developer"]
    B --> C["2. Client menunggu"]
    B --> D["3. Admin siapkan site manual"]
    D --> E["4. Admin aktifkan + kirim tautan"]
    E --> F["5. Client buat password, login"]
    F --> G["6. Client pakai Ekasa Desk"]
```

**Aturan induk: Frappe resmi menang.** Seluruh alur di atas memakai primitif resmi Frappe: `Lead`, setup wizard (`setup_complete`) + hook `setup_wizard_complete`, `generate_keys`, `/update-password`. Bila ada konflik dengan dokumen/`AGENTS.md`, perilaku resmi Frappe yang menang (`AGENTS.md` §2).

---

## 2. Scope final PoC

### 2.1 Wajib PoC

| Item | Peran di PoC |
|---|---|
| `#13` | Hapus adapter DB eksternal; ERPNext-first. **Sudah selesai.** |
| `#4a-1` | Fondasi skema & permission (`AIOS Token Usage`, field site, matriks `Custom DocPerm`). |
| `#4a-2` | Hapus `AIOS Tenant` & sisa relasi `tenant`; ownership per `User`. |
| `#7b` | Token accounting & approval (L8–L9). |
| `#4d` | Seed data ERPNext untuk demo Sales/Finance. |
| `#8` | Tool ERPNext wrapper + loop agent; **di sini agent mulai bisa bertindak**. |
| `H2` | Plugin & MCP Manager + 7 built-in plugin; agent punya tool lengkap dan terkontrol. |
| `H3` | Developer Control Plane = **`#11`**. |
| `H4` | Deep Finance/Sales agents: delegasi nyata, 5 event trace, token atomik = **pendalaman `#8`**. |
| `H5` | Isolated workspace/artefak: **sandbox file** berbasis Private `File`. |
| `#12` | Ekasa Desk Vue (frontend baru). |

> Catatan: katalog H2 tujuh plugin dilengkapi oleh `workspace-artifact-builder` di H5.

### 2.2 Pendukung (bukan gate PoC)

`#4b`/`#4c` (identitas/auth), `#5` (kuota site & user), `#6` (konstanta), `#9` (dispatcher router), `#10` (status docs), `#2`/`#3` (higiene repo). Boleh selesai sebelum/sesudah PoC selama tidak merusak alur utama.

### 2.3 Di luar PoC

- `H1` — multi-provider & per-agent model routing. **Ditunda**; PoC cukup satu model (suhu default `0.2` di `AIOS Setting`; parameter `reasoning`/`reasoning_effort` OpenAI ditunda ke `H1`, sedangkan tool calling `DeepSeek-R1 (legacy deepseek-reasoner)` berada di luar scope PoC tanpa penjaga runtime — lihat §6 entri `2e7ec23` & §7). `docs/02` tetap target arsitektur jangka panjang, bukan syarat PoC.
- Billing/tiering, domain/SSL per site, isolasi OS/container.
- Kedalaman 9 divisi; kontrak PoC fokus **Sales + Finance (Order-to-Cash)**. *(Catatan ekspansi pasca-PoC, 18–19 Nov & 7 Des 2026: di atas kontrak PoC ini, gelombang produk berikutnya telah mengaktifkan bidang baca-saja & agent untuk `Accounting` dan `Purchasing` serta bidang `Marketing` v1 untuk pembuatan poster/gambar produk di Ekasa Desk — total 5 cabang dapat diaktifkan, 17 modul ERPNext, 7 `planned` — serta branding default **Finto Desk / Finto OS**; aksi tulis ERPNext tetap fokus Sales + Finance dan definisi PoC tidak ditulis ulang.)*
- Server MCP eksternal untuk ERPNext (skema tool boleh dipinjam, server tidak dipakai).
- Frontend Next.js lama; akan diganti Vue.

### 2.4 Jangan menghitung dua kali

- `H3` = `#11`.
- `H4` = pendalaman `#8`.
- `H1` tidak dikerjakan untuk PoC.
- `H2`/`H5` bukan “nice-to-have”; keduanya wajib.

---

## 3. Acceptance end-to-end

PoC dinyatakan selesai bila semua poin ini bisa diamati:

1. **Data:** site klien punya Company, Item, Customer, Sales Order, Sales Invoice, dan GL Entry demo.
2. **Login & UI:** `AIOS Client` login ke Ekasa Desk Vue; modul Sales/Finance terbuka; data ERPNext tampil read-only; `company` dipaksa server.
3. **Agent & tool:** agent memakai 7 plugin (H2), membaca ERPNext lewat `erpnext-core-data`/`erpnext-financial-reports`; tidak ada SQL/DB eksternal.
4. **Delegasi & trace:** Orchestrator mendelegasikan ke sub-agent; 5 event SSE tampil di Live Agent Trace; system prompt internal tidak tampil.
5. **Draft & approval:** agent membuat `Pending Action Draft` (`CREATE`/`UPDATE_DRAFT`/`CANCEL_AND_AMEND`) dengan before → after; belum ada tulisan ke ERPNext.
6. **Approve → posting:** manusia Approve; dokumen ERPNext terbentuk; dokumen `submitted` tidak diedit/dihapus; koreksi lewat `CANCEL_AND_AMEND`.
7. **Token & biaya:** pemakaian token tercatat per user/agent/site; kuota dicek; biaya bisa dihitung.
8. **Workspace:** file/artefak disimpan sebagai Private `File` milik user dan dikaitkan ke pesan melalui relasi attachment bawaan Frappe (`File` → `AIOS Message` → `AIOS Conversation`); file lama yang masih tertaut langsung ke percakapan tetap dipertahankan; user lain tidak bisa akses; nama file disanitasi; artefak tampil di alur chat dan sebagai jendela desktop.
9. **Control plane:** `AIOS Admin` bisa melihat site, menyetujui user pending (hanya role `AIOS Client`), mengatur kuota, monitoring agregat.
10. **Keamanan & izin:** `AIOS Client` read-only ERPNext; `AIOS Control` hanya read `User` + `AIOS Token Usage`, plus satu endpoint sync konfigurasi yang sempit; tidak ada `AIOS Admin` di site klien; `Administrator` tidak tersentuh.

> **Catatan implementasi (2026-10-23):** `#8` baru menutup `CREATE`; `UPDATE_DRAFT` dan `CANCEL_AND_AMEND` dikerjakan di H4. Acceptance #5–#6 terpenuhi penuh setelah H4.

---

## 4. Urutan pengerjaan

Urutan tahap, item, dan status ada di [`docs/05.1` §1](./05.1-roadmap-perbaikan-fondasi.md).

---

## 5. Glossary

| Istilah | Arti |
|---|---|
| **AIOS Admin** | Role operator di **site developer**. `desk_access=0`; tidak dipasang di site klien. |
| **Administrator** | Root Frappe. Satu-satunya yang memakai **Frappe Desk** untuk setup/operasi darurat. Tidak pernah dimodifikasi. |
| **AIOS Control** | Role layanan di **site klien**. Tanpa login manusia; `read` `User` + `AIOS Token Usage`, plus satu endpoint sync konfigurasi yang sempit; tanpa akses DocPerm umum ke `AIOS Setting`/ERPNext. |
| **AIOS Client** | User bisnis di site klien. `Website User`, `desk_access=0`; memakai **Ekasa Desk**. |
| **AIOS Client Owner** | Role pemilik klien di site klien (`desk_access=0`, dipasang via `AIOS Client Owner Profile` pada user `AIOS Client` aktif). Mengatur penerima notifikasi kanal (`Penerima Kanal`) dan mengelola staf perusahaan (`Kelola Staf`) di Ekasa Desk. |
| **AIOS Channel Receiver** | Role penerima notifikasi kanal eksternal di site klien (`desk_access=0`, dipasang via `AIOS Channel Receiver Profile` pada user `AIOS Client` aktif). Menerima `Notification Log` (`AIOS Channel Alert`) untuk draf pesanan dan flag percakapan, dengan fallback ke `AIOS Client Owner` aktif bila belum ada penerima. |
| **AIOS Setting** | Config site: company, kuota site, plafon user aktif (`max_users`), konteks bisnis, dan **satu model LLM** untuk PoC. |
| **AIOS Token Usage** | DocType log pemakaian token/biaya per panggilan. Tidak ada link `conversation`. |
| **AIOS LLM Provider** | Registry multi-provider (H1). **Tidak dipakai di PoC**; PoC single model di `AIOS Setting`. |
| **AIOS Agent Model Route** | Mapping agent → provider/model (H1). **Ditunda** untuk PoC. |
| **Frappe Desk** | UI admin bawaan Frappe (`/app`). Bukan UI produk AIOS. |
| **Ekasa Desk** | Desktop OS produk AIOS (Vue, `docs/08`). |
| **Control Plane** | Site Frappe khusus developer untuk mengelola banyak site klien, sekaligus sumber kebenaran konfigurasi operator (model, provider, plugin). |
| **Client Site** | Satu site/DB per klien (`1 Client = 1 Site`). |
| **Sandbox** | Batas eksekusi agent: tanpa shell, tanpa jaringan bebas, tanpa file server di luar `File`, tanpa SQL, identitas tak bisa dipalsukan, delegasi maks. 2, tulis ERPNext lewat approval. |
| **AIOS Branch Activation** | DocType `Single` tingkat site — **satu-satunya sumber kebenaran status cabang per client**. Child table `branches` (`branch_key` Data + `enabled` Check) dan flag `seeded` (`Check`, read-only) yang mengunci penyemaian sekali jalan; dibaca `aios_v1/lib/branch_activation.py` dengan cache + invalidasi `on_update`, fail-closed. |
| **Cabang aktif per-client** | Himpunan cabang yang aktif untuk **satu site** (`get_active_branches()`, `branch_activation.py:34`) — bukan konfigurasi global. Hanya `sales`, `finance`, `accounting`, `purchasing`, dan `marketing` yang bisa diaktifkan (`ACTIVATABLE_BRANCHES`, `branch_activation.py:27`; `LEGACY_DEFAULT_BRANCHES` untuk site lama tetap 4 cabang non-marketing); registry agen mendefinisikan cabang lain yang tidak diaktifkan di fase ini. |
| **Seed logic** | Penyemaian sekali jalan lewat flag `seeded` (`seed_branch_activation`, `branch_activation.py:122-145`): site baru (`after_install` → `seed_branch_activation(branches=())`, `setup.py:74`) mulai **0 cabang aktif**; site lama (`after_migrate` → tanpa argumen/`None`, `setup.py:85`) memakai 4 cabang legacy. `()` berarti sengaja kosong, hanya `None` yang berarti pakai default; pilihan operator tidak pernah ditimpa migrate berikutnya. |
| **Gerbang cabang DocType target** | Gerbang draf sejak 21 Nov 2026: draf hanya bisa dibuat/dieksekusi bila **cabang pemilik DocType target** aktif (`DRAFT_DOCTYPE_BRANCH_MAP`, `draft_manager.py:50-61`), berlapis di pembuatan dan eksekusi — terpisah dari cabang worker; cross-branch diizinkan (Finance boleh membuat draf Sales selama Sales aktif). |
| **D6** | Keputusan aktivasi cabang: riwayat cabang yang dimatikan **disembunyikan, bukan dihapus** — daftar/katalog dikosongkan, akses langsung ditolak, dan seluruh data muncul kembali utuh saat cabang dinyalakan lagi. |
| **H1–H5** | Tahap di `docs/06`; H1 ditunda, H2–H5 masuk PoC. |
| **`#n`** | Item roadmap di `docs/05.1`. |

> **Konvensi Pemisahan 6 Istilah (wajib saat menulis/menyunting `docs/`):**
> 1. **Kode `K1–K12`:** Dilarang menulis `K1..K12` mentah; bedakan menjadi `Audit-R1/R2 [SEC-K1..K11]` (keamanan), `Sales-Proaktif [SALES-K1..K12]` (detektor Sales), dan `Fondasi-Higienitas [HYG-K1..K11]` (higienitas `#0–#3`).
> 2. **Penomoran `"Ronde"`:** Selalu tulis lengkap `Audit Keamanan Ronde 1–5 (26–30 Nov 2026)` vs `Unifikasi Pola Tampilan UI Ronde 1–7 (25–26 Nov 2026)` — jangan menulis `"Ronde N"` tanpa konteks.
> 3. **Label `R1`:** Gunakan `Risiko R1`–`Risiko R5` untuk daftar risiko di `docs/09` §0/§R, dan tulis utuh `DeepSeek-R1 (legacy deepseek-reasoner)` untuk model LLM (jangan disingkat `R1`).
> 4. **Gabungan Sales vs Push Draf:** Gunakan `Ringkasan Pemindaian Proaktif Sales (build_proactive_summary)` untuk detektor Sales vs `Coalescing Push Telegram Draf Pesanan (Opsi 2A, jendela 5 menit)` untuk notifikasi draf (hindari frasa `"ringkasan gabungan"` untuk Opsi 2A).
> 5. **Istilah `"injeksi"`:** Gunakan `Penyuntikan Paksa (Server-Side Binding) allowed_company/user_id` untuk konteks `execute_tool`, dan tulis utuh `Prompt Injection` / `Anti-Prompt-Injection` / `sinyal rule prompt_injection (high)` untuk serangan/guard LLM.
> 6. **Istilah `"server-side"`:** Jangan menulis `"server-side"` tanpa objeknya; bedakan menjadi `Validasi Snapshot before & ALLOWED_DRAFT_DOCTYPES (H4)`, `Proyeksi Katalog Cabang Publik (list_branches)`, `Pratinjau .xlsx Server-Side (openpyxl+defusedxml, Ronde 3)`, dan `Verifikasi Konfirmasi Eksplisit & Tantangan Snapshot draft_hash 2-Langkah di Server (Ronde 5 P0)`.

---

## 6. Keputusan yang mengikat (decision log)

| Tanggal | Keputusan |
|---|---|
| 2026-10-22 | Target PoC = fondasi + `#8` + H2 + H3 + H4 + H5 + `#12`; **H1 skip**. |
| 2026-10-22 | `H3` = `#11`; `H4` = pendalaman `#8`; jangan dikerjakan dua kali. |
| 2026-10-22 | `H2` wajib PoC: plugin manager + 7 built-in plugin; tanpa H2 agent cuma punya 3 plugin ERPNext. |
| 2026-10-22 | `H5` wajib PoC: sandbox file/workspace Private `File`; bukan demo opsional. |
| 2026-10-22 | PoC satu model; config di `AIOS Setting`. UI provider/model nanti di `#11` (frontend baru), bukan `#4a-1`. |
| 2026-10-22 | `AIOS Admin` `desk_access=0`, hanya site developer; site klien hanya `AIOS Client` + `AIOS Control` + `Administrator`. |
| 2026-10-22 | `AIOS Token Usage` tanpa link `conversation`; field: `user`, `provider`, `model`, `branch`, `agent`, `input_tokens`, `output_tokens`, `total_tokens`, `cost`. |
| 2026-10-22 | `AIOS Token Usage.cost` dalam IDR. |
| 2026-10-22 | `AIOS Admin` tidak dibuat per client site; hanya control plane di `#11`. |
| 2026-10-22 | Setup wizard Frappe diselesaikan job provisioning `#11`; client tidak pernah melihat/mengisi wizard atau memakai `Administrator`. |
| 2026-10-22 | `AIOS Tenant` dihapus; scope tenant diganti `user`; `1 Client = 1 Site`. |
| 2026-10-22 | `System Manager` tidak boleh write/create/delete `AIOS Setting`; hanya `Administrator`. |
| 2026-10-22 | Antrean pending wajib filter role `AIOS Client`; `Guest`/`Administrator` tidak boleh muncul. |
| 2026-10-22 | `User.aios_status` tidak punya default; registrasi mengisi eksplisit. |
| 2026-10-22 | Kuota PoC = satu gerbang site: `AIOS Setting.site_token_limit` vs `site_tokens_used`; `User.aios_token_limit` **bukan** gerbang (dihapus di `#5`), `User.aios_tokens_used` = statistik harian; counter site + user di-reset harian, ledger `AIOS Token Usage` tetap. |
| 2026-10-22 | Status `Pending Action Draft`: `PENDING_APPROVAL` → `APPROVED` → `EXECUTED` (hanya setelah dokumen ERPNext dibuat) / `REJECTED` / `EXPIRED`; `COMPLETED` dihapus. |
| 2026-10-23 | Konfigurasi operator (model LLM, provider, plugin) **global lintas semua site klien**: satu sumber kebenaran di site developer, disalin ke tiap site klien lewat Control API (bentuk *push*). Semua klien memakai konfigurasi yang sama; tidak ada override per site maupun per user. Konsekuensi yang diterima: kredensial LLM terkonsentrasi di database developer. |
| 2026-10-23 | `#8` menutup `CREATE` saja; `UPDATE_DRAFT` dan `CANCEL_AND_AMEND` dipindah ke H4. Loop tool maksimal 6 putaran; event tool call Orchestrator tidak dikirim di `#8`. |
| 2026-10-23 | Plugin `workspace-artifact-builder` dipindah dari H2 ke H5; H2 melengkapi katalog tujuh plugin melalui plugin artefak H5. |
| 2026-10-23 | H2 fase 2 (`cf77edf`) menambahkan `quant-calculator` dan `document-intelligence`; lima dari tujuh plugin terdaftar. `workspace-artifact-builder` di H5; `web-market-research` dan MCP menyusul fase 3. |
| 2026-10-26 | File baru dikaitkan per pesan memakai attachment bawaan Frappe (`AIOS Message`); file lama yang langsung tertaut ke percakapan tidak dihapus dan tetap dapat diakses. |
| 2026-10-29 | **Frappe/ERPNext resmi menang** atas docs dan `AGENTS.md` bila berbeda. Konflik dilaporkan, docs diperbarui mengikuti Frappe. |
| 2026-10-29 | Registrasi **tanpa password dan tanpa pilihan negara**. Form hanya 3 field esensial: nama, email, perusahaan (negara default Indonesia). |
| 2026-10-29 | Penampung pendaftar pra-site = `Lead` bawaan ERPNext di site developer, ditandai `Lead.utm_source` = "AIOS Signup". Tanpa Custom Field `app_source`. |
| 2026-10-29 | Setup wizard (fase manual) dijalankan admin dengan email + nama client, **tanpa `password`**. Password dibuat client sendiri lewat tautan `/update-password`. |
| 2026-10-29 | Hook resmi `setup_wizard_complete` mencabut `System Manager` dari user client hasil wizard dan memasang `AIOS Client Profile`. |
| 2026-10-29 | Site developer ditandai `aios_site_role = "developer"` di `site_config.json`; registrasi ditolak di site lain. |
| 2026-10-29 | Pendaftaran user ke-2 dst (C1), `max_users` (C2), dan pengisian `contact_email` dari `Lead` (A4) ditunda; di luar Flow Utama. |
| 2026-11-06 | Refactor `owner_user`: hapus field `owner_user` dari `AIOS Telegram Setting`, `AIOS Channel Thread`, dan `AIOS Conversation Flag`; ganti dengan Role `AIOS Channel Receiver` (`AIOS Channel Receiver Profile`) dan `AIOS Client Owner` (`AIOS Client Owner Profile`), validasi 3 lapis (wajib `AIOS Client` aktif), helper `get_channel_recipients()` dengan fallback ke `AIOS Client Owner` aktif, dan akses draf kanal bagi penerima aktif (Opsi A). |
| 2026-11-06 | Implementasi `AIOS Setting.max_users` (divalidasi di `User.before_insert` & `User.validate`) dan fitur mandiri pemilik klien (`AIOS Client Owner`) melalui 2 menu baru di Pengaturan Ekasa Desk: **Penerima Kanal** dan **Kelola Staf** (membuat staf `AIOS Client` aktif + tautan `/update-password?key=...` sekali pakai, suspend/re-activate staf, dan buat ulang tautan undangan). |
| 2026-11-18 | **Lapis A + Hand-off Opsi B selesai:** 6 modul baru ditambahkan (`Delivery Note`, `Item Price`, `Journal Entry`, `GL Entry`, `Account`, `Company` — bidang `Accounting` aktif, baca-saja) + persona agent `Accounting` (Opsi A) + hand-off antar-bidang Opsi B (`handoff_to_branch`, mode `confirm`/`auto`). |
| 2026-11-19 | **Batch 1 Purchasing + Branding Finto OS/Fino (B2) + Agent Purchasing selesai:** 3 modul Purchasing (`Purchase Order`, `Purchase Receipt`, `Supplier Quotation` — total 17 modul, 4 bidang aktif, 7 `planned`, modul baru baca-saja dan aksi tulis tetap Sales + Finance); tujuan utama AIOS ditegaskan sebagai **AI Agent (1 agent per bidang, modul Desk adalah tempat kerja agent)**; branding B2 (`0C` Desain & Mode Warna dipisah, `A3` taskbar ikut Mode Warna, `B3` lockup penuh, `C1` Fino kontekstual, `D2` boot penuh, `Finto` default, wordmark `Finto Desk/OS`, glass login/register/pending, favicon); Agent Purchasing Opsi A selesai (`purchasing-manager` baca-saja, `_PRIORITY_BRANCHES` 4 cabang). Kontrak PoC di §2.3/§3 tetap Sales + Finance; ekspansi di atas adalah gelombang produk di atas kontrak tersebut. |
| 2026-11-20 | **Tahap 2 Sales selesai (`cad237d`):** empat detektor baru — `churn_reactivation` (jeda beli >= 75 hari, dedup sekali per 7 hari), `purchase_pattern_reorder` (median interval - 7 hari, minimal 3 pembelian), `pricing_discount_anomaly` (diskon > 20% bukan `pricing_rules`, plus overprice), dan `intelligent_drafting` (bahan draf dari pembelian terakhir, `valid_till` +14 hari, tanpa membuat draf otomatis) — sehingga pemindaian gabungan menjadi **7 detektor**; custom scheduler per detektor lewat Single DocType `AIOS Proactive Detector Setting` + entry `scheduler_events["hourly"]` baru tanpa mengubah entry `daily` Tahap 1; tab **Insight Proaktif** di Pengaturan (khusus `AIOS Client Owner`) dengan dropdown kustom `FintoSelect`; tool `predict_customer_churn_risk` dibangun (skill churn menjadi aktif, 6 aktif / 82 dormant); lookback Churn 730 hari dan Drafting 180 hari. DocType baru termigrasi di site developer dan site klien. Tes 11/11, 29/29, 10/10, 5/5 hijau. |
| 2026-11-20 | **Tahap 1 Sales selesai (`2749d89`, `c08dfaf`, `b4e0c7a`, `bfcf34b`):** notifikasi approval `Quotation` ke tamu (`draft_manager.py`); 3 detektor proaktif (`quotation_followup` H-3..H+0 + kedaluwarsa H+7, `so_fulfillment` waspada H-2 & lewat `delivery_date` >=1 hari dengan pisah `partial`/`unshipped`, `delivered_unbilled` umur >=3 hari `per_billed < 100`, urut `base_grand_total` terbesar); dedup per dokumen di `AIOS Proactive Insight Log` (migrasi dev + client); `scheduler_events["daily"]` + endpoint manual `trigger_sales_proactive_scan` (admin/owner); 1 pesan ringkasan per pemindaian per penerima (jumlah & total nilai per detektor + 5 teratas, 0 pesan bila 0 temuan baru); tiap pemindaian membuat 1 `AIOS Conversation` baru berjudul `Ringkasan Proaktif Sales <tanggal>` di Desk (Telegram tanpa sesi); routing satu kanal (Desk jika heartbeat 60s aktif <=5 menit, fallback Telegram jika jauh & terlink, simpan Desk + log alasan bila belum link); badge 1 per pemindaian di Desk (tampil saat panel tertutup maupun terbuka, hilang setelah sesi ringkasan dibuka) + refresh daftar riwayat otomatis; perkaya 3 skill `sales_representative`; scenario seed `DEMO` terpisah; perbaikan panel melayang 62px (`10px` `.agent-panel`/`.flyout`, `14px` `.toasts`). Custom scheduler per detektor dicatat sebagai kebutuhan berikut, bukan Tahap 1. |
| 2026-11-20 | **D1–D14 aktivasi cabang per-client dikunci (16:09 WIB):** status cabang dibaca dari DocType `AIOS Branch Activation` per site (bukan konstanta registry); D6 riwayat disembunyikan saat cabang mati, bukan dihapus; D8 domain mengikuti cabang (1:1 untuk 6 kunci beririsan: `sales`, `finance`, `quality`, `manufacturing`, `accounting`, `purchasing`); D9 enum tetap, validasi saat eksekusi; D12 aktivasi cabang = gerbang masuk di atas `AIOS Plugin Scope`; D13/peta anti-bloat DocType: DocType baru hanya bila domain konfigurasi dan aturan aksesnya berbeda; D14 tes lama yang mengunci perilaku boleh disesuaikan. |
| 2026-11-20 | **Telegram melekat pada bidang Sales (18:06 WIB, dikoreksi 18:08 WIB):** saat Sales mati fitur Telegram di-disable, tampil nonaktif di Pengaturan dengan catatan "Fitur ini hanya tersedia untuk bidang Sales", dan **tanpa** kondisi poller membalas pesan. |
| 2026-11-20 | **Split batch aktivasi cabang dikerjakan terpisah per batch (18:06 WIB):** A = seed logic P0 D5, B = gerbang katalog/akses modul + D6 parsial, C = gerbang cabang DocType target (Finance), D = Telegram; docs sync hanya setelah semua batch selesai. |
| 2026-11-20 | **Finance mengikuti rekomendasi gate cabang DocType target (Opsi A):** validasi ganda di pembuatan dan eksekusi; aturan cross-branch = **cabang target harus aktif**, bukan harus sama dengan cabang worker — Finance boleh membuat draf Sales selama Sales aktif. |
| 2026-11-21 | **Batch A selesai (`7840b08`) — seed logic P0 D5:** hanya `None` berarti default legacy (4 cabang); `()` berarti sengaja kosong sehingga site baru (`after_install`, `setup.py:74`) mulai 0 cabang aktif dan site lama (`after_migrate`, `setup.py:85`) tetap 4 cabang; flag `seeded` mencegah pengisian ulang pilihan operator. |
| 2026-11-21 | **Batch B selesai (`7ddab71`) — gerbang katalog modul & riwayat (D6):** peta `MODULE_BRANCH_MAP` di `desktop_modules.py` (17 modul → cabang, konsisten dengan `DOMAIN_BRANCH_MAP`, tervalidasi saat import); `bootstrap`/`search`/`module`/`list` hanya melayani modul cabang aktif; tool `open_module` menolak saat eksekusi (enum tetap, D9); akses langsung riwayat cabang mati ditutup: `get_conversation`, rename/pin/archive/delete conversation, `get_draft` (draf tanpa cabang tetap boleh), `approve_and_execute_draft` (cabang worker), `list_my_files`, dan badge proaktif — semuanya menyembunyikan/menolak tanpa menghapus data. |
| 2026-11-21 | **Batch C selesai (`2add1ed`) — gerbang cabang DocType target untuk draf:** `DRAFT_DOCTYPE_BRANCH_MAP` (`draft_manager.py:50-61`) — Quotation/Sales Order/Sales Invoice/Delivery Note → `sales`, Purchase Order → `purchasing`, Payment Entry → `finance`, Journal Entry → `accounting` — dengan validasi ganda di pembuatan (`create_draft` + tool `erpnext_action_draft_create`) dan eksekusi (`execute_draft` kode `BRANCH_INACTIVE` + approval sebelum status berubah); `confirm_draft_cash_payment` digerbang (menulis Payment Entry → finance), `reject_draft` tetap tanpa gerbang (hanya menandai status, tidak menulis ERPNext). |
| 2026-11-21 | **Batch D selesai (`a1a8ef4`) — Telegram dinonaktifkan saat Sales mati:** `create_link_token` ditolak dengan pesan terkunci, kontrol Telegram di Pengaturan nonaktif + catatan, `get_link_status` tetap bisa dibaca, putus tautan tetap bisa dijalankan (rotasi khusus putus tautan tanpa `get_manager`, `linking.py:273-292`), tanpa kondisi poller membalas. |
| 2026-11-21 | **Keadaan site disengaja untuk pengujian (09:50 WIB):** client `aios-client1.localhost` 3 cabang aktif (Sales mati), dev `aios-v16.localhost` 4 cabang aktif; jangan aktifkan ulang Sales di client. |
| 2026-11-26 | **Audit Keamanan Ronde 1 (P0, `3b218dd`):** `report_guard` mengabaikan parameter `user` HTTP dan memakai `frappe.session.user`; 8 endpoint mutasi `sales_proactive`/`draft_manager` dikunci `methods=["POST"]`; store Pinia & window manager di-reset saat `logout()`; `aios_status` kosong/`None` ditolak di `on_login` & `auth_hooks`; `save_company_persona` dibatasi hanya `AIOS Client Owner` aktif; polling lonceng beralih ke endpoint ringan `bell_counts`; polling 30–60s dijeda saat `!document.hidden`; izin baca `Guest` atas `Item`/`Item Price` sengaja dipertahankan untuk katalog Telegram. |
| 2026-11-26 | **Audit Keamanan Ronde 2 (P1, `8edeb9d`):** `list_conversations` dibatasi 20/halaman (`offset`, `has_more`, batas offset 10.000) dengan infinite scroll; fallback `clients[0]` dihapus dari monitoring (`company_id` & role `AIOS Client` wajib); `_escape_like` diterapkan pada filter/pencarian desktop; `control_client` menegakkan IP pinning via `urllib3` + TLS SNI; `on_login` menyeragamkan pesan gagal ke `"Invalid login credentials"`. |
| 2026-11-26 | **Audit Keamanan Ronde 3 (`969d11d`):** tool `mcp__*` digerbang branch aktif, non-Guest, non-Telegram, dan non-konsultasi; **Opsi 3** mengganti pratinjau `.xlsx` SheetJS frontend menjadi **Pratinjau .xlsx Server-Side** (`workspace.preview_xlsx`, `openpyxl`+`defusedxml`, maks 200 baris); **Opsi A (sebagian)** mempertahankan `pypdf>=6.15.0` bersama `defusedxml==0.7.1` dengan jadwal upgrade `pypdf` bareng Frappe v16 sebelum go-live; baseline AST tercatat 72 endpoint whitelisted; aturan batas shortcut Ponytail ditambahkan ke `AGENTS.md`. |
| 2026-11-27 | **Audit Keamanan Ronde 4 (`754f7d1`):** IP pinning `mcp_client` eksternal ditegakkan (`_PinnedNetworkBackend`/`_pinned_mcp_client`, blokir DNS privat/loopback/`::ffff:`/mixed DNS, tanpa redirect); workflow CI diperkeras (`permissions: contents: read`, SHA-pinned actions, `pip-audit`, job `frontend` + `npm audit`, `gitleaks`); `register_account` dikunci `methods=["POST"]`; **Opsi A tautan undangan** memindahkan halaman set-password ke Ekasa Desk (`UpdatePasswordView.vue`) dengan `_normalize_invitation_url` melarang port backend (`aios_public_url` atau path relatif `/update-password?key=...`); frontend mengirim `X-Frappe-CSRF-Token` secara kondisional saat login/tersedia dan tanpa token saat guest. |
| 2026-11-27 | **Audit Keamanan Ronde 5 (P0, `3042779`):** konfirmasi aksi draf 2-langkah beralih ke **Verifikasi Konfirmasi Eksplisit & Tantangan Snapshot `draft_hash` 2-Langkah di Server** dengan allowlist/blocklist eksplisit (menggantikan kebijakan "tanpa daftar kata kunci"); harga, diskon, dan resolusi customer dikunci (`FORBIDDEN_SALES_*`, `Standard Selling` tamu, `approved_snapshot`, `server_summary` di Approval Card); kolom `Item` tamu dibatasi 6 field `GUEST_ITEM_PUBLIC_FIELDS` dengan query `disabled=0 AND is_sales_item=1`; eksfiltrasi ditutup lewat blokir query string `web_fetch`, session taint 1800s, dan larangan gambar Markdown (`md.disable('image')`, `FORBID_TAGS`); output tool dibungkus `[UNTRUSTED_TOOL_DATA]` + aturan `Anti-Prompt-Injection`. |
| 2026-11-28 | **Audit Keamanan Ronde 5 (P1, `86de33a`):** ringkasan sesi Context Compactor disisipkan sebagai `role: "user"` bertanda `[UNTRUSTED_SESSION_SUMMARY]` (bukan `system`); hand-off Opsi B memakai `handoff_token` HMAC-SHA256 sekali pakai (TTL 900s) + validasi conversation + tag `[DATA RUJUKAN]`/`[UNTRUSTED_ATTACHMENT_SNIPPET]`; nama/label bebas disanitasi; `predict_customer_churn_risk` diisolasi ketat per company aktif; pencabutan tautan Telegram berjalan otomatis saat user dinonaktifkan; argumen tool divalidasi terpusat di dispatcher + pengerasan batas skema & konfirmasi 2-langkah MCP. |
| 2026-11-30 | **Audit Keamanan Ronde 5 (P2, `42d5d2a`):** batas 5 draf tamu/hari per `chat_id`; **Coalescing Push Telegram Draf Pesanan (Opsi 2A, jendela 5 menit)** (`#1` normal, `#2` push gabungan, `#3+` diam; `Notification Log` tetap per draf); sinyal rule `prompt_injection` (`high`) menahan pembuatan draf dalam 1 turn yang sama (`DRAFT_HELD_SECURITY_FLAG`); `explain.py` membungkus transkrip dengan `[UNTRUSTED_TRANSCRIPT_DATA]`; `open_window` dilarang pada konsultasi read-only (`CONSULTATION_FORBIDDEN_TOOLS`); `_run_subagent` meneruskan `user=user` dan menyetel `frappe.set_user(user)` selama `execute_tool`. |
| 2026-11-30 | **Dukungan Thinking Model & Tool Calling (`2e7ec23`):** passthrough `extra_content` (`thought_signature`) dan `reasoning_content` di seluruh 3 loop tool-call (`_run_subagent`, `consult_readonly`, `handle_stream`) tanpa menampilkannya ke stream teks/UI; suhu model tetap `0.2`; dukungan parameter `reasoning`/`reasoning_effort` OpenAI ditunda ke `H1`; tool calling pada `DeepSeek-R1 (legacy deepseek-reasoner)` berada di luar scope tanpa penjaga runtime (keputusan dokumentasi saja). |
| 2026-12-05 | **Guest Telegram Server-Owned State Machine (`e94adc6`..`da1ba01`):** jalur `Guest` Telegram (`effective_user == "Guest"` di `dispatch.py`) dipindahkan dari tool-calling bebas ke state machine deterministik di server (`guest_state.py`, `guest_catalog.py`, `guest_extractor.py`, `guest_narrator.py`, `guest_order_flow.py`) dengan state & jejak di Redis (nol DocType/migrasi DB per D13); lolos uji live `aios-client1.localhost` (`DRF-2026-12-00015..00017`), menutup Temuan 18, 19, 20, dan 31, sementara jalur staf Ekasa Desk dan karyawan tertaut tidak diubah. |
| 2026-12-07 | **Bidang Marketing v1 — Pembuatan Gambar Post (`e8f7864`..`c3813eb`):** cabang ke-5 `marketing` (`marketing-manager` + `poster-designer`) aktif per client via `AIOS Branch Activation` tanpa DocType baru (D13): 4 `Section Break` di `AIOS Setting` (*Image Generation* `agnes_ai`/`cloudflare_workers_ai`/`openai_compatible` + *Web Search* `tavily` header `Authorization: Bearer`/`serper`/`brave`), `IMAGE_EXTENSIONS` (`png`/`jpg`/`jpeg`/`webp`, validasi magic-bytes, blokir SVG), Opsi D analisis visual foto produk Server-Auto + Redis cache 24 jam (`marketing_vision.py`), Opsi A Poster Blueprint + Strategi 1 revisi (tetap referensi foto upload asli + Design Plan 6 butir utuh), kalimat positif murni anti-leak, Vision Verifier (`marketing_verifier.py`, maks 2x retry), serta UI `Studio Konten & Poster` + Galeri Poster; lolos uji live `aios-client1.localhost` pada Agnes AI (`poster_festival_12_125b9722.png`) dan Cloudflare Workers AI (`pure-natural-care-zen-spa-posterdf9760.jpg`). Opsi C (Visual AI + Layout HTML/CSS → PNG) disimpan untuk Fase 1.5; auto-posting Instagram untuk Fase 2 (`docs/superpowers/specs/2026-12-07-marketing-poster-design.md`). |
| 2026-12-07 | **Kompatibilitas Universal Model Thinking & UI Disclosure:** `llm_client.py` (`_ThinkingStreamSplitter`, `strip_thinking_blocks`) memisahkan `<thought>`/`<think>` lintas chunk, `delta.reasoning_content`, dan `delta.reasoning` dari `delta.content`, mencatat SSE error chunk & `finish_reason` abnormal ke `Error Log`, serta melakukan retry 1x `chat_completion` ke `AIOS Setting.default_max_tokens` bila terpotong (`finish_reason="length"` atau hasil bersih kosong); `base_manager.py` menyiarkan thinking melalui event SSE `thinking` khusus Finto Desk (sesi-only tanpa skema DB `AIOS Message` dan tetap tersembunyi di Telegram/`Guest`); `AgentPanel.vue` + `base.css` menambah blok collapsible `"Proses berpikir"` dan menyeragamkan header disclosure (`"Proses berpikir"` & `"Langkah agent"`) dengan `<button type="button" :aria-expanded>` dan chevron berotasi di kiri tanpa label link biru bergaris bawah; `AIOS Setting` tetap tanpa field `reasoning_effort` (`H1` tetap ditunda). |

---

## 7. Known gaps (status kode, bukan target)

| Gap | Dampak |
|---|---|
| ~~`AIOS Setting` JSON masih kurang `max_users`~~ | ✅ `max_users` sudah ditambahkan ke `AIOS Setting` dan divalidasi di `User.before_insert` & `User.validate` (`setup.py::validate_max_users`). |
| ~~`User.aios_token_limit` masih terpasang~~ | ✅ Dibersihkan di `#5`: definisi dihapus dari `setup.py`, dokumen Custom Field dibuang lewat `delete_custom_fields` (patch `v1_0.delete_aios_token_limit_field`), kolom `tabUser` di-trim per-doctype. `User.aios_tokens_used` tetap dipakai. |
| `AIOS Admin` role/profile lama masih ada di site existing (`desk_access=0`, tanpa DocPerm); tidak dibuat di site baru | Role/profile control plane menyusul `#11`. |
| ~~`/api/monitoring` masih pakai `AIOS Tenant`~~ | ✅ Dipindah ke `User` + `AIOS Token Usage` di `#4a-2`. |
| ~~`register_account` masih membuat `User` (dengan password)~~ | ✅ Diselesaikan: membuat `Lead` di site developer (`utm_source = "AIOS Signup"`) tanpa password, dengan guard `aios_site_role`. Flow Utama langkah 1–2 terpenuhi. |
| ~~Tab "Pendaftar" + `signup_leads()` belum ada~~ | ✅ Diselesaikan di `aios_v1/api/control_plane.py` + `admin/`. |
| ~~Hook `setup_wizard_complete` belum ada~~ | ✅ Diselesaikan (`aios_v1.setup.normalize_wizard_user`). |
| ~~`activate_user` belum menerbitkan tautan `/update-password`~~ | ✅ Diselesaikan (`control.py::activate_user` menerbitkan `invitation_url` + memasang `AIOS Client Owner Profile`). |
| ~~Notifikasi approval `Quotation` ke tamu belum terkirim~~ | ✅ Diselesaikan di Tahap 1 Sales (`2749d89`): `_create_and_submit` menyertakan `valid_till` dan `approve_and_execute_draft` mengirim kabar tamu untuk `Quotation`. |
| ~~Pengaktifan cabang per client belum dibuat~~ | ✅ Selesai di Batch A–D (`7840b08`, `7ddab71`, `2add1ed`, `a1a8ef4`): status cabang per client dibaca dari DocType `AIOS Branch Activation` (`lib/branch_activation.py`, fail-closed + seed logic), `_PRIORITY_BRANCHES` dihapus dari `plugin_manager/registry.py`; katalog modul/domain, akses modul & tool, riwayat (D6), draf (gerbang cabang DocType target), dan Telegram kini mengikuti status cabang per client. Pengelolaan lewat Frappe Desk oleh role admin (`System Manager`/`AIOS Admin`, DocPerm `aios_branch_activation.json`). |
| Server testing Ekasa belum terverifikasi ulang | Kondisi runtime/migrate di server testing belum diverifikasi ulang sejak 16 Nov 2026. |
| ~~Hold draf `prompt_injection` (`high`) hanya berlaku 1 turn (Temuan 20)~~ | ✅ Diselesaikan & lolos live (`0ec5a69` di `aios-client1.localhost`): fast-path konfirmasi `guest_order_flow.py` dan `erpnext_action_draft_create` memeriksa `AIOS Conversation Flag` (`rule_key="prompt_injection"`, `severity="high"`, `status="Open"`) per `conversation_id` sesudah cek `frappe.local` Turn 1, sehingga hold bertahan lintas-turn sampai staf menutup flag atau pengguna merotasi percakapan (`/start`/`/clear`). |
| Tool calling `DeepSeek-R1 (legacy deepseek-reasoner)` tanpa penjaga runtime | Tidak ada validasi runtime yang menolak kombinasi model tersebut dengan tool calling (`llm_client.py`/`aios_setting.py`/`base_manager.py`); bergantung pada disiplin konfigurasi operator. |
| Upgrade `pypdf` menunggu jadwal Frappe v16 sebelum go-live | Terpin `pypdf>=6.15.0` (terpasang `6.15.0`) bersama `defusedxml==0.7.1`; pembaruan penuh ke versi baru ditunda hingga kompatibel dengan rilis Frappe v16 sebelum go-live. |
| Sisa konsolidasi teknis pasca-audit (rincian di `docs/09`) | Meliputi 6 sisa minor di HEAD `2e7ec23`: `usePetStore`/`lockError` saat logout (`Audit-R1/R2 [SEC-K3]`), `"Akun belum aktif"` di `validate_aios_status`/`desktop.py:141` (`Audit-R1/R2 [SEC-K11]`) & `sync_aios_status_enabled:371` (`Audit-R1/R2 [SEC-K5]`), `like` tanpa `_escape_like` di `erpnext_action_drafts.py:479` (`Audit-R1/R2 [SEC-K9]`), `admin/src/App.vue` belum format URL relatif, `12` endpoint tanpa `methods=` (plus belum ada test AST otomatis untuk angka 72), serta 2 test dengan ekspektasi lama (`test_authz_user_isolation.py:191` & `test_auth_switch_contract.py:25`). |

---

## 8. Cara baca untuk agent

1. **`docs/00` (dokumen ini)** — target & scope.
2. **`docs/05.1` §1** — status nyata tiap item.
3. **`docs/README.md`** — indeks & klasifikasi dokumen.
4. **`docs/01`–`docs/04`, `docs/08`** — spesifikasi perilaku/UI sesuai kebutuhan.
5. **`docs/06`** — detail H2–H5; **H1 ditunda**, jangan mulai dari sini.

> Jangan mulai dari `docs/06` tanpa membaca `docs/00`. `docs/06` adalah detail tahap, bukan definisi target PoC.
