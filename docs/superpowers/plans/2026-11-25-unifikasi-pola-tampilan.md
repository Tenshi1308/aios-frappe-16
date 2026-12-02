# Unifikasi Pola Tampilan Finto Desk (Ronde 2) — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans — kerjakan secara **native** (tanpa subagent-driven, sesuai keputusan Ten). Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Menyelesaikan unifikasi pola tampilan Finto Desk (Ronde 2) untuk 5 temuan tinjauan manual Ten (25 Nov 2026) dan 4 pola berulang tersisa (termasuk judul shell), menyinkronkan dokumen desain, serta menetapkan aturan pencegahan agar ketidakkonsistenan serupa tidak terulang.

**Architecture:** Pola bersama untuk elemen berulang didefinisikan di satu tempat (`frontend/src/styles/base.css` dan komponen `frontend/src/components/base/`), lalu seluruh window, komponen domain/module, chat panel, dan shell (`StartMenu`, `SearchFlyout`) dimigrasi mengikuti pola tersebut sambil menghapus aturan `<style scoped>` duplikat. Tidak ada perubahan perilaku backend, angka Command Center, maupun kontrak data ERPNext.

**Tech Stack:** Vue 3 + TypeScript + Vite (`frontend/`), CSS design tokens (`frontend/src/styles/tokens.css`, `base.css`), Python static contract tests (`pytest -q`), `ruff check`, verifikasi visual live via Chrome DevTools pada site client (`http://aios-client1.localhost:5173/`, view-only).

**Spec:** `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md` (rujukan Ronde 1: commit `d0af07e` & `UNIFIKASI_IMPLEMENTASI_REPORT.md`).

**Keterikatan Flow Utama:** Langkah 6 Flow Utama (`docs/00-poc-target.md` §1.1 — Client memakai Finto/Ekasa Desk di site-nya sendiri); kontrak Flow Utama tidak boleh rusak.

## Global Constraints

- **Cara B (keputusan Ten, 24 Nov 2026):** Unifikasi pola bersama dulu di `base.css`/komponen bersama, baru seluruh window dan komponen diubah mengikutinya.
- **Native execution (keputusan Ten):** Implementasi dikerjakan secara native, bukan subagent-driven.
- **Pola bersama yang sudah dikunci dari Ronde 1:**
  - Judul seksi mengikuti pola Shortcuts (`h3.sec`), tanpa ikon.
  - Kotak field mengikuti pola `doc-field` (`doc-fields` + `doc-field-label` + `doc-field-value`); `ac-dl` tidak dipakai lagi.
  - Tabel mengikuti pola `doc-table` (`doc-table-wrap` + `doc-table`) dengan hover baris dipertahankan (`tbody tr:hover`).
  - Pagination tetap satu komponen `PaginationBar` (`< X / Y >`) tanpa border dashed; gaya pagination berada di `base.css`.
  - Spacing antar-kartu/seksi memakai token `var(--space-*)` yang sama di semua window.
  - Tombol *Lihat semua tindakan* dan *Kembali ke ringkasan* tetap ikon saja (`title` & `aria-label`, kanan atas); label breakdown memakai `Tdk konv.` satu baris; chip detektor grid 2 kolom.
  - Keputusan `D1` sampai `D6` Sales Command Center tetap berlaku; angka `5` teratas dan `20` per halaman untuk daftar tindakan Command Center tetap berlaku.
- **Keputusan Ten yang baru dikunci untuk Ronde 2 (25 Nov 2026):**
  - Item pada draf persetujuan aksi (`ApprovalCardWindow.vue`) dipaginasi **5 item per halaman** memakai `PaginationBar` (angka 5 ini khusus untuk daftar item draf persetujuan, bukan menggantikan paginasi daftar Command Center).
  - State kosong dan memuat memakai **border dashed** (`1px dashed var(--line)`).
  - Judul seksi di komponen shell (`StartMenu.vue` dan `SearchFlyout.vue`) masuk ronde perbaikan ini menjadi `h3.sec`.
  - Kolom input chat (`.ap-input`), baris konteks (`.ap-ctx`), dan catatan kaki (`.ap-foot`) sama-sama dibatasi `max-width: 780px` dan ditengahkan agar sejajar dengan `.ap-thread-inner`.
  - Tombol retry di banner error `ChannelFlagsWindow` (`:164`) dan `PendingDraftsWindow` (`:230`) pindah ke pola bersama `btn ghost` (dengan menghapus `button-class` agar memakai default `ErrorState`); `.cf-btn` dan `.pd-retry` dihapus. Tombol retry `SettingsWindow` (kotak ikon 32px, `.settings-retry-btn`) tetap seperti sekarang dan di luar scope ronde ini.
  - `.ac-note` di `ApprovalCardWindow` hanya dipindah untuk keadaan memuat (`:553`) dan error (`:554`) ke `.desk-state` / `.desk-error`; alasan penolakan (`:652`), kedaluwarsa (`:688`), dan fallback sudah-diproses (`:691`) tetap memakai `.ac-note` (assertion `test_approval_card_contract.py:122` `v-else class="ac-note"` tetap berlaku tanpa perubahan).
  - Mekanisme pencegahan 3 langkah, **pagar `pytest`**, dan **Rule of Two** disetujui sebagai aturan permanen; **Kamus Pola UI** tinggal di dalam `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md` (bukan dokumen baru); uji visual wajib pada ukuran jendela default dengan data nyata site client tetap ditegakkan.
- **Aturan awet:** Gaya baru untuk elemen berulang hanya boleh masuk lewat `base.css`; `<style scoped>` hanya untuk hal yang benar-benar unik di komponen/window tersebut.
- **Zero hardcode & keamanan UI:** Nol literal warna (`#hex`, `rgb`, `rgba`) di komponen Vue dan `base.css` (hanya di `tokens.css`); nol redirect `/app/` atau `target="_blank"`; navigasi di Desk selalu lewat window.
- **Git & environment:** Tanpa `git push`, tanpa `merge`, tanpa `bench migrate`, tanpa menyentuh data site client; commit lokal dengan daftar file eksplisit (tanpa `git add -A`).

## Review Focus

1. **Paginasi item `ApprovalCardWindow` saat berpindah draf & baris Total:** Membuka draf A di halaman 2 lalu berpindah ke draf B harus mereset halaman item ke `1`; `tfoot` Total keseluruhan harus tetap tampil di bawah tabel; pagination tidak boleh muncul bila `items.length <= 5`. *(Dipin di Task 1)*
2. **`FintoSelect` Persona di dalam `.settings-pane` (`overflow-y: auto`) & kondisi slot penuh:** Mengganti native `<select>` di `SettingsWindow.vue:1207` dengan `FintoSelect` harus menjaga `:disabled` saat `staffLoading` atau `remaining_slots <= 0`, dan dropdown teleport ke `<body>` tidak terpotong scroll pane. *(Dipin di Task 3)*
3. **Pratinjau `xlsx` dengan 0 baris atau 1 baris (header saja):** Menjadikan `sheetRows[0]` sebagai `<thead>` dan `sheetRows.slice(1)` sebagai `<tbody>` di `ArtifactWindow.vue` tidak boleh crash atau menampilkan tabel rusak bila sheet kosong atau hanya memiliki baris header. *(Dipin di Task 4)*
4. **Lebar kolom input chat `780px` pada panel sempit / `.os.narrow`:** `.ap-input`, `.ap-ctx`, dan `.ap-foot` harus sejajar `max-width: 780px` dan rata tengah dengan `.ap-thread-inner` pada mode layar penuh, tanpa meluber keluar batas horizontal pada panel samping atau viewport sempit (`.os.narrow`). *(Dipin di Task 5)*
5. **Kontrak test statis saat judul shell `StartMenu.vue` diubah ke `h3.sec`:** `aios_v1/tests/test_sales_command_center_frontend.py:665` memecah source dengan `split("<h4>AI agents</h4>")`. Test tersebut harus diperbarui bersamaan agar suite statis tidak gagal palsu. *(Dipin di Task 9)*

---

## File Structure

### Frontend (Modify)
- `frontend/src/styles/base.css` — tambah pola bersama `.desk-refresh` (dan varian `.is-icon`), `.desk-state` (dashed untuk kosong/memuat), `.desk-error` (banner error), penyesuaian lebar `max-width: 780px` terpusat pada `.ap-ctx`/`.ap-input`/`.ap-foot`; hapus `.domain-refresh`, `.doc-refresh`, `.domain-state`, `.doc-state`, `.doc-empty`, `.domain-error`, `.doc-error`, `.fl-head h4`, `.sr-group h5`.
- `frontend/src/components/windows/ApprovalCardWindow.vue` — paginasi `proposedView.items` (5 per halaman) memakai `PaginationBar`; ganti `.ac-meta` ke `doc-fields`/`doc-field`; pindahkan hanya `.ac-note` memuat (`:553`) dan error (`:554`) ke `.desk-state`/`.desk-error` (pertahankan `.ac-note` untuk alasan penolakan, kedaluwarsa, dan fallback sudah-diproses); hapus `.ac-meta` dan `.ac-empty` duplikat.
- `frontend/src/components/windows/SettingsWindow.vue` — ganti tombol refresh (`.settings-refresh-btn`) ke `.desk-refresh is-icon` (pertahankan `.settings-retry-btn` 32px seperti sekarang), ganti `<select>` Persona (`:1207`) ke `FintoSelect`, ganti 3× `<dl class="meta-grid">` (`:624, :671, :707`) ke `doc-fields`/`doc-field`, pakai `.desk-state`/`.desk-error`, hapus CSS scoped `.settings-refresh-btn`, `.meta-grid`, `.meta-item`, `.settings-state`, `.settings-error`.
- `frontend/src/components/windows/ArtifactWindow.vue` — samakan pratinjau `xlsx` memakai `<thead>` (`sheetRows[0]`) + `<tbody>` (`sheetRows.slice(1)`), pakai `.desk-state`/`.desk-error`, hapus `.aw-error`/`.aw-note` duplikat.
- `frontend/src/components/windows/FilesWindow.vue` — ganti daftar berkas `.files-list-head` + `.files-row` menjadi `doc-table-wrap` + `doc-table`; ganti tombol refresh ke `.desk-refresh`; pakai `.desk-state`/`.desk-error`; hapus CSS scoped tabel/refresh/state duplikat.
- `frontend/src/components/windows/PendingDraftsWindow.vue` — ganti ikon `history` tombol refresh (`:135`) menjadi `refresh` dengan `.desk-refresh is-icon`, hapus `button-class="pd-retry"` pada `ErrorState` (`:230`, memakai default `btn ghost`), pakai `.desk-state`/`.desk-error`, hapus `.pd-retry`/`.pd-empty`/`.pd-error`.
- `frontend/src/components/windows/ChannelFlagsWindow.vue` — ganti ikon `history` tombol refresh (`:155`) menjadi `refresh` dengan `.desk-refresh is-icon`, hapus `button-class="cf-btn"` pada `ErrorState` (`:164`, memakai default `btn ghost`), pakai `.desk-state`/`.desk-error`, hapus `.cf-btn`/`.cf-empty`/`.cf-error`.
- `frontend/src/components/module/ModuleWindow.vue` — ganti tombol refresh ke `.desk-refresh`, pakai `.desk-state`/`.desk-error`, hapus `.mod-refresh`/`.mod-state`/`.mod-banner`/`.mod-error`.
- `frontend/src/components/domain/DomainWindow.vue` — ganti tombol refresh ke `.desk-refresh`, pakai `.desk-state`/`.desk-error`.
- `frontend/src/components/domain/DomainCommandSection.vue` — pakai `.desk-state`/`.desk-error` untuk state loading/empty/error.
- `frontend/src/components/windows/DocumentDetailWindow.vue` — ganti tombol refresh ke `.desk-refresh`, pakai `.desk-state`/`.desk-error`.
- `frontend/src/components/shell/StartMenu.vue` — ganti `<h4>Bidang</h4>` (`:56`) dan `<h4>AI agents</h4>` (`:88`) ke `<h3 class="sec">`.
- `frontend/src/components/shell/SearchFlyout.vue` — ganti 5× `<h5>` (`:136, :151, :164, :172, :191`) ke `<h3 class="sec">`.

### Tests (Modify)
- `aios_v1/tests/test_approval_card_contract.py` — tambah kontrak statis paginasi 5 item/halaman, `.ac-meta` → `doc-field`, dan state bersama.
- `aios_v1/tests/test_sales_command_center_frontend.py` — tambah kontrak statis Ronde 2 (zero `<select>` native, `.desk-refresh`, `.desk-state` ber-border dashed, `.doc-table` di `FilesWindow`, `xlsx` `<thead>`, lebar input chat `780px`, `h3.sec` di `StartMenu`/`SearchFlyout`), serta perbarui split marker di `test_shared_pagination_bar_used_everywhere_and_start_menu_and_drafts_table`.

### Docs (Modify — direncanakan pada Task 10)
- `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md` — sinkronisasi pola bersama baru, keputusan Ten 25 Nov 2026, status Ronde 1–2, dan perluasan scope shell/chat/FintoSelect.

---

### Task 1: Paginasi Item Draf Persetujuan Aksi (5 Item/Halaman)

**Files:**
- Modify: `frontend/src/components/windows/ApprovalCardWindow.vue:593-626` (dan `<script setup>`)
- Test: `aios_v1/tests/test_approval_card_contract.py`

**Interfaces:**
- Consumes: `PaginationBar.vue` (`:page`, `:total-pages`, `:aria-label`, `@change`)
- Produces: State `itemsPage` (1-based) dan computed `ITEMS_PAGE_SIZE = 5`, `itemTotalPages`, `paginatedItems` (reset `itemsPage = 1` saat `props.draftId` atau `proposedView.items.length` berubah).

- [ ] **Step 1: Write failing static contract test for ApprovalCard item pagination**

Di `aios_v1/tests/test_approval_card_contract.py`: tambahkan assertion pada `TestApprovalCardContract` bahwa `ApprovalCardWindow.vue` mengimpor dan merender `<PaginationBar`, mendefinisikan konstanta batas `5` item per halaman (`ITEMS_PAGE_SIZE = 5` / `5`), me-render `paginatedItems` (bukan seluruh `proposedView.items` langsung di `<tbody>`), dan tetap merender `tfoot` Total keseluruhan.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q aios_v1/tests/test_approval_card_contract.py`
Expected: FAIL (`AssertionError` karena `PaginationBar` dan paginasi 5 item belum ada di `ApprovalCardWindow.vue`).

- [ ] **Step 3: Implement 5-item pagination in `ApprovalCardWindow.vue`**

- Impor `PaginationBar` dari `'../base/PaginationBar.vue'` dan `watch` dari `'vue'`.
- Tambahkan `const ITEMS_PAGE_SIZE = 5;`, `const itemsPage = ref(1);`, `itemTotalPages`, dan `paginatedItems` (`.slice((itemsPage - 1) * 5, itemsPage * 5)`).
- Reset `itemsPage.value = 1` lewat `watch(() => props.draftId, ...)` dan clamp bila `itemsPage.value > itemTotalPages.value`.
- Pada `<tbody>`, iterate `paginatedItems`. Tepat setelah `.doc-table-wrap` (di dalam `<section class="ac-section">`), render `<PaginationBar v-if="proposedView.items.length > ITEMS_PAGE_SIZE" :page="itemsPage" :total-pages="itemTotalPages" aria-label="Navigasi halaman item diusulkan" @change="itemsPage = $event" />`.

- [ ] **Step 4: Run verification**

Run: `pytest -q aios_v1/tests/test_approval_card_contract.py && cd frontend && npm run typecheck && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/windows/ApprovalCardWindow.vue aios_v1/tests/test_approval_card_contract.py
git commit -m "feat(desk): paginasi item ApprovalCard 5 per halaman dengan PaginationBar"
```

---

### Task 2: Unifikasi Tombol Muat Ulang ke Satu Pola Bersama dengan Ikon `refresh`

**Files:**
- Modify: `frontend/src/styles/base.css:2695-2717`, `:3384-3407`
- Modify: `frontend/src/components/domain/DomainWindow.vue:183-192`
- Modify: `frontend/src/components/module/ModuleWindow.vue:207-216`, `:371-393`, `:565-567`
- Modify: `frontend/src/components/windows/DocumentDetailWindow.vue:141-150`
- Modify: `frontend/src/components/windows/FilesWindow.vue:119-122`, `:222-252`
- Modify: `frontend/src/components/windows/SettingsWindow.vue:594-603`, `:1337-1365`, `:2276`
- Modify: `frontend/src/components/windows/PendingDraftsWindow.vue:128-136`
- Modify: `frontend/src/components/windows/ChannelFlagsWindow.vue:154-156`, `:164`, `:253-270`, `:406`
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`

**Interfaces:**
- Produces: Kelas bersama `.desk-refresh` (tombol muat ulang dengan ikon + teks) dan `.desk-refresh.is-icon` (varian ikon-saja `32×32`) di `base.css`, selalu memakai `AppIcon name="refresh"` (dengan `:class="{ spin: loading }"`).

- [ ] **Step 1: Write failing static contract test for unified `.desk-refresh` and `refresh` icon**

Di `aios_v1/tests/test_sales_command_center_frontend.py`: tambahkan test yang memverifikasi `.desk-refresh` ada di `base.css`, tidak ada lagi `.domain-refresh`, `.doc-refresh`, `.mod-refresh`, `.files-refresh`, `.settings-refresh-btn`, serta `PendingDraftsWindow.vue` dan `ChannelFlagsWindow.vue` memakai `name="refresh"` (bukan `name="history"`) pada tombol muat ulang.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Implement `.desk-refresh` in `base.css` and migrate all 7 windows**

- Di `base.css`: definisikan `.desk-refresh` dan `.desk-refresh.is-icon` (beserta `:hover`, `:active`, `:disabled`, dan `prefers-reduced-motion`); hapus `.domain-refresh` (`:2695-2717`) dan `.doc-refresh` (`:3384-3407`).
- Di `DomainWindow.vue`, `ModuleWindow.vue`, `DocumentDetailWindow.vue`, `FilesWindow.vue`: ganti kelas tombol refresh menjadi `desk-refresh`.
- Di `SettingsWindow.vue`, `PendingDraftsWindow.vue`, `ChannelFlagsWindow.vue`: ganti tombol refresh ikon-saja menjadi `class="desk-refresh is-icon"` dengan `<AppIcon name="refresh" :size="15" :class="{ spin: ... }" />` dan `title` + `aria-label` yang jelas. Pada `ChannelFlagsWindow.vue:164`, hapus `button-class="cf-btn"` di `ErrorState` agar memakai default `btn ghost`.
- Hapus seluruh aturan CSS `.mod-refresh`, `.files-refresh`, `.cf-btn` (`:253-270, :406`), serta hanya selektor `.settings-refresh-btn` dari blok bersama `.settings-refresh-btn, .settings-retry-btn` di `SettingsWindow.vue:1337-1365` dan `:2276` (`.settings-retry-btn` tetap dipertahankan seperti sekarang).

- [ ] **Step 4: Run verification**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/styles/base.css frontend/src/components/domain/DomainWindow.vue frontend/src/components/module/ModuleWindow.vue frontend/src/components/windows/DocumentDetailWindow.vue frontend/src/components/windows/FilesWindow.vue frontend/src/components/windows/SettingsWindow.vue frontend/src/components/windows/PendingDraftsWindow.vue frontend/src/components/windows/ChannelFlagsWindow.vue aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "style(desk): satukan tombol muat ulang ke pola desk-refresh dengan ikon refresh"
```

---

### Task 3: Ganti Native `<select>` Persona di `SettingsWindow` menjadi `FintoSelect`

**Files:**
- Modify: `frontend/src/components/windows/SettingsWindow.vue:1206-1240`
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`

**Interfaces:**
- Consumes: `FintoSelect.vue` (`:model-value`, `:options`, `ariaLabel`, `:disabled`, `@update:model-value`) — sudah terimpor di `SettingsWindow.vue`.

- [ ] **Step 1: Write failing test ensuring zero native `<select>` in `frontend/src/`**

Di `aios_v1/tests/test_sales_command_center_frontend.py`: tambahkan assertion bahwa tidak ada `<select\b` pada seluruh `*.vue` di `frontend/src/components/`, dan `SettingsWindow.vue` memakai `<FintoSelect` untuk `newStaffPersona`.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL (`<select` ditemukan di `SettingsWindow.vue:1207`).

- [ ] **Step 3: Replace native `<select>` with `<FintoSelect>` in `SettingsWindow.vue`**

Ganti `<select v-model="newStaffPersona" ...>` pada `SettingsWindow.vue:1207` dengan `<FintoSelect :model-value="newStaffPersona" :options="PERSONA_OPTIONS" aria-label="Persona" :disabled="modules.staffLoading || (modules.staffData?.quota.remaining_slots ?? 0) <= 0" icon="users" @update:model-value="newStaffPersona = String($event)" />` (pastikan wrapper `.staff-field` tidak bentrok dengan klik/label focus).

- [ ] **Step 4: Run verification**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/windows/SettingsWindow.vue aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "style(desk): ganti native select Persona dengan FintoSelect di SettingsWindow"
```

---

### Task 4: Samakan Pratinjau `xlsx` dengan `csv` (`<thead>` Baris Pertama)

**Files:**
- Modify: `frontend/src/components/windows/ArtifactWindow.vue:109-117`
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`

- [ ] **Step 1: Write failing test for `xlsx` `<thead>` in `ArtifactWindow.vue`**

Di `aios_v1/tests/test_sales_command_center_frontend.py`: tambahkan assertion bahwa blok `mode === 'xlsx'` di `ArtifactWindow.vue` merender `<thead>` dengan `sheetRows[0]` dan `<tbody>` dengan `sheetRows.slice(1)`, setara dengan blok `mode === 'csv'`.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Update `xlsx` table in `ArtifactWindow.vue`**

Ubah blok `mode === 'xlsx'` (`ArtifactWindow.vue:109-117`) agar merender `<thead><tr><th v-for="(h, i) in sheetRows[0]" :key="i">{{ h }}</th></tr></thead>` dan `<tbody><tr v-for="(row, ri) in sheetRows.slice(1)" :key="ri">...</tr></tbody>`.

- [ ] **Step 4: Run verification**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/windows/ArtifactWindow.vue aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "style(desk): samakan pratinjau xlsx dengan csv memakai thead di ArtifactWindow"
```

---

### Task 5: Samakan Lebar Kolom Input Chat dengan Kolom Bubble (`780px`, Ditengahkan)

**Files:**
- Modify: `frontend/src/styles/base.css:1755-1774`, `:1819-1828` (dan cek `.os.narrow` bila perlu)
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`

**Interfaces:**
- Consumes: Aturan `.ap-thread-inner { width: 100%; max-width: 780px; margin: 0 auto; }` di `base.css:1597-1604`.

- [ ] **Step 1: Write failing test for `max-width: 780px` alignment on chat input/footer**

Di `aios_v1/tests/test_sales_command_center_frontend.py`: tambahkan assertion pada `base.css` bahwa `.ap-input` (dan `.ap-ctx`, `.ap-foot`) memakai `max-width: 780px` serta `margin-inline: auto` (atau terpusat di kolom yang sama dengan `.ap-thread-inner`).

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Center and constrain `.ap-ctx`, `.ap-input`, `.ap-foot` to `780px` in `base.css`**

Sesuai keputusan Ten (25 Nov 2026), `.ap-input`, `.ap-ctx`, dan `.ap-foot` sama-sama dibatasi `max-width: 780px` dan ditengahkan agar sejajar dengan `.ap-thread-inner`:
- Pada `.ap-input`: ganti `margin: 0 var(--space-12)` dengan `width: calc(100% - var(--space-24)); max-width: 780px; margin-inline: auto;`.
- Pada `.ap-ctx` dan `.ap-foot`: berikan `width: 100%; max-width: 780px; margin-inline: auto;` (menjaga gutter horisontal di panel sempit dan `.os.narrow`).

- [ ] **Step 4: Run verification**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/styles/base.css aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "style(desk): samakan lebar kolom input chat dengan bubble 780px"
```

---

### Task 6: Ganti `.meta-grid` (`SettingsWindow`) dan `.ac-meta` (`ApprovalCardWindow`) menjadi `doc-field`

**Files:**
- Modify: `frontend/src/components/windows/SettingsWindow.vue:624-637`, `:671-680`, `:707-721`, `:1659-1688`
- Modify: `frontend/src/components/windows/ApprovalCardWindow.vue:556-566`, `:716-746`
- Test: `aios_v1/tests/test_approval_card_contract.py`, `aios_v1/tests/test_sales_command_center_frontend.py`

- [ ] **Step 1: Write failing tests for replacing `.meta-grid` and `.ac-meta` with `doc-field`**

Di `test_approval_card_contract.py` dan `test_sales_command_center_frontend.py`: tambahkan assertion bahwa `SettingsWindow.vue` tidak memakai `meta-grid`/`meta-item` (memakai `doc-fields` + `doc-field`), dan `ApprovalCardWindow.vue` tidak memakai `ac-meta` (memakai `doc-fields` + `doc-field`, mempertahankan badge `Kedaluwarsa` dan `Nomor Sales Order` yang dicek kontrak).

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest -q aios_v1/tests/test_approval_card_contract.py aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Migrate `.meta-grid` and `.ac-meta` to `doc-fields` + `doc-field`**

- Di `SettingsWindow.vue`: ubah 3 blok `<dl class="meta-grid">` menjadi `<div class="doc-fields">` dengan `<div class="doc-field"><span class="doc-field-label">...</span><span class="doc-field-value">...</span></div>` (pertahankan `.num` / font mono pada kuota); hapus CSS `.meta-grid`, `.meta-item` (`:1659-1688`).
- Di `ApprovalCardWindow.vue`: ubah `<div class="ac-meta">` menjadi `<div class="doc-fields">` dengan item `.doc-field` (untuk `Nomor Draf`, `Aksi`, `Doctype`, `Cabang`, `Status`, `Nomor Sales Order`, `Dibuat oleh`, `Kedaluwarsa`); hapus `.ac-meta` dari `<style scoped>`. Pastikan elemen `<b>Nomor Draf:</b>` atau label tetap memenuhi kontrak `test_approval_card_contract.py` (sesuaikan assertion label di test bila markup `<span class="doc-field-label">Nomor Draf</span>` dipakai).

- [ ] **Step 4: Run verification**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/windows/SettingsWindow.vue frontend/src/components/windows/ApprovalCardWindow.vue aios_v1/tests/test_approval_card_contract.py aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "style(desk): ganti meta-grid dan ac-meta menjadi pola bersama doc-field"
```

---

### Task 7: Unifikasi State Kosong, Memuat (Border Dashed), dan Banner Error

**Files:**
- Modify: `frontend/src/styles/base.css` (tambah `.desk-state` dengan `border: 1px dashed var(--line)` & `.desk-error`; hapus `.domain-state`, `.doc-state`, `.doc-empty`, `.domain-error`, `.doc-error` duplikat)
- Modify: `frontend/src/components/module/ModuleWindow.vue`
- Modify: `frontend/src/components/domain/DomainWindow.vue`
- Modify: `frontend/src/components/domain/DomainCommandSection.vue`
- Modify: `frontend/src/components/windows/DocumentDetailWindow.vue`
- Modify: `frontend/src/components/windows/ApprovalCardWindow.vue`
- Modify: `frontend/src/components/windows/PendingDraftsWindow.vue`
- Modify: `frontend/src/components/windows/ChannelFlagsWindow.vue`
- Modify: `frontend/src/components/windows/FilesWindow.vue`
- Modify: `frontend/src/components/windows/ArtifactWindow.vue`
- Modify: `frontend/src/components/windows/SettingsWindow.vue`
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`, `aios_v1/tests/test_approval_card_contract.py`

**Interfaces:**
- Produces: `.desk-state` (kotak state kosong & memuat: `border: 1px dashed var(--line)`, `border-radius: var(--radius-10)`, `background: var(--surface-2)`, `color: var(--muted)`, `font-size: var(--fs-12-5)`, `padding: var(--space-16) var(--space-12)`, `text-align: center`; ditambah `.is-loading` bila memuat) dan `.desk-error` (banner error standar untuk `ErrorState container-class="desk-error"` maupun alert inline).

- [ ] **Step 1: Write failing static contract test for `.desk-state` (dashed) and `.desk-error`**

Di `aios_v1/tests/test_sales_command_center_frontend.py`: tambahkan assertion bahwa `base.css` mendefinisikan `.desk-state` dengan `border: 1px dashed var(--line)` dan `.desk-error`, `ChannelFlagsWindow.vue` dan `PendingDraftsWindow.vue` tidak lagi mengirim `button-class="cf-btn"` / `button-class="pd-retry"` pada `ErrorState` (memakai default `btn ghost`), serta kelas duplikat per-window (`.mod-state`, `.pd-empty`, `.cf-empty`, `.files-empty`, `.settings-state`, `.pd-retry`, `.pd-error`, `.cf-error`, `.files-error`, `.settings-error`, `.aw-error`) sudah dihapus dari `<style scoped>`. Di `test_approval_card_contract.py:122`, assertion `v-else class="ac-note"` tetap berlaku tanpa perubahan.

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py aios_v1/tests/test_approval_card_contract.py`
Expected: FAIL.

- [ ] **Step 3: Implement `.desk-state` & `.desk-error` in `base.css` and migrate all 10 components**

- Definisikan `.desk-state` (dengan `border: 1px dashed var(--line)`) dan `.desk-error` di `base.css`.
- Migrasikan seluruh empty/loading state dan `ErrorState container-class` di 10 komponen di atas ke `desk-state` (+ `is-loading`) dan `desk-error`.
- **Aturan khusus `.ac-note` (`ApprovalCardWindow.vue`, keputusan Ten 25 Nov 2026):** Hanya keadaan memuat (`:553`) dan error (`:554`) yang pindah ke `.desk-state` / `.desk-error`. Alasan penolakan (`:652`), kedaluwarsa (`:688`), dan fallback sudah-diproses (`:691`) tetap memakai `.ac-note`.
- **Aturan khusus tombol retry `ErrorState` (keputusan Ten 25 Nov 2026):** Hapus `button-class="cf-btn"` di `ChannelFlagsWindow.vue:164` dan `button-class="pd-retry"` di `PendingDraftsWindow.vue:230` agar memakai default `ErrorState` (`btn ghost`); hapus aturan CSS `.cf-btn` dan `.pd-retry` (`PendingDraftsWindow.vue:481-502, :580`). `SettingsWindow.vue` `.settings-retry-btn` (kotak ikon 32px) tetap seperti sekarang dan di luar scope ronde ini.
- Hapus seluruh CSS scoped duplikat untuk state kosong/memuat/error dari komponen-komponen tersebut.

- [ ] **Step 4: Run verification**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/styles/base.css frontend/src/components/module/ModuleWindow.vue frontend/src/components/domain/DomainWindow.vue frontend/src/components/domain/DomainCommandSection.vue frontend/src/components/windows/DocumentDetailWindow.vue frontend/src/components/windows/ApprovalCardWindow.vue frontend/src/components/windows/PendingDraftsWindow.vue frontend/src/components/windows/ChannelFlagsWindow.vue frontend/src/components/windows/FilesWindow.vue frontend/src/components/windows/ArtifactWindow.vue frontend/src/components/windows/SettingsWindow.vue aios_v1/tests/test_sales_command_center_frontend.py aios_v1/tests/test_approval_card_contract.py
git commit -m "style(desk): satukan state kosong, memuat (border dashed), dan error ke base.css"
```

---

### Task 8: Ganti Daftar Berkas `FilesWindow` menjadi `doc-table`

**Files:**
- Modify: `frontend/src/components/windows/FilesWindow.vue:163-182`, `:327-350`
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`

- [ ] **Step 1: Write failing test for `doc-table` in `FilesWindow.vue`**

Di `aios_v1/tests/test_sales_command_center_frontend.py`: tambahkan assertion bahwa `FilesWindow.vue` memakai `<table class="doc-table"` di dalam `.doc-table-wrap` dan tidak lagi memiliki `.files-list-head` atau `.files-row`.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Convert `FilesWindow.vue` file list to `doc-table`**

- Ganti `.files-list-head` + `<button class="files-row">` dengan `<div class="doc-table-wrap"><table class="doc-table"><thead><tr><th>Nama</th><th>Format</th><th>Ukuran</th><th>Tanggal</th></tr></thead><tbody><tr v-for="file in selectedFiles" ... class="mod-row-clickable" tabindex="0" @click="openFile(file)" @keydown.enter.prevent="openFile(file)">...</tr></tbody></table></div>`.
- Hapus `.files-list-head`, `.files-row`, `.files-row:hover` dari `<style scoped>` `FilesWindow.vue`.

- [ ] **Step 4: Run verification**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/windows/FilesWindow.vue aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "style(desk): ganti daftar berkas FilesWindow menjadi doc-table"
```

---

### Task 9: Samakan Judul Seksi Komponen Shell (`StartMenu` & `SearchFlyout`) ke `h3.sec`

**Files:**
- Modify: `frontend/src/components/shell/StartMenu.vue:56, :88`
- Modify: `frontend/src/components/shell/SearchFlyout.vue:136, :151, :164, :172, :191`
- Modify: `frontend/src/styles/base.css:1250-1254`, `:1369-1376`
- Test: `aios_v1/tests/test_sales_command_center_frontend.py:665`

- [ ] **Step 1: Write failing test for `h3.sec` in `StartMenu.vue` & `SearchFlyout.vue` and update `:665` marker**

Di `aios_v1/tests/test_sales_command_center_frontend.py`: perbarui baris `:665` agar memecah pada `'<h3 class="sec">AI agents</h3>'` (mengganti `'<h4>AI agents</h4>'`), dan tambahkan assertion bahwa `StartMenu.vue` serta `SearchFlyout.vue` tidak lagi memakai `<h4>`/`<h5>` untuk judul seksi dan memakai `class="sec"`.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Replace shell headings with `<h3 class="sec">` and remove `.fl-head h4` / `.sr-group h5`**

- Di `StartMenu.vue`: ubah `<h4>Bidang</h4>` (`:56`) dan `<h4>AI agents</h4>` (`:88`) menjadi `<h3 class="sec">...</h3>`.
- Di `SearchFlyout.vue`: ubah 5× `<h5>` (`:136, :151, :164, :172, :191`) menjadi `<h3 class="sec">...</h3>`.
- Di `base.css`: hapus `.fl-head h4` (`:1250-1254`) dan `.sr-group h5` (`:1369-1376`); pastikan margin bawah `.sr-group .sec` tetap rapi (`margin-bottom: var(--space-6)`).

- [ ] **Step 4: Run verification**

Run: `pytest -q && cd frontend && npm run typecheck && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/shell/StartMenu.vue frontend/src/components/shell/SearchFlyout.vue frontend/src/styles/base.css aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "style(desk): samakan judul seksi StartMenu dan SearchFlyout ke h3.sec"
```

---

### Task 10: Sinkronisasi Dokumen Desain & Verifikasi Visual Menyeluruh (dikerjakan setelah Task 1–9)

**Files:**
- Modify: `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md`

- [ ] **Step 1: Perbarui `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md`**

Lakukan pembaruan dokumen desain berikut setelah Task 1–9 selesai diimplementasikan agar desain, plan, dan kode saling cocok:
1. **Header Status:** Ubah status menjadi mencakup penyelesaian Ronde 1 (commit `d0af07e`) dan Ronde 2 (keputusan Ten 25 Nov 2026).
2. **Bagian "Keadaan sekarang":** Catat temuan lanjutan yang diselesaikan di Ronde 2 (`.meta-grid`, `.ac-meta`, tombol refresh & retry berbeda, `<select>` native Persona, `xlsx` tanpa `thead`, lebar input chat tanpa batas `780px`, item `ApprovalCard` tanpa paginasi, state kosong/memuat terpisah, `FilesWindow` grid, judul shell `StartMenu`/`SearchFlyout`).
3. **Bagian "Pola bersama yang diusulkan" & Kamus Pola UI:** Jadikan tabel pola bersama di dalam dokumen desain ini sebagai **Kamus Pola UI** (satu-satunya sumber kebenaran, bukan dokumen terpisah), dengan menambahkan pola dan keputusan Ten 25 Nov 2026 berikut di samping 8 butir awal:
   - **Tombol muat ulang & retry:** satu pola `.desk-refresh` (+ varian `.is-icon`) di `base.css` memakai `AppIcon name="refresh"`; tombol retry `ErrorState` memakai `btn ghost` (kecuali `.settings-retry-btn` yang tetap kotak ikon 32px).
   - **Dropdown:** wajib memakai `FintoSelect` (tanpa `<select>` native).
   - **State kosong, memuat, dan error:** `.desk-state` (border `1px dashed var(--line)`, keputusan Ten 25 Nov 2026) dan `.desk-error` di `base.css`; `.ac-note` tetap untuk alasan penolakan, kedaluwarsa, dan fallback sudah-diproses.
   - **Tabel berkas:** `FilesWindow` mengikuti `doc-table`, serta pratinjau `xlsx` di `ArtifactWindow` memakai `<thead>` baris pertama seperti `csv`.
   - **Judul seksi shell:** `StartMenu` dan `SearchFlyout` mengikuti `h3.sec`.
   - **Kolom input chat:** `.ap-input`, `.ap-ctx`, dan `.ap-foot` sama-sama dibatasi `max-width: 780px` dan ditengahkan agar sejajar dengan `.ap-thread-inner`.
   - **Paginasi item draf persetujuan:** `ApprovalCardWindow` membatasi daftar item **5 item per halaman** memakai `PaginationBar` (khusus draf persetujuan, terpisah dari `5` teratas & `20` per halaman di Command Center).
   - **Aturan pencegahan permanen:** Catat mekanisme 3 langkah, **pagar `pytest`**, **Rule of Two**, dan uji visual wajib di ukuran default ke dalam desain.
4. **Bagian "Scope":** Tambahkan `StartMenu.vue`, `SearchFlyout.vue`, panel chat (`base.css` `.ap-*`), dan `FintoSelect.vue` ke daftar masuk scope.

- [ ] **Step 2: Jalankan verifikasi penuh & visual pada site client (`http://aios-client1.localhost:5173/`, view-only)**

- Jalankan `pytest -q`, `../../env/bin/ruff check aios_v1/tests/`, `cd frontend && npm run typecheck && npm run build`.
- Buka dan screenshot seluruh window/komponen yang berubah (termasuk `ApprovalCard` > 5 item bila tersedia, `Settings` tab Umum & Kelola Staf dropdown `FintoSelect`, `Artifact` `xlsx`, `Files`, `StartMenu`, `SearchFlyout`, `AgentPanel` input chat, `SAL-ORD-2026-00077` ukuran default).

- [ ] **Step 3: Commit sinkronisasi dokumen**

```bash
git add docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md
git commit -m "docs(desk): sinkronkan spec unifikasi pola tampilan dengan Ronde 2"
```

---

## Aturan Pencegahan Ketidakkonsistenan (Standar Permanen — Disetujui Ten, 25 Nov 2026)

### Kamus Pola UI (Sumber Kebenaran Tunggal di Desain Unifikasi)

Tabel ini dicatat sebagai **Kamus Pola UI** di dalam `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md` (bukan dokumen terpisah):

| Elemen UI | Pola Bersama Resmi | Lokasi Definisi |
| :--- | :--- | :--- |
| Judul seksi | `<h3 class="sec">` (tanpa ikon) | `base.css` |
| Baris daftar tindakan | `.domain-action-row` (`var(--fs-13)`, `align-items: baseline`) | `base.css` |
| Kotak field / metadata key-value | `.doc-fields` + `.doc-field` (`.doc-field-label`, `.doc-field-value`) | `base.css` |
| Tabel data & pratinjau | `.doc-table-wrap` + `.doc-table` (hover baris + `thead`) | `base.css` |
| Paginasi | `<PaginationBar>` (tanpa border dashed) | `PaginationBar.vue` + `base.css` |
| Tombol muat ulang | `.desk-refresh` / `.desk-refresh.is-icon` + `AppIcon name="refresh"` | `base.css` |
| Tombol retry `ErrorState` | `btn ghost` (default `ErrorState`) | `ErrorState.vue` + `base.css` |
| Dropdown | `<FintoSelect>` (zero `<select>` native) | `FintoSelect.vue` |
| State kosong, memuat, error | `.desk-state` (`1px dashed var(--line)`) & `.desk-error` | `base.css` |
| Spacing jendela & kartu | Token `var(--space-12)` / `var(--space-14)` tanpa padding ganda root | `base.css` |
| Kolom thread & input chat | `max-width: 780px; margin-inline: auto;` (`.ap-thread-inner`, `.ap-ctx`, `.ap-input`, `.ap-foot`) | `base.css` |

### Standar Permanen: Pagar `pytest` & Rule of Two

1. **Pagar `pytest` (tes statis otomatis di `aios_v1/tests/`):**
   - Menolak `<select>` native di seluruh `frontend/src/components/**/*.vue`.
   - Menolak `<table>` tanpa `class="doc-table"`.
   - Menolak nama kelas pesaing di `<style scoped>` (`*-table`, `*-dl`, `*-refresh`, `*-empty`, `*-error`, `*-section-title`).
   - Menolak tombol muat ulang yang memakai ikon selain `refresh`.
2. **Rule of Two untuk `<style scoped>`:**
   - Elemen yang unik di **1 window** boleh berada di `<style scoped>`.
   - Begitu elemen serupa muncul di **window ke-2**, wajib langsung dinaikkan ke `base.css` atau `components/base/` — dilarang menyalin style ke scoped window ke-2.
3. **Uji Visual Wajib Ukuran Default:**
   - Setiap perubahan UI wajib diverifikasi dengan screenshot pada **ukuran jendela default** (bukan hanya maksimal) menggunakan data nyata site client (`http://aios-client1.localhost:5173/`, view-only), serta `pytest -q`, `npm run typecheck`, dan `npm run build` hijau.
4. **Kebersihan Warna & Navigasi:**
   - Tidak ada literal warna (`#hex`, `rgb`, `rgba`) di komponen Vue maupun `base.css`, dan tidak ada link redirect `/app/` atau `target="_blank"`.

### Mekanisme Tetap Saat Muncul Elemen Berulang Baru (Disetujui Ten, 25 Nov 2026)

Bila di pekerjaan berikutnya muncul elemen UI yang dipakai di ≥ 2 tempat dan belum punya pola bersama:
1. **Jangan buat style scoped lokal di tempat kedua.** Tandai sebagai kandidat pola bersama sebelum menyalin gaya.
2. **Definisikan satu pola di `base.css` (atau `components/base/`) dan daftarkan ke Kamus Pola UI di `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md`** agar desain tetap menjadi satu sumber kebenaran.
3. **Tambahkan guard di tes statis (`test_sales_command_center_frontend.py`)** yang menolak pola lama atau tag native terlarang supaya regresi gaya tertangkap otomatis di `pytest -q`.

---

## Definition of Done

1. Seluruh 10 tugas (Task 1–9 implementasi + Task 10 sinkronisasi dokumen & verifikasi) selesai dengan commit lokal bersih di branch `feat/plugin-mcp-manager` (tanpa push, tanpa merge, tanpa migrate).
2. `pytest -q`, `ruff check`, `npm run typecheck`, dan `npm run build` hijau setelah edit terakhir.
3. Verifikasi visual pada data nyata site client (`http://aios-client1.localhost:5173/`, view-only) lengkap dengan screenshot untuk seluruh window dan komponen yang diubah, dan disetujui oleh Ten.
4. `docs/superpowers/specs/2026-11-24-unifikasi-pola-tampilan-design.md`, plan ini, dan kode di repo 100% sinkron.

## Yang Tidak Masuk Rencana

- Filter modul yang ringkas (belum diputuskan Ten).
- Perubahan angka `5` teratas dan `20` per halaman untuk daftar tindakan Sales Command Center.
- Perubahan keputusan `D1` sampai `D6` Sales Command Center.
- Perubahan tema, brand, perilaku klik/filter/persetujuan, atau penambahan fitur baru.
- Perubahan `aios_v1/lib/desktop_modules.py` atau API/skema backend.
- Tombol retry `SettingsWindow.vue` (`.settings-retry-btn`, kotak ikon 32px).
- `git push`, `merge`, `bench migrate`, atau modifikasi data pada site client.
