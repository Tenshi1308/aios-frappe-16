# Perbaikan Unifikasi Pola Tampilan Finto Desk (Ronde 3) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans — kerjakan secara **native** (tanpa subagent-driven, sesuai keputusan Ten). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Menyelesaikan 6 kelompok perbaikan lanjutan Finto Desk (Ronde 3) dari temuan tinjauan manual Ten atas Ronde 2 — menyelaraskan pill saran chat ke 780px, menyederhanakan filter modul menjadi ringkas (date-range custom bertema, dropdown status dinamis, pencarian gabungan ID/pihak dengan debounce, ikon reset tanpa tombol Terapkan), menyingkat label chip detektor, memindahkan tema tampilan ke tab Desain sebagai toggle geser 3 posisi, meringkas kartu kuota site, serta membedakan ikon navigasi Settings — lalu menyinkronkan dokumen desain.

**Architecture:** Pola bersama baru yang muncul di lebih dari satu tempat (komponen `FintoDateRange.vue`, toggle geser 3 posisi di `base.css`, dan tipe/opsi filter dinamis dari `desktop_modules.py`) didefinisikan di satu sumber kebenaran terlebih dahulu sebelum komponen lain memakainya. Opsi status modul diambil dinamis dari metadata DocType ERPNext (`frappe.get_meta`) tanpa hardcode daftar statis. Tidak ada perubahan pada angka Command Center (`5` teratas, `20` per halaman), keputusan `D1`–`D6`, maupun alur persetujuan.

**Tech Stack:** Vue 3 + TypeScript + Vite (`frontend/`), CSS design tokens (`frontend/src/styles/tokens.css`, `base.css`), Python Frappe backend (`aios_v1/lib/desktop_modules.py`, `aios_v1/api/desktop.py`, `aios_v1/lib/sales_proactive.py`), static contract & unit tests (`pytest -q`, `bench --site ... run-tests`), `ruff check`, dan verifikasi visual live via Chrome DevTools pada site client (`http://aios-client1.localhost:5173/`, view-only).

**Spec:** `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md` (rujukan Ronde 1: `d0af07e`; Ronde 2: `e284a77`, `UNIFIKASI_IMPLEMENTASI_RONDE2_REPORT.md`).

**Keterikatan Flow Utama:** Langkah 6 Flow Utama (`docs/00-poc-target.md` §1.1 — Client memakai Finto/Ekasa Desk di site-nya sendiri); kontrak Flow Utama tidak boleh rusak.

---

## Global Constraints

- **Cara B (keputusan Ten, 24 Nov 2026):** Definisikan pola bersama dulu di `base.css` / `components/base/` / `desktop_modules.py`, baru komponen window dan backend consumer diubah mengikutinya.
- **Native execution (keputusan Ten):** Implementasi dikerjakan secara native, bukan subagent-driven.
- **Standar permanen Ronde 1 & Ronde 2 tetap berlaku:**
  - Pagar `pytest` di `aios_v1/tests/test_sales_command_center_frontend.py` (`TestUnifikasiRonde2Guards`), **Rule of Two** untuk `<style scoped>`, **Kamus Pola UI** di dalam `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md`, serta uji visual wajib pada **ukuran jendela default** dengan data nyata site client (`http://aios-client1.localhost:5173/`, view-only).
  - Nol literal warna (`#hex`, `rgb`, `rgba`) di komponen Vue dan `base.css` (hanya di `tokens.css`); nol redirect `/app/` atau `target="_blank"`.
  - Keputusan `D1`–`D6` Sales Command Center serta angka `5` teratas dan `20` per halaman tetap tidak berubah.
- **Keputusan Ten yang sudah dikunci untuk Ronde 3 (25 Nov 2026):**
  1. Pill saran di atas input chat (`.ap-prompts`) diselaraskan ke **`max-width: 780px`** dan ditengahkan seperti `.ap-input`.
  2. Filter ringkas (`ModuleWindow` + `desktop_modules.py` + `desktop.py`):
     - Tanggal dari–sampai digabung menjadi **1 field range** yang tetap bisa diinput manual dan memiliki **kalender custom sesuai tema** (bukan `<input type="date">` bawaan browser).
     - Status menjadi **dropdown** (`FintoSelect`, mengambil nilai status template dari DocType).
     - Customer (atau Supplier/Pihak) atau Nomor ID menjadi **1 field pencarian** (bisa isi ID atau nama).
     - **Debounce** pada pencarian input manual.
     - Tombol **Terapkan** dan tombol teks **Reset** dihilangkan; Reset diganti **tombol ikon simple** di tempat yang cocok.
     - Berlaku ke **semua filter modul** (contoh kolom dari Sales Invoice, filter modul lain menyesuaikan).
  3. Chip detektor tetap **1 baris** dan disingkat di sumber namanya: `Monitor Pengiriman SO` → **`Pengiriman SO`**; `Surat Jalan Belum Ditagih` → **`Surat Jalan`**.
  4. **Tema tampilan** pindah dari tab `Umum` ke tab `Desain` dan berbentuk **toggle geser 3 posisi** (kiri, tengah, kanan) mengikuti gaya toggle di `Insight Proaktif`.
  5. **Kartu kuota site** hanya menampilkan **terpakai dan limit**: field `Sisa kuota site` dihapus; jadwal reset (`countdown`) pindah menjadi baris di bawah terpakai/limit (bukan kartu terpisah); jam `pukul ...` dihilangkan.
  6. **Ikon navigasi** `Personalisasi`, `Pet Fino`, dan `Insight Proaktif` di `SettingsWindow` dibedakan sesuai isi masing-masing tab (tidak lagi ketiganya memakai `sparkle`).
- **Anti-Hardcode & Git:** Daftar opsi status DocType wajib dibaca dinamis dari metadata DocType (`frappe.get_meta`), tidak boleh di-hardcode. Tanpa `git push`, tanpa `merge`, tanpa `bench migrate`, tanpa menyentuh `AGENTS.md` atau data site client; commit lokal dengan daftar file eksplisit (tanpa `git add -A`).

---

## Review Focus

1. **Date-range input manual + kalender custom bertema tanpa terpotong (`overflow`):** Popover kalender `FintoDateRange.vue` wajib di-`<Teleport to="body">` seperti `FintoSelect.vue` agar tidak terpotong oleh kontainer `.mod-win` atau `.win-body`, serta memakai token CSS (`tokens.css`) agar otomatis mengikuti tema Terang/Gelap. Input manual tetap validasi `date_from <= date_to`. *(Task 2)*
2. **Konsistensi `or_filters` pencarian `q` pada daftar baris dan kartu ringkasan:** Pencarian gabungan `q` harus menerapkan `or_filters` dari `module["search_fields"]` secara identik ke `_list_rows`, `_pagination_total`, **dan** `_card_value` (untuk kartu `scope: "company"`), serta menolak `q` pada modul yang tidak mendeklarasikan filter `q` atau `search_fields`. *(Task 2)*
3. **Opsi status dinamis dari DocType vs `base_filters: {"docstatus": 1}`:** Membaca opsi field `status` dari `frappe.get_meta(module["doctype"])` harus menyaring nilai yang bertentangan dengan `base_filters` (misalnya `Draft` dan `Cancelled` saat `docstatus == 1`) atau mendokumentasikan pilihan tersebut agar dropdown tidak penuh status yang selalu kosong. *(Task 2 & Usulan U4)*
4. **Semantik aksesibilitas & keyboard pada toggle geser 3 posisi:** Toggle tema 3 posisi (kiri = Ikuti sistem, tengah = Terang, kanan = Gelap) wajib mempertahankan `role="radiogroup"` dan `role="radio"` / `aria-checked`, navigasi panah kiri/kanan, serta tidak merusak animasi saat `prefers-reduced-motion: reduce`. *(Task 4)*
5. **Sinkronisasi label detektor di semua sumber:** Mengubah `Monitor Pengiriman SO` → `Pengiriman SO` dan `Surat Jalan Belum Ditagih` → `Surat Jalan` di `_DETECTOR_LABELS` dan `_DEFAULT_SCHEDULE` (`sales_proactive.py`) juga harus disinkronkan ke `frontend/src/api/mock/modules.ts` serta tetap menjaga tooltip lengkap dan ellipsis 1 baris di `DomainCommandSection.vue`. *(Task 3)*

---

## Hal yang Masih Butuh Keputusan Ten Saat Review Plan (Usulan Terbuka)

> **Catatan:** Butir `U1`–`U6` di bawah ini adalah **usulan terbuka** (bukan keputusan final) karena belum ditetapkan di prompt. Mohon konfirmasi atau koreksi Ten saat review plan sebelum implementasi dimulai.

### U1 — Nilai Debounce Pencarian Manual
- **Usulan:** **`300 ms`** setelah user berhenti mengetik di field pencarian gabungan `q` (alternatif `250 ms` lebih responsif atau `400 ms` lebih hemat request).
- **Detail perilaku:** Tekan `Enter` memicu fetch seketika tanpa menunggu sisa timer; timer dibatalkan otomatis saat pindah modul (`props.moduleKey` berubah), klik Reset, atau komponen di-unmount. Perubahan dropdown `FintoSelect` (Status) dan pemilihan rentang tanggal di kalender `FintoDateRange` langsung memicu filter tanpa debounce.

### U2 — Nama Ikon & Posisi Tombol Reset Filter
- **Usulan ikon:** Memakai ikon **`x`** yang sudah tersedia di `AppIcon.vue:11` (atau menambah ikon **`rotate-ccw`** ke `AppIcon.vue` bila diinginkan ikon panah reset melingkar).
- **Usulan posisi:** Ditempatkan di **ujung kanan baris `.mod-filters`** sejajar dengan input filter (tinggi `32px`, tombol ikon kotak `.btn.ghost` dengan `title="Reset filter"` dan `aria-label="Reset filter"`), hanya muncul (atau aktif) ketika `hasActiveFilter()` bernilai `true`.

### U3 — Nama Ikon Navigasi Settings (`Personalisasi`, `Pet Fino`, `Insight Proaktif`)
Dari inventaris `frontend/src/components/base/AppIcon.vue` (baris 4–137), saat ini belum ada ikon khusus hewan/slider/petir. Tersedia dua opsi:
- **Opsi A (nol tambah SVG baru — pakai ikon `AppIcon.vue` yang sudah ada):**
  - `Personalisasi` → **`edit`** (atau `user-round-check`)
  - `Pet Fino` → **`sparkle`** (dipertahankan) atau tambah ikon kecil
  - `Insight Proaktif` → **`chart`** (atau `target`)
- **Opsi B (rekomendasi — tambah 2 SVG minimal ke `AppIcon.vue` agar paling sesuai isi tab):**
  - `Personalisasi` → **`sliders`** *(ikon baru: 3 garis pengaturan gaya personal)* atau **`edit`**
  - `Pet Fino` → **`paw`** *(ikon baru: jejak kaki pet Fino)*
  - `Insight Proaktif` → **`sparkle`** *(tetap, melambangkan kecerdasan proaktif AI)*

### U4 — Daftar Opsi Status per Modul (Diambil Dinamis dari Definisi DocType)
Semua 9 modul yang punya filter `status` memakai `base_filters: {"docstatus": 1}` (Sales Invoice, Sales Order, Quotation, Delivery Note, Purchase Invoice, Payment Entry, Purchase Order, Purchase Receipt, Supplier Quotation). Hasil pembacaan langsung JSON DocType ERPNext v16 di `apps/erpnext/erpnext/`:

| Modul | DocType | Opsi `status` di DocType JSON ERPNext v16 |
| :--- | :--- | :--- |
| `sales_invoice` | `Sales Invoice` | `Draft`, `Return`, `Credit Note Issued`, `Submitted`, `Paid`, `Partly Paid`, `Unpaid`, `Unpaid and Discounted`, `Partly Paid and Discounted`, `Overdue and Discounted`, `Overdue`, `Cancelled`, `Internal Transfer` |
| `sales_order` | `Sales Order` | `Draft`, `On Hold`, `To Pay`, `To Deliver and Bill`, `To Bill`, `To Deliver`, `Completed`, `Cancelled`, `Closed` |
| `quotation` | `Quotation` | `Draft`, `Open`, `Replied`, `Partially Ordered`, `Ordered`, `Lost`, `Cancelled`, `Expired` |
| `delivery_note` | `Delivery Note` | `Draft`, `To Bill`, `Partially Billed`, `Completed`, `Return`, `Return Issued`, `Cancelled`, `Closed` |
| `purchase_invoice` | `Purchase Invoice` | `Draft`, `Return`, `Debit Note Issued`, `Submitted`, `Paid`, `Partly Paid`, `Unpaid`, `Overdue`, `Cancelled`, `Internal Transfer` |
| `payment_entry` | `Payment Entry` | `Draft`, `Submitted`, `Cancelled` |
| `purchase_order` | `Purchase Order` | `Draft`, `On Hold`, `To Receive and Bill`, `To Bill`, `To Receive`, `Completed`, `Cancelled`, `Closed`, `Delivered` |
| `purchase_receipt` | `Purchase Receipt` | `Draft`, `Partly Billed`, `To Bill`, `Completed`, `Return`, `Return Issued`, `Cancelled`, `Closed` |
| `supplier_quotation` | `Supplier Quotation` | `Draft`, `Submitted`, `Stopped`, `Cancelled`, `Expired` |

- **Usulan:** Di `get_module_catalog()` (`desktop_modules.py`), opsi `status` dibaca **dinamis** via `frappe.get_meta(module["doctype"]).get_field("status").options` (ditambah opsi pertama `""` = *"Semua status"* di UI `FintoSelect`), dan **menyaring `Draft` serta `Cancelled`** bila `base_filters.get("docstatus") == 1` supaya dropdown tidak menampilkan status yang pasti mengembalikan 0 dokumen.
- **Catatan modul lain:** `journal_entry` memiliki filter `voucher_type` (Jenis) dan `gl_entry` memiliki filter `account` (Akun). Keduanya **bukan** field `status`; usulan: tetap pertahankan sebagai input teks dengan debounce + pencarian gabungan `q` (atau konfirmasi Ten bila `voucher_type` ingin dijadikan dropdown juga).

### U5 — Pendekatan Date-Range Picker (`FintoDateRange.vue`)
- **Hasil cek codebase:** Belum ada komponen date picker di `frontend/src/components/base/` dan tidak ada library date picker di `frontend/package.json`.
- **Usulan:** Buat komponen ringan **`frontend/src/components/base/FintoDateRange.vue`** (nol dependency baru, mengikuti gaya `FintoSelect.vue` + `<Teleport to="body">` + token warna `tokens.css` agar otomatis ikut tema Terang/Gelap):
  - **Mode input manual:** 1 input ringkas berformat `YYYY-MM-DD — YYYY-MM-DD` (mendukung ketik satu tanggal saja atau dua tanggal dipisah `-` / `s/d` / `—`), plus validasi `date_from <= date_to` dan debounce saat diketik.
  - **Mode kalender custom:** Klik ikon kalender (`AppIcon name="calendar"`, tambah ke `AppIcon.vue`) membuka popover kalender 1 bulan dengan navigasi bulan sebelumnya/berikutnya, highlight rentang tanggal terpilih, dan klik 2 tanggal (mulai lalu akhir) yang langsung memperbarui `date_from` & `date_to`.

### U6 — Cara Pencarian Gabungan Customer/Supplier/Pihak dan Nomor ID
- **Hasil cek codebase:** Setiap modul di `desktop_modules.py` sudah mendefinisikan `search_fields`, misalnya:
  - `sales_invoice`, `sales_order`, `delivery_note`: `("name", "customer", "customer_name")`
  - `quotation`: `("name", "party_name", "customer_name")`
  - `purchase_invoice`, `purchase_order`, `purchase_receipt`, `supplier_quotation`: `("name", "supplier", "supplier_name")`
  - `payment_entry`: `("name", "party", "party_name")`
  - `customer`: `("name", "customer_name")`, `item`: `("name", "item_name", "item_group")`, `item_price`: `("name", "item_code", "item_name", "price_list")`
  - `journal_entry`, `gl_entry`: masing-masing sudah punya `search_fields` 5 field.
- **Usulan:**
  1. Ganti pasangan filter `party` + `name` (atau `name` saja di `customer`/`item`/`item_price`) pada `filters` UI dengan 1 key baru **`q`** (`type: "text"`), berlabel kontekstual sesuai modul (mis. `Cari ID / Customer`, `Cari ID / Supplier`, `Cari ID / Pihak`, atau `Cari ID / Nama`).
  2. Di backend (`aios_v1/api/desktop.py`), `_read_filters` memisahkan `q` menjadi `or_filters = [[field, "like", f"%{q}%"] for field in module["search_fields"]]` — memakai ulang pola yang sudah dipakai global search di `desktop.py:801` — lalu meneruskan `or_filters` ke `_pagination_total`, `_list_rows`, dan `_card_value`.
  3. Key lama `party` dan `name` tetap dipertahankan di `filter_fields` backend agar preset atau caller lama tidak rusak, tetapi tidak lagi dirender terpisah di baris filter `ModuleWindow.vue`.

---

## File Structure

### Backend (Modify)
- `aios_v1/lib/desktop_modules.py` — perbarui `filters` tiap modul (gabung `date_from`+`date_to` atau tandai metadata range, tipe `select` untuk `status` dengan opsi dinamis dari `frappe.get_meta`, serta filter gabungan `q` memanfaatkan `search_fields`); simpan pemetaan lama `filter_fields` untuk kompatibilitas preset.
- `aios_v1/api/desktop.py` — dukung parameter filter `q` memakai `or_filters` dari `module["search_fields"]` pada `_list_rows`, `_pagination_total`, dan `_card_value` (ketika `card["scope"] != "site"`).
- `aios_v1/lib/sales_proactive.py` — singkatkan label di `_DETECTOR_LABELS` (`:413-414`) dan `_DEFAULT_SCHEDULE` (`:1797-1798`): `"Monitor Pengiriman SO"` → `"Pengiriman SO"`, `"Surat Jalan Belum Ditagih"` → `"Surat Jalan"`.

### Frontend (Create & Modify)
- `frontend/src/components/base/FintoDateRange.vue` *(Create)* — komponen rentang tanggal ringkas (1 field input manual + popover kalender custom bertema via Teleport).
- `frontend/src/components/base/AppIcon.vue` — tambah ikon `calendar` (wajib untuk `FintoDateRange`), serta `sliders`/`paw` (atau `rotate-ccw`) sesuai keputusan Ten atas U2–U3.
- `frontend/src/types/index.ts` — perluas `ModuleFilterType` (`'date' | 'date_range' | 'text' | 'select'`), `ModuleFilterKey` (tambah `'q'`), dan `ModuleFilterDef` (tambah `options?: Array<{ value: string; label: string }>`).
- `frontend/src/components/module/ModuleWindow.vue` — ganti input tanggal terpisah, status teks, dan customer+nomor terpisah menjadi `FintoDateRange`, `FintoSelect`, dan input `q` dengan debounce + tombol ikon Reset (tanpa tombol Terapkan & teks Reset).
- `frontend/src/styles/base.css` — sejajarkan `.ap-prompts` (`max-width: 780px; margin-inline: auto;`), rapikan `.mod-filters` & style komponen `FintoDateRange` / toggle geser 3 posisi bersama.
- `frontend/src/components/windows/SettingsWindow.vue` — pindah `Tema tampilan` ke tab `Desain` sebagai toggle geser 3 posisi & perbarui teks info tab Desain; ringkaskan kartu `Kuota site` (hapus `Sisa`, pindahkan countdown ke bawah terpakai/limit, hapus `pukul`, hapus kartu Reset terpisah); bedakan ikon tab `personalization`, `pet`, dan `proactive`.
- `frontend/src/api/mock/modules.ts` — sinkronkan label mock `so_fulfillment` dan `delivered_unbilled` (`:876-877`) agar cocok dengan backend.

### Tests (Modify)
- `aios_v1/tests/test_sales_command_center_frontend.py` — tambah guard Ronde 3 pada `TestUnifikasiRonde2Guards` (atau `TestUnifikasiRonde3Guards`) untuk `.ap-prompts`, `FintoDateRange` & filter ringkas `ModuleWindow`, label chip detektor, toggle tema 3 posisi di tab `Desain`, layout kuota ringkas, dan keunikan ikon nav `SettingsWindow`.
- `aios_v1/tests/test_desktop_modules.py` / `aios_v1/tests/test_sales_proactive.py` — tambah unit test backend untuk filter `q` (`or_filters`), opsi `status` dinamis dari DocType meta, dan singkatan label detektor.

### Docs (Modify — direncanakan pada Task 7)
- `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md` — sinkronisasi pola baru Ronde 3, Kamus Pola UI, keputusan Ten 25 Nov 2026, dan pembaruan daftar scope.

---

### Task 1: Selaraskan Pill Saran Chat (`.ap-prompts`) ke 780px dan Rata Tengah

**Files:**
- Modify: `frontend/src/styles/base.css:1701-1706`
- Verify: `frontend/src/components/agent/AgentPanel.vue:958`
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`

- [ ] **Step 1: Write failing static contract test for `.ap-prompts` width and centering**

Di `aios_v1/tests/test_sales_command_center_frontend.py`: perluas `test_chat_input_aligned_to_780px_thread` (atau tambah assertion baru) sehingga `.ap-prompts` wajib memiliki `max-width: 780px` dan `margin-inline: auto` di `base.css`, sama seperti `.ap-ctx`, `.ap-input`, dan `.ap-foot`.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL (`AssertionError` karena `.ap-prompts` di `base.css:1701-1706` belum memiliki `max-width: 780px` dan `margin-inline: auto`).

- [ ] **Step 3: Implement `.ap-prompts` alignment in `base.css`**

Di `frontend/src/styles/base.css:1701-1706`, tambahkan `width: 100%; max-width: 780px; margin-inline: auto;` pada `.ap-prompts` (serta pastikan padding kiri/kanan selaras dengan `.ap-input` dan `.ap-thread-inner` pada viewport normal maupun `.os.narrow`).

- [ ] **Step 4: Run verification & commit**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.
```bash
git add frontend/src/styles/base.css aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "style(chat): sejajarkan pill saran ap-prompts ke lebar 780px"
```

---

### Task 2: Filter Ringkas Modul (`FintoDateRange`, Status `FintoSelect`, Pencarian `q` + Debounce, Ikon Reset)

**Files:**
- Modify: `aios_v1/lib/desktop_modules.py:28-44` (dan seluruh definisi filter modul di `_MODULES`, `get_module_catalog()`)
- Modify: `aios_v1/api/desktop.py:240-395`
- Modify: `frontend/src/types/index.ts:231-245`
- Create: `frontend/src/components/base/FintoDateRange.vue`
- Modify: `frontend/src/components/base/AppIcon.vue`
- Modify: `frontend/src/components/module/ModuleWindow.vue:25-161, :244-277` (dan CSS filter)
- Modify: `frontend/src/styles/base.css`
- Test: `aios_v1/tests/test_sales_command_center_frontend.py` (+ test backend filter `q` & opsi status)

- [ ] **Step 1: Write failing tests (backend + frontend contract) for compact module filters**

- Backend test: verifikasi `get_module_catalog()` mengembalikan filter ringkas (date range, `status` bertipe `select` dengan `options` dinamis dari metadata DocType, dan pencarian gabungan `q`) serta verifikasi API list & cards memproses parameter `q` menjadi `or_filters` atas `search_fields`.
- Frontend contract test di `test_sales_command_center_frontend.py`: pastikan `ModuleWindow.vue` memakai `<FintoDateRange` dan `<FintoSelect`, tidak ada `<input ... type="date">` native, tidak ada tombol teks `Terapkan` atau `>Reset<`, dan memiliki mekanisme debounce serta tombol ikon reset.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Implement backend `q` search & dynamic `status` options**

- Di `aios_v1/lib/desktop_modules.py`:
  - Ubah `filters` UI pada modul yang relevan agar: `date_from`+`date_to` dipetakan sebagai 1 entri `date_range` (`key: "date_range"`, atau ditandai agar UI merender 1 `FintoDateRange` yang mengisi `date_from` & `date_to`), `status` bertipe `"select"`, dan `party`+`name` (atau `name`) digabung menjadi `{"key": "q", "label": "...", "type": "text"}`.
  - Di `get_module_catalog()`, isi `options` untuk filter `status` secara dinamis dari `frappe.get_meta(module["doctype"]).get_field("status").options` (menyaring opsi yang tidak relevan dengan `base_filters`, sesuai keputusan atas U4).
- Di `aios_v1/api/desktop.py`:
  - Ekstrak `q` di `_read_filters` (atau helper `_read_search_or_filters`) dan bentuk `or_filters = [[field, "like", f"%{q}%"] for field in module["search_fields"]]` saat `q` tidak kosong dan `module.get("search_fields")` ada.
  - Teruskan `or_filters` ke `_pagination_total`, `frappe.get_list`, dan `_card_value` (hanya bila `card["scope"] != "site"`).

- [ ] **Step 4: Implement `FintoDateRange.vue` & update `ModuleWindow.vue`**

- Tambah ikon `calendar` (dan ikon reset sesuai U2) di `AppIcon.vue`.
- Buat `frontend/src/components/base/FintoDateRange.vue`: 1 field input manual + tombol ikon kalender yang membuka popover kalender custom via `<Teleport to="body">` memakai token warna `tokens.css` (otomatis ikut tema Terang/Gelap).
- Perbarui `frontend/src/types/index.ts:231-245` (`ModuleFilterType`, `ModuleFilterKey`, `ModuleFilterDef`).
- Perbarui `ModuleWindow.vue`: render `<FintoDateRange>` untuk range tanggal, `<FintoSelect>` untuk `status`, `<input type="text">` untuk `q` (dan filter teks lain) dengan debounce (`U1`) + submit instan saat `Enter`, hapus tombol `Terapkan` & tombol teks `Reset`, ganti dengan tombol ikon reset (`U2`).

- [ ] **Step 5: Run verification & commit**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.
```bash
git add aios_v1/lib/desktop_modules.py aios_v1/api/desktop.py frontend/src/types/index.ts frontend/src/components/base/AppIcon.vue frontend/src/components/base/FintoDateRange.vue frontend/src/components/module/ModuleWindow.vue frontend/src/styles/base.css aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "feat(desk): ringkaskan filter modul dengan date-range custom, dropdown status, dan debounce"
```

---

### Task 3: Singkatkan Label Chip Detektor di Sumber Namanya

**Files:**
- Modify: `aios_v1/lib/sales_proactive.py:411-420, :1795-1804`
- Modify: `frontend/src/api/mock/modules.ts:876-877`
- Verify: `frontend/src/components/domain/DomainCommandSection.vue:201-213` & `frontend/src/styles/base.css:3076-3108`
- Test: `aios_v1/tests/test_sales_command_center_frontend.py` (dan test proaktif terkait)

- [ ] **Step 1: Write failing test for shortened detector labels**

Tambahkan assertion di test statis/proaktif bahwa `_DETECTOR_LABELS` dan `_DEFAULT_SCHEDULE` di `aios_v1/lib/sales_proactive.py` serta mock di `frontend/src/api/mock/modules.ts` memakai `"Pengiriman SO"` (bukan `"Monitor Pengiriman SO"`) untuk `so_fulfillment` dan `"Surat Jalan"` (bukan `"Surat Jalan Belum Ditagih"`) untuk `delivered_unbilled`, sementara `DomainCommandSection.vue` tetap merender `.domain-detector-chip` dengan `:title="formatDetectorChipFull(det)"` dan `.domain-detector-label` tetap `white-space: nowrap; text-overflow: ellipsis;`.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Update detector labels in `sales_proactive.py` and `mock/modules.ts`**

- Di `aios_v1/lib/sales_proactive.py`:
  - Baris `413`: `("so_fulfillment", "Pengiriman SO"),`
  - Baris `414`: `("delivered_unbilled", "Surat Jalan"),`
  - Baris `1797`: `"so_fulfillment": ("Pengiriman SO", 6),`
  - Baris `1798`: `"delivered_unbilled": ("Surat Jalan", 6),`
- Di `frontend/src/api/mock/modules.ts:876-877`: ubah `label` keduanya menjadi `'Pengiriman SO'` dan `'Surat Jalan'`.

- [ ] **Step 4: Run verification & commit**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.
```bash
git add aios_v1/lib/sales_proactive.py frontend/src/api/mock/modules.ts aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "style(proactive): singkatkan label chip Pengiriman SO dan Surat Jalan"
```

---

### Task 4: Pindahkan Tema Tampilan ke Tab Desain sebagai Toggle Geser 3 Posisi

**Files:**
- Modify: `frontend/src/components/windows/SettingsWindow.vue:50-60, :640-663, :745-757` (dan CSS toggle 3 posisi / `base.css` bila dinaikkan ke pola bersama)
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`

- [ ] **Step 1: Write failing static contract test for 3-position theme slider in Desain tab**

Di `aios_v1/tests/test_sales_command_center_frontend.py`: verifikasi bahwa di `SettingsWindow.vue`:
- Bagian `activeTab === 'general'` (tab `Umum`) tidak lagi merender kartu `Tema tampilan` atau `.theme-group` / `.theme-opt-btn`.
- Bagian `activeTab === 'design'` (tab `Desain`) merender kontrol toggle geser 3 posisi (`role="radiogroup"`, 3 posisi kiri/tengah/kanan untuk `Automatic`, `Light`, `Dark` dengan indikator geser aktif mengikuti gaya `.detector-toggle`), dan teks `.tg-info-text` di tab `Desain` tidak lagi menyebut `"tetap diatur terpisah pada halaman Umum"`.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Move theme switcher to Desain tab and convert to 3-position sliding toggle**

- Pindahkan blok kartu `Tema tampilan` dari tab `Umum` (`SettingsWindow.vue:640-663`) ke dalam tab `Desain` (`activeTab === 'design'`).
- Ganti 3 tombol terpisah `.theme-opt-btn` menjadi kontrol toggle geser 3 posisi (`role="radiogroup"`, 3 segmen sejajar kiri `Ikuti sistem` / tengah `Terang` / kanan `Gelap` dengan thumb/knob pill yang bergeser ke posisi aktif, memakai token `var(--teal)`/`var(--accent)` dan `var(--surface)` selaras `.detector-toggle`).
- Perbarui teks info di tab `Desain` (`:755-757`) agar menjelaskan pemilihan identitas visual desktop dan mode warna ada di halaman ini.
- Pastikan `:disabled="themeSaving"`, keyboard arrow left/right, `aria-checked`, dan `prefers-reduced-motion` tetap terjaga.

- [ ] **Step 4: Run verification & commit**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.
```bash
git add frontend/src/components/windows/SettingsWindow.vue aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "style(settings): pindahkan tema ke tab Desain dengan toggle geser 3 posisi"
```

---

### Task 5: Ringkaskan Kartu Kuota Site (Hapus Sisa, Pindah Countdown, Hapus Pukul & Kartu Reset)

**Files:**
- Modify: `frontend/src/components/windows/SettingsWindow.vue:683-741` (dan CSS `.reset-info` / `.reset-time` bila tidak dipakai lagi)
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`

- [ ] **Step 1: Write failing static contract test for compact Quota card**

Di `aios_v1/tests/test_sales_command_center_frontend.py`: verifikasi bahwa di `SettingsWindow.vue`:
- Teks `Sisa kuota site` dan `Jadwal reset kuota site` tidak lagi ada.
- Tidak ada teks `pukul {{ data.reset.at_label }}` atau class `.reset-time`.
- Elemen status countdown (`countdownText` / `isResetUnscheduled` / `isWaitingNextReset`) berada di dalam `<section class="settings-card" aria-label="Kuota site">` tepat di bawah blok `.doc-fields` (`Terpakai / limit`).

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Simplify Kuota site card in `SettingsWindow.vue`**

- Di dalam `<section class="settings-card" aria-label="Kuota site">` (`SettingsWindow.vue:684-722`):
  - Hapus `<div class="doc-field">` untuk `Sisa kuota site` (`:715-720`).
  - Pindahkan baris status countdown (`isResetUnscheduled` / `isWaitingNextReset` / `countdownText`) ke bawah `.doc-fields` di dalam kartu `Kuota site`.
  - Hapus `<span v-if="data.reset.at_label" class="reset-time">pukul {{ data.reset.at_label }}</span>` dan hapus kartu `<section class="settings-card" aria-label="Reset kuota site">` (`:724-741`).
  - Bersihkan CSS scoped `.reset-time` bila tidak lagi dipakai.

- [ ] **Step 4: Run verification & commit**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.
```bash
git add frontend/src/components/windows/SettingsWindow.vue aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "style(settings): ringkaskan kartu kuota site tanpa sisa dan jam reset"
```

---

### Task 6: Bedakan Ikon Navigasi Personalisasi, Pet Fino, dan Insight Proaktif

**Files:**
- Modify: `frontend/src/components/windows/SettingsWindow.vue:22-48`
- Modify: `frontend/src/components/base/AppIcon.vue` *(bila keputusan Ten atas U3 memilih ikon SVG baru seperti `sliders` / `paw`)*
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`

- [ ] **Step 1: Write failing static contract test for distinct Settings nav icons**

Di `aios_v1/tests/test_sales_command_center_frontend.py`: ekstrak `icon` untuk tab `personalization`, `proactive`, dan `pet` di `SettingsWindow.vue` dan pastikan ketiganya **berbeda satu sama lain** (`len({icon_personalization, icon_proactive, icon_pet}) == 3`) serta masing-masing terdaftar di `AppIcon.vue`.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL (`{'sparkle'}` hanya memiliki 1 ikon unik).

- [ ] **Step 3: Assign distinct icons to `personalization`, `pet`, and `proactive` tabs**

Perbarui `BASE_TABS` (`SettingsWindow.vue:27`), `PROACTIVE_TAB` (`:40`), dan `PET_TAB` (`:47`) sesuai pilihan Ten pada U3 (Opsi A atau Opsi B), dan tambahkan path SVG di `AppIcon.vue` bila memilih Opsi B.

- [ ] **Step 4: Run verification & commit**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.
```bash
git add frontend/src/components/windows/SettingsWindow.vue frontend/src/components/base/AppIcon.vue aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "style(settings): bedakan ikon navigasi Personalisasi, Pet Fino, dan Insight Proaktif"
```

---

### Task 7: Sinkronisasi Dokumen Desain & Verifikasi Visual Menyeluruh (Ukuran Default)

**Files:**
- Modify: `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md`

- [ ] **Step 1: Perbarui `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md`**

Setelah Task 1–6 selesai:
1. Perbarui status desain dengan ringkasan penyelesaian Ronde 3 dan commit-nya.
2. Tambahkan pola baru Ronde 3 ke **Kamus Pola UI** di dalam desain unifikasi:
   - Filter tanggal rentang (`FintoDateRange.vue` — 1 field manual + kalender custom bertema via Teleport).
   - Filter status (`FintoSelect` dari opsi template DocType dinamis) & pencarian gabungan `q` dengan debounce + tombol ikon Reset.
   - Toggle geser 3 posisi untuk Tema Tampilan di tab `Desain`.
   - Tata letak ringkas kartu Kuota Site (terpakai/limit + baris countdown di bawahnya, tanpa Sisa dan tanpa jam reset).
   - Singkatan label chip detektor 1 baris (`Pengiriman SO`, `Surat Jalan`).
   - Penjajaran `.ap-prompts` ke `max-width: 780px; margin-inline: auto;` bersama `.ap-thread-inner`, `.ap-ctx`, `.ap-input`, `.ap-foot`.
3. Catat seluruh keputusan Ten 25 Nov 2026 untuk Ronde 3 dan pagar `pytest` baru yang ditambahkan.

- [ ] **Step 2: Jalankan verifikasi teknis penuh & visual pada site client (`http://aios-client1.localhost:5173/`, view-only)**

- Jalankan: `pytest -q`, `../../env/bin/ruff check aios_v1/tests/test_sales_command_center_frontend.py ...`, `cd frontend && npm run typecheck && npm run build` (plus `bench --site ... run-tests` untuk tes backend yang menyentuh `desktop.py`/`desktop_modules.py` bila diperlukan dan disetujui).
- Uji visual pada **ukuran jendela default** (`1440×900`, view-only, tanpa ubah data) + ambil screenshot:
  1. `AgentPanel` layar penuh & default — pill saran `.ap-prompts` sejajar 780px dengan input & thread.
  2. `ModuleWindow` (mis. `Sales Invoice`, `Sales Order`, `Customer`) — 1 field `FintoDateRange` + kalender custom dalam tema Terang & Gelap, dropdown `FintoSelect` Status, pencarian gabungan `q` + debounce, tombol ikon Reset, tanpa tombol Terapkan.
  3. `DomainWindow` (Sales) — chip detektor `Pengiriman SO` dan `Surat Jalan` tampil utuh 1 baris.
  4. `SettingsWindow` — tab `Umum` (kartu Kuota Site ringkas tanpa Tema/Sisa/kartu Reset/jam pukul), tab `Desain` (toggle geser 3 posisi), serta sidebar dengan ikon berbeda untuk `Personalisasi`, `Pet Fino`, dan `Insight Proaktif`.

- [ ] **Step 3: Commit sinkronisasi dokumen**

```bash
git add docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md
git commit -m "docs(desk): sinkronkan spec unifikasi pola tampilan dengan Ronde 3"
```

---

## Usulan Pagar `pytest` Baru (Ronde 3)

Menambahkan guard otomatis permanen di `aios_v1/tests/test_sales_command_center_frontend.py` mengikuti pola Ronde 2:
1. **Chat prompts 780px:** `.ap-prompts` di `base.css` wajib memiliki `max-width: 780px` dan `margin-inline: auto`.
2. **Filter ringkas `ModuleWindow`:** Nol `<input ... type="date">` native di `ModuleWindow.vue` (wajib memakai `FintoDateRange`), nol tombol teks `Terapkan` atau `>Reset<`, dan filter `status` wajib memakai `FintoSelect`.
3. **Singkatan label detektor:** `_DETECTOR_LABELS` & `_DEFAULT_SCHEDULE` (`sales_proactive.py`) serta `mock/modules.ts` tidak lagi memuat `"Monitor Pengiriman SO"` maupun `"Surat Jalan Belum Ditagih"` (wajib `"Pengiriman SO"` dan `"Surat Jalan"`).
4. **Settings Tema & Kuota:** Tab `Umum` di `SettingsWindow.vue` tidak lagi memuat `Tema tampilan`, `Sisa kuota site`, `Jadwal reset kuota site`, atau `pukul `; tab `Desain` memuat toggle tema 3 posisi (`role="radiogroup"`) dan tidak lagi menyebut `"tetap diatur terpisah pada halaman Umum"`.
5. **Keunikan ikon Settings:** Ikon tab `personalization`, `pet`, dan `proactive` di `SettingsWindow.vue` wajib 3 nilai unik yang semuanya terdaftar di `AppIcon.vue`.

---

## Definition of Done

1. Seluruh 7 tugas (Task 1–6 implementasi + Task 7 sinkronisasi dokumen & verifikasi visual) selesai dengan commit lokal bersih di branch `feat/plugin-mcp-manager` (tanpa `push`, `merge`, `migrate`, dan tanpa menyentuh `AGENTS.md`).
2. `pytest -q`, `ruff check` pada file test yang disentuh, `npm run typecheck`, dan `npm run build` hijau setelah edit terakhir.
3. Verifikasi visual pada **ukuran jendela default** dengan data nyata site client (`http://aios-client1.localhost:5173/`, view-only) lengkap dengan screenshot untuk seluruh bagian yang diubah (termasuk tema Terang & Gelap untuk kalender custom).
4. `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md`, plan ini, dan kode di repo 100% sinkron.

## Yang Tidak Masuk Rencana

- Perubahan angka `5` teratas dan `20` per halaman untuk daftar tindakan Sales Command Center.
- Perubahan keputusan `D1` sampai `D6` Sales Command Center.
- Perubahan perilaku klik, paginasi, persetujuan draf, atau penambahan fitur baru di luar 6 kelompok perbaikan Ronde 3.
- Perubahan `.settings-retry-btn` (32px) atau `.tg-error`/`.persona-error` di `SettingsWindow.vue`.
- `git push`, `merge`, `bench migrate`, atau modifikasi data pada site client.
