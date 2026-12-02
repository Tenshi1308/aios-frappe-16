# Sales Command Center — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development — jalankan satu subagent fresh per tugas secara **berurutan** (jangan paralel karena file yang disentuh saling tumpang tindih), lakukan review setelah tiap tugas, lalu review akhir seluruh branch di akhir. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Memperkaya jendela bidang Sales (`DomainWindow.vue`) di Finto Desk menjadi Sales Command Center dengan 6 kartu KPI hidup yang bisa diklik, grafik penjualan bulanan (`chart.js`), briefing deterministik & daftar tindakan harian baca-saja ber-cache pendek, jendela rincian dokumen (`DocumentDetailWindow`), penyerapan `Insight Proaktif`, serta penyesuaian Pet Fino.

**Architecture:** Backend Frappe memperluas mesin kartu domain di `aios_v1/lib/desktop_domains.py` + `aios_v1/api/desktop.py` (periode dinamis, perbandingan, dan rasio konversi penawaran lewat `aios_v1/lib/sales_command_center.py`), menambah endpoint baca-saja tergerbang cabang `desktop.sales_command_center` (grafik 12 bulan + briefing & daftar tindakan hibrida dengan cache Redis 180 detik) dan `desktop.document` (rincian dokumen + tabel item) serta preset filter server-owned di `aios_v1/lib/desktop_modules.py`. Frontend Vue memperkaya `DomainWindow.vue` dengan sub-komponen domain-agnostic (`SalesMonthlyChart.vue`, `DomainCommandSection.vue`), jendela baru `DocumentDetailWindow.vue`, ukuran awal jendela lebih lega di `useWindowManager.ts`, penyerapan ikon/jendela `Insight Proaktif`, dan sinkronisasi docking serta attention Pet Fino.

**Tech Stack:** Frappe 16 / ERPNext (Python 3.14), Redis cache (`frappe.cache`), Vue 3 + TypeScript + Pinia + Vite, `chart.js` (tree-shaken, tanpa wrapper tambahan), Frappe `IntegrationTestCase` (`bench --site aios-v16.localhost run-tests`), `pytest`, `ruff`.

**Spec:** `docs/superpowers/specs/2026-11-24-sales-command-center-design.md` (rujukan investigasi: `laporan-investigasi-sales-command-center.md`).

**Keterikatan Flow Utama:** Langkah 6 Flow Utama (`docs/00-poc-target.md` §1.1 — Client memakai Finto/Ekasa Desk di site-nya sendiri); kontrak Flow Utama tidak boleh rusak.

## Global Constraints

- Hanya bidang **Sales** (v1); Freeze Lapis B tetap berlaku (4 bidang aktif, tidak ada bidang baru).
- Tidak membuat DocType baru dan tidak memperluas `ERP_CLIENT_DOCTYPES` (tetap 17 DocType di `aios_v1/permissions.py:49-67`).
- Pengayaan `DomainWindow.vue` (bukan ikon/window baru terpisah, bukan Frappe Workspace, bukan gelembung chat pet Fino).
- Agent hanya memberi tahu; nol pembuatan `Pending Action Draft` otomatis, nol penulisan ke `AIOS Proactive Insight Log` / `AIOS Conversation` / Telegram dari endpoint Command Center, dan **0 token LLM** (briefing deterministik).
- Data harus hidup dari ERPNext saat itu; data contoh verifikasi memakai tanggal relatif, berlabel `DEMO`, dan punya pembersihan aman.
- 6 kartu Sales v1 yang dikunci:
  1. Penjualan bulan ini + pertumbuhan MoM vs bulan lalu (`Sales Invoice`, neto termasuk retur karena `is_return=1` punya `base_grand_total` negatif).
  2. Konversi penawaran rolling 90 hari terakhir (`Quotation`, `docstatus=1`): 3 status (`full_success` = semua barang dipesan, `partial_success` = sebagian barang dipesan, `no_conversion` = tidak ada barang dipesan); `Open`/`Replied` sebelum `valid_till` tidak dihitung gagal melainkan dilaporkan sebagai `pending_count`; metrik kuantitas `ordered_qty / quoted_qty * 100%` lewat `Sales Order Item` (`prevdoc_docname` + `quotation_item`) dengan fallback ke berbasis status (`Ordered` = 100%, `Partially Ordered` = 50%, lainnya = 0%) bila tautan kosong — **DIKUNCI Ten (24 Nov 2026)**; pembanding 90 hari sebelumnya `[D-179..D-90]` — **DIKUNCI Ten (24 Nov 2026)**.
  3. Order aktif (`Sales Order`, `docstatus=1`, `status not in ["Closed", "Completed"]`).
  4. Pending kirim (`Sales Order`, `docstatus=1`, `per_delivered < 100`, `status in ["To Deliver and Bill", "To Deliver"]`).
  5. Pending tagih cara A (`Delivery Note`, `docstatus=1`, `is_return=0`, `per_billed < 100`, `status not in ["Closed", "Completed", "Return", "Return Issued"]`, selaras dengan detektor `delivered_unbilled`).
  6. Tagihan belum dibayar (`Sales Invoice`, `docstatus=1`, `outstanding_amount > 0`).
  - Kartu performa `Sales Partner` / `Territory` ditunda dari v1.
- Grafik bulanan memakai `chart.js` (tree-shaken, tanpa wrapper tambahan); warna wajib dibaca dari CSS variables lewat `getComputedStyle` dan re-render saat tema Light/Dark atau brand Finto/Ekasa berubah.
- Kepatuhan `test_frontend_no_hardcode.py`: nol literal warna (`#hex`, `rgb`, `rgba`) di seluruh komponen Vue & `base.css` (hanya di `tokens.css`); nol nama bidang literal di `<template>` `DomainWindow.vue` dan `StartMenu.vue`; nol nama DocType literal di `frontend/src/components/module/`; nol empty `catch {}` di `frontend/src/stores/`.
- Zero silent errors: setiap `except` di backend wajib `log_exception` dan/atau `raise ... from exc`.
- Gerbang cabang fail-closed: semua endpoint Command Center, preset filter, dan `desktop.document` wajib mengecek cabang aktif **sebelum** membaca cache Redis atau DB; `DomainWindow.vue` wajib membersihkan `domainData[key]` saat gagal akses agar tidak bocor stale UI.
- Ikon & jendela terpisah `Insight Proaktif` diserap ke Command Center Sales; tab pengaturan jadwal detektor `Insight Proaktif` di `SettingsWindow.vue` (K9) tetap dipertahankan.
- Site uji backend: `aios-v16.localhost` (4 cabang aktif); **jangan** mengaktifkan Sales di `aios-client1.localhost` (keadaan uji disengaja per `docs/00-poc-target.md:190`). Tanpa `git push` dan tanpa `bench migrate`.

## Review Focus

1. **Cabang Sales dimatikan saat cache Redis masih hangat atau jendela Sales sudah terbuka:** endpoint `desktop.sales_command_center` & `desktop.document` wajib menolak sebelum membaca cache, dan `DomainWindow.vue` wajib mengosongkan `domainData['sales']` agar data lama tidak tampil di bawah banner error. *(Dipin di Task 2, Task 3, Task 4, Task 7)*
2. **Pembagi nol & edge case periode (bulan lalu = 0, semua penawaran masih `Open`/`Replied` belum lewat `valid_till`, atau tautan `Sales Order Item.prevdoc_docname` kosong):** `delta_percent` harus `null` (bukan `ZeroDivisionError`/`Infinity`), `pending` tidak dihitung gagal, dan metrik kuantitas fallback rapi ke berbasis status. *(Dipin di Task 1)*
3. **Composite key `<customer>::<item_code>` pada detektor `purchase_pattern_reorder` dan `pricing_discount_anomaly`:** mengklik baris tindakan komposit tidak boleh memanggil `desktop.document` dengan nama `Customer::ITEM` (yang akan gagal), melainkan membuka modul/filter customer yang valid. *(Dipin di Task 2, Task 7)*
4. **Ganti tema Light/Dark atau brand Finto/Ekasa saat Command Center terbuka & aturan zero-hardcode:** grafik `chart.js` wajib memperbarui warna dari CSS variables tanpa literal warna di komponen, dan `<template>` `DomainWindow.vue` bebas nama bidang literal agar `test_frontend_no_hardcode.py` hijau. *(Dipin di Task 5, Task 7)*
5. **Jendela Command Center lebar (`980×640`) + penyerapan `Insight Proaktif` terhadap Pet Fino & tool agent `open_window("insights")`:** Fino tetap menempel rapi di title bar tanpa menimpa judul/tombol kontrol, attention Fino hilang begitu beranda Sales dibuka, dan `/?insights=1` maupun `open_window("insights")` tetap bekerja mengarah ke beranda Sales. *(Dipin di Task 8)*

---

## File Structure

### Backend (Create)
- `aios_v1/lib/sales_command_center.py` — logika domain Sales Command Center: evaluasi kartu periodik & rasio konversi penawaran 90 hari (3 status + metrik kuantitas + fallback + pembanding 90 hari), agregasi grafik penjualan 12 bulan (neto inkl. retur), builder briefing deterministik + daftar tindakan terurut + pemetaan aksi klik (termasuk composite key), dan cache Redis pendek (TTL 180 detik).
- `aios_v1/tests/test_sales_command_center.py` — integration test Frappe untuk kalkulasi 6 kartu, konversi penawaran, grafik 12 bulan, briefing/daftar tindakan hibrida, cache hit/bypass, dan gerbang cabang sebelum cache.
- `aios_v1/tests/test_sales_command_center_frontend.py` — static contract test Python untuk tipe/store/stale-UI cleanup, `SalesMonthlyChart.vue`, `DocumentDetailWindow.vue`, `DomainCommandSection.vue`, dan penyerapan `Insight Proaktif`.

### Backend (Modify)
- `aios_v1/lib/desktop_domains.py` — perbarui katalog kartu domain `sales` menjadi 6 kartu v1 dengan properti deklaratif (`date_field`, `period`, `compare_period`, `calculator`, `action`) + validasi katalog.
- `aios_v1/lib/desktop_modules.py` — tambah peta `presets` server-owned per modul Sales, tambah filter `name` di modul Sales, dan tambah spesifikasi `detail_fields` + `child_table` read-only untuk `desktop.document`.
- `aios_v1/api/desktop.py` — perluas `_domain_definition` & `_domain_card_value` (periode, perbandingan, rasio, `format: "percent"`, `action`, konsistensi `"Item Price"` di `:379`); dukung `preset` & `name` di `_read_filters`/`_server_filters`; tambah endpoint `GET` `sales_command_center(force_refresh=0)` dan `document(module, name)`.
- `aios_v1/lib/sales_proactive.py` — perbarui teks arahan overflow di `build_proactive_summary` (`:510`) agar mengarah ke beranda `Sales` di Desk (bukan aplikasi terpisah `Insight Proaktif`).
- `aios_v1/setup_poc/seed_sales_proactive_demo.py` — tambah helper seed & cleanup data DEMO bertanggal relatif untuk verifikasi manual Sales Command Center.
- `aios_v1/tests/test_desktop_domains.py` — perbarui ekspektasi 6 kartu Sales + resolusi filter periode + perbaiki bug pre-existing duplikat `_set_active_branches` (`:210-226`).
- `aios_v1/tests/test_desktop_modules.py` — tambah tes untuk `preset` filter server-owned, filter `name`, dan endpoint `desktop.document`.
- `aios_v1/tests/test_pet_fino.py`, `aios_v1/tests/test_pet_fino_v2.py`, `aios_v1/tests/test_sales_proactive_tahap3.py` — selaraskan tes dengan penyerapan `Insight Proaktif` ke `DomainWindow.vue` dan docking Fino pada jendela besar.

### Frontend (Create)
- `frontend/src/components/domain/SalesMonthlyChart.vue` — komponen grafik penjualan bulanan berbasis `chart.js` (tree-shaken), warna dari CSS tokens via `getComputedStyle`, reaktif tema/brand/resize.
- `frontend/src/components/domain/DomainCommandSection.vue` — tampilan terpadu grafik bulanan + kartu briefing deterministik + daftar tindakan harian dengan handler klik dokumen/filter.
- `frontend/src/components/windows/DocumentDetailWindow.vue` — jendela baca-saja rincian dokumen (header, status, tabel item, tombol *"Tanya agent soal dokumen ini"*).

### Frontend (Modify)
- `frontend/package.json`, `frontend/package-lock.json` — tambah dependency `chart.js` terpin.
- `frontend/src/types/index.ts` — perluas `DomainCard`, `ModuleFilters`; tambah `SalesCommandCenterData`, `MonthlySalesPoint`, `CommandActionItem`, `DocumentDetailData`, `DomainCardAction`.
- `frontend/src/api/modules.ts`, `frontend/src/api/mock/modules.ts` — tambah `fetchSalesCommandCenter`, `fetchDocumentDetail`, dukungan `preset`/`name` di `cleanFilters`, dan mapper `DomainCard` baru.
- `frontend/src/composables/useWindowManager.ts` — tambah parameter opsional `opts?: { w?: number; h?: number }` pada `open()`.
- `frontend/src/stores/modules.ts` — tambah state/action Command Center (`refreshSalesCommandCenter`), `openModule(key, opts)`, `openDocument(moduleKey, docName)`, perbaikan stale-UI di `refreshDomain`, dan size hint jendela lebar (`980×640`) untuk domain aktif Sales.
- `frontend/src/components/module/ModuleWindow.vue` — tampilan chip preset aktif + baris klik buka `DocumentDetailWindow`.
- `frontend/src/components/domain/DomainWindow.vue` — integrasi 6 kartu klik + `delta_percent`/breakdown + `DomainCommandSection` + `clearProactiveUnread()` + pembersihan tampilan saat error.
- `frontend/src/components/shell/WindowHost.vue` — daftarkan `DocumentDetailWindow` (`doc:...`), hapus `InsightsWindow`.
- `frontend/src/views/DesktopView.vue` — hapus ikon desktop `Insight Proaktif`; arahkan `/?insights=1` ke `modules.openDomain('sales')`.
- `frontend/src/stores/chat.ts` — arahkan `onOpenWindow('insights')` ke `modules.openDomain('sales')`; hapus impor `insightsFilter`.
- `frontend/src/components/base/FinoPet.vue` — pastikan `resolveWindowAnchor` menangani jendela besar (termasuk batas judul vs tombol kontrol) dan sinkronisasi layout rapi.
- `frontend/src/styles/tokens.css`, `frontend/src/styles/base.css` — token visual baru (tinggi grafik, ukuran komponen) dan tata letak responsif 2 kolom / 1 kolom untuk `.domain-win` + styling kartu klik, briefing, daftar tindakan, dan `DocumentDetailWindow`.

### Frontend (Delete)
- `frontend/src/components/windows/InsightsWindow.vue` — diserap ke Command Center Sales.
- `frontend/src/composables/insightsFilter.ts` — tidak lagi dipakai setelah `InsightsWindow.vue` dihapus.

---

### Task 1: Backend Mesin Kartu Domain & 6 Kartu Sales v1 (Termasuk Perbaikan `"Invoice bulan ini"` & Konversi Penawaran)

**Files:**
- Create: `aios_v1/lib/sales_command_center.py`
- Modify: `aios_v1/lib/desktop_domains.py:9-57`, `:295-336`
- Modify: `aios_v1/api/desktop.py:346-401`, `:451-470`
- Modify/Test: `aios_v1/tests/test_desktop_domains.py:210-226`, `:342-442`
- Create Test: `aios_v1/tests/test_sales_command_center.py`

**Interfaces:**
- Consumes: `aios_v1.lib.branch_activation.is_branch_active`, `aios_v1.permissions.ERP_CLIENT_DOCTYPES`
- Produces:
  - `aios_v1.lib.sales_command_center.compute_quotation_conversion(company_id: str, today: date | None = None) -> dict` mengembalikan `{ "value": float, "delta_percent": float | None, "previous_value": float, "breakdown": { "full_success": int, "partial_success": int, "no_conversion": int, "pending_count": int, "qty_conversion_percent": float | None, "qty_source": "sales_order_item" | "status_fallback" } }`
  - `aios_v1.lib.desktop_domains._DOMAINS` untuk `"sales"` dengan 6 kartu (`revenue_month`, `quotation_conversion`, `open_orders`, `pending_delivery`, `pending_billing`, `receivable`) dan kontrak kartu `DomainCard` (`key`, `label`, `value`, `format`: `"number" | "currency" | "percent"`, `currency?`, `delta_percent?`, `previous_value?`, `breakdown?`, `action?`).

- [ ] **Step 1: Write failing tests for 6 Sales cards, period filtering, zero-divisor MoM, quotation conversion breakdown, and duplicate `_set_active_branches` cleanup**

Di `aios_v1/tests/test_desktop_domains.py` dan `aios_v1/tests/test_sales_command_center.py`:
- Hapus definisi duplikat `_set_active_branches` di `test_desktop_domains.py:210-219` dan pindahkan assertion `:220-226` ke `test_catalog_contains_active_only_and_tracks_planned_count` (`:178-194`).
- Di `test_desktop_domains.py:345`, perbarui tuple menjadi `("sales", 6)`.
- Di `test_sales_command_center.py`: tulis `TestSalesCards` dengan:
  - `test_revenue_month_excludes_previous_month_and_handles_zero_prev`: buat 1 `Sales Invoice` demo di bulan berjalan (Rp 1.000.000), 1 `Sales Invoice` Credit Note (`is_return=1`, -Rp 200.000) di bulan berjalan, dan 1 `Sales Invoice` bulan lalu (Rp 500.000); verifikasi `revenue_month.value == 800000.0`, `previous_value == 500000.0`, `delta_percent == 60.0`; lalu bila bulan lalu 0, verifikasi `delta_percent is None`.
  - `test_quotation_conversion_90d_classifies_three_statuses_excludes_active_open_and_fallbacks`: verifikasi `Ordered` -> `full_success`, `Partially Ordered` -> `partial_success`, `Lost`/`Expired` -> `no_conversion`, `Open`/`Replied` dengan `valid_till >= today` -> `pending_count` (tidak masuk penyebut gagal), fallback ke status bila `Sales Order Item.prevdoc_docname` kosong (`qty_source == "status_fallback"`), dan hitungan dari `Sales Order Item` bila tertaut (`qty_source == "sales_order_item"`).
  - `test_pending_delivery_and_pending_billing_cards`: verifikasi `pending_delivery` menghitung `Sales Order` (`docstatus=1`, `per_delivered < 100`, `status in ["To Deliver and Bill", "To Deliver"]`) dan `pending_billing` menghitung `Delivery Note` (`docstatus=1`, `is_return=0`, `per_billed < 100`).

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/samue/mybench-v16 && bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_sales_command_center`
Expected: FAIL (`ModuleNotFoundError: No module named 'aios_v1.lib.sales_command_center'` / `AssertionError`).

- [ ] **Step 3: Implement `compute_quotation_conversion` and card period/comparison/action support**

- Di `aios_v1/lib/sales_command_center.py`:
  - Implementasikan `resolve_period_bounds(period: str, today: date | None = None) -> tuple[date, date]` untuk `"current_month"`, `"previous_month"`, `"rolling_90d"` (`[today - 89d, today]`), `"prev_rolling_90d"` (`[today - 179d, today - 90d]`).
  - Implementasikan `compute_quotation_conversion(company_id: str, today: date | None = None) -> dict` dengan query `frappe.get_list` pada `Quotation` (`docstatus=1`, `company=company_id`, `transaction_date between [...]`) + cek `Sales Order Item` (`prevdoc_docname`, `quotation_item`, `qty`, `docstatus=1`) dan fallback berbasis status (`Ordered`=100%, `Partially Ordered`=50%, lainnya=0%) bila total `ordered_qty == 0` sementara ada quotation berstatus konversi.
- Di `aios_v1/lib/desktop_domains.py`:
  - Perbarui kartu domain `"sales"` menjadi tepat 6 key: `revenue_month` (`date_field: "posting_date"`, `period: "current_month"`, `compare_period: "previous_month"`, `action: {"module": "sales_invoice", "preset": "current_month"}`), `quotation_conversion` (`calculator: "quotation_conversion_90d"`, `format: "percent"`, `action: {"module": "quotation", "preset": "converted_90d"}`), `open_orders` (`action: {"module": "sales_order", "preset": "open_orders"}`), `pending_delivery` (`action: {"module": "sales_order", "preset": "pending_delivery"}`), `pending_billing` (`action: {"module": "delivery_note", "preset": "pending_billing"}`), `receivable` (`action: {"module": "sales_invoice", "preset": "unpaid"}`).
  - Perluas `_validate_domain_catalog` agar memvalidasi `date_field` (jika ada) dan `format in {"number", "currency", "percent"}`.
- Di `aios_v1/api/desktop.py`:
  - Perbarui `_domain_definition` (`:356-370`) untuk ikut memvalidasi `card.get("date_field")` terhadap `allowed_fields`.
  - Perbarui `_domain_card_value` (`:373-400`) untuk menyamakan pengecualian non-company dengan `{"Customer", "Supplier", "Item", "Item Price"}`, mendukung `calculator == "quotation_conversion_90d"`, menyuntikkan filter tanggal periode `period` & `compare_period` (menghitung `delta_percent` dengan aman saat `previous_value == 0`), dan meneruskan `action` jika ada.
- Perbarui `aios_v1/tests/test_desktop_domains.py:345, 363-378` agar mengikuti resolusi filter periode & 6 kartu Sales.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd /home/samue/mybench-v16 && bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_desktop_domains && bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_sales_command_center`
Expected: PASS (all tests green).

- [ ] **Step 5: Commit**

```bash
git add aios_v1/lib/sales_command_center.py aios_v1/lib/desktop_domains.py aios_v1/api/desktop.py aios_v1/tests/test_desktop_domains.py aios_v1/tests/test_sales_command_center.py
git commit -m "feat(sales): extend domain cards to 6 v1 KPIs and fix revenue_month date filter"
```

---

### Task 2: Backend Endpoint `desktop.sales_command_center` (Grafik 12 Bulan + Briefing Deterministik + Daftar Tindakan Hibrida + Cache)

**Files:**
- Modify: `aios_v1/lib/sales_command_center.py`
- Modify: `aios_v1/api/desktop.py` (tambah endpoint `sales_command_center`)
- Test: `aios_v1/tests/test_sales_command_center.py`

**Interfaces:**
- Consumes:
  - `aios_v1.api.desktop._require_active_client`, `_domain_definition("sales")`, `_company_context`
  - `aios_v1.lib.sales_proactive.scan_quotation_followup`, `scan_so_fulfillment`, `scan_delivered_unbilled`, `scan_churn`, `scan_purchase_pattern`, `scan_pricing_anomaly`, `scan_drafting`, `scan_transaction_anomaly`, `_format_finding_timing`, `_DETECTOR_LABELS`
- Produces:
  - `aios_v1.lib.sales_command_center.get_sales_command_center_payload(company_id: str, currency: str, force_refresh: bool = False, today: date | None = None) -> dict`
  - `GET /api/method/aios_v1.api.desktop.sales_command_center?force_refresh=0` mengembalikan:
    ```python
    {
        "company": {"id": str, "name": str, "currency": str},
        "generated_at": str,
        "cached": bool,
        "last_proactive_scan_at": str | None,
        "monthly_sales": [{"month": "YYYY-MM", "label": str, "total": float}],  # tepat 12 bulan urut kronologis
        "briefing": {
            "headline": str,
            "highlights": list[str],
            "detector_counts": [{"rule_key": str, "label": str, "count": int, "total_value": float}],
            "note": str,  # menegaskan pemberitahuan saja, 0 draf otomatis
        },
        "actions": [
            {
                "id": str,
                "rule_key": str,
                "rule_label": str,
                "priority_group": "daily" | "analytic",
                "reference_doctype": str,
                "reference_name": str,
                "customer_name": str,
                "amount": float,
                "timing": str,
                "summary": str,
                "is_demo": bool,
                "target": {"kind": "document", "module": str, "name": str}
                          | {"kind": "module_filter", "module": str, "filters": dict},
            }
        ],
    }
    ```

- [ ] **Step 1: Write failing tests for monthly chart series, deterministic briefing, composite key target mapping, cache behavior, and branch guard before cache**

Di `aios_v1/tests/test_sales_command_center.py`, tambahkan `TestSalesCommandCenterPayload`:
- `test_monthly_sales_returns_12_months_with_zero_fill_and_net_returns`: verifikasi panjang `monthly_sales == 12`, bulan tanpa invoice bernilai `0.0`, dan Credit Note (`is_return=1`) mengurangi total bulan bersangkutan.
- `test_briefing_and_actions_are_read_only_zero_llm_and_map_composite_keys`: pastikan memanggil `sales_command_center` **tidak** menambah `AIOS Proactive Insight Log`, **tidak** membuat `AIOS Conversation`, **tidak** membuat `Pending Action Draft`, dan memetakan temuan `pricing_discount_anomaly` dengan `reference_name="CUST-001::ITEM-001"` menjadi `target = {"kind": "module_filter", "module": "sales_invoice", "filters": {"party": "CUST-001"}}` (bukan `kind: "document"` dengan `name: "CUST-001::ITEM-001"`).
- `test_branch_gate_blocks_before_reading_warm_redis_cache`: isi cache `aios:sales_command_center:<company>` terlebih dahulu saat Sales aktif, lalu matikan `sales` di `AIOS Branch Activation`, lalu panggil `desktop_api.sales_command_center()` -> wajib melempar `frappe.ValidationError` ("tidak aktif") dan tidak mengembalikan data cache.
- `test_force_refresh_bypasses_cache`: verifikasi panggilan kedua tanpa `force_refresh` mengembalikan `cached=True`, dan dengan `force_refresh=1` menghitung ulang (`cached=False`).

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /home/samue/mybench-v16 && bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_sales_command_center`
Expected: FAIL (`AttributeError` / method `sales_command_center` belum ada).

- [ ] **Step 3: Implement `get_sales_command_center_payload` and `@_safe_api_errors("desktop.sales_command_center")`**

- Di `aios_v1/lib/sales_command_center.py`:
  - `build_monthly_sales_series(company_id: str, months: int = 12, today: date | None = None) -> list[dict]`: query `Sales Invoice` (`docstatus=1`, `company=company_id`, `posting_date >= start_month`), kelompokkan per `YYYY-MM` di Python/SQL, isi bulan kosong dengan `0.0`.
  - `_resolve_action_target(finding: dict) -> dict`: peta deterministik `reference_doctype` -> `module_key` (`Quotation`->`quotation`, `Sales Order`->`sales_order`, `Delivery Note`->`delivery_note`, `Sales Invoice`->`sales_invoice`, `Customer`->`customer`); jika `"::" in reference_name` pecah `customer, _item = reference_name.split("::", 1)` dan kembalikan `{"kind": "module_filter", "module": "sales_invoice" if rule_key == "pricing_discount_anomaly" else "customer", "filters": {"party": customer}}`.
  - `_build_deterministic_briefing(findings: list[dict], monthly_sales: list[dict]) -> dict`: ringkas temuan 8 detektor tanpa LLM (elompokkan `daily` = `quotation_followup`, `so_fulfillment`, `delivered_unbilled`; `analytic` = 5 detektor lain; urut nilai terbesar; sertakan `note` bahwa tidak ada draf dibuat otomatis).
  - `get_sales_command_center_payload(...)`: cache di `frappe.cache` key `f"aios:sales_command_center:{company_id}"` TTL `180` detik (kecuali saat `getattr(frappe.flags, "in_test", False)` tetap uji mekanisme cache terkendali atau isolasi per key test).
- Di `aios_v1/api/desktop.py`:
  - Tambah `@_safe_api_errors("desktop.sales_command_center") def sales_command_center(force_refresh=0):` yang memanggil `_require_active_client()` lalu `_domain_definition("sales")` **sebelum** `_company_context()` dan `get_sales_command_center_payload(...)`.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd /home/samue/mybench-v16 && bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_sales_command_center`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add aios_v1/lib/sales_command_center.py aios_v1/api/desktop.py aios_v1/tests/test_sales_command_center.py
git commit -m "feat(sales): add cached read-only sales_command_center API with branch gate"
```

---

### Task 3: Backend Preset Filter Server-Owned (`desktop.module`/`desktop.list`) & Endpoint Baca-Saja `desktop.document`

**Files:**
- Modify: `aios_v1/lib/desktop_modules.py` (tambah `presets` di definisi modul Sales, filter `name`, dan metadata `detail_fields`/`items_doctype`/`items_fields`)
- Modify: `aios_v1/api/desktop.py:35`, `:190-266`, `:472-494` + tambah `document(module: str, name: str)`
- Test: `aios_v1/tests/test_desktop_modules.py`

**Interfaces:**
- Consumes: `aios_v1.api.desktop._require_active_client`, `_definition`, `_company_context`, `_server_filters`
- Produces:
  - `_ALLOWED_FILTER_KEYS = frozenset({"date_from", "date_to", "status", "party", "name", "preset"})`
  - Preset server-owned:
    - `sales_invoice`: `"current_month"` (resolves to `posting_date between [month_start, month_end]`), `"unpaid"` (`outstanding_amount > 0`)
    - `quotation`: `"converted_90d"` (`transaction_date between [today-89d, today]`, `status in ["Ordered", "Partially Ordered"]`), `"open_pending"` (`status in ["Open", "Replied"]`)
    - `sales_order`: `"open_orders"` (`status not in ["Closed", "Completed"]`), `"pending_delivery"` (`per_delivered < 100`, `status in ["To Deliver and Bill", "To Deliver"]`)
    - `delivery_note`: `"pending_billing"` (`is_return: 0`, `per_billed < 100`, `status not in ["Closed", "Completed", "Return", "Return Issued"]`)
  - `GET /api/method/aios_v1.api.desktop.document?module=<key>&name=<docname>` mengembalikan:
    ```python
    {
        "module": dict,  # _public_module(definition)
        "doctype": str,
        "name": str,
        "company": {"id": str, "name": str, "currency": str},
        "fields": [{"key": str, "label": str, "value": Any, "format": str}],
        "items_columns": [{"key": str, "label": str, "field": str, "format": str}],
        "items": list[dict],
    }
    ```

- [ ] **Step 1: Write failing tests for server-owned presets, `name` filter, and `desktop.document` endpoint**

Di `aios_v1/tests/test_desktop_modules.py`, tambahkan:
- `test_preset_filters_resolve_server_side_and_reject_unknown_preset`: panggil `desktop_api.list(module="sales_order", doctype="Sales Order", filters=json.dumps({"preset": "pending_delivery"}))` -> verifikasi filter yang dikirim ke `frappe.get_list` berisi `per_delivered: ["<", 100]` dan `status: ["in", ["To Deliver and Bill", "To Deliver"]]`; memanggil `preset: "hacked"` melempar `frappe.ValidationError`.
- `test_name_filter_filters_exact_or_like_document_name`: `filters={"name": "SAL-ORD-001"}` menyaring ke `name`.
- `test_document_endpoint_returns_header_and_items_scoped_and_gated`: memverifikasi `desktop_api.document(module="sales_order", name=...)` mengembalikan `fields` + `items`, menolak `docstatus != 1` (jika modul `base_filters` mensyaratkan `docstatus=1`), menolak dokumen milik company lain, dan menolak bila cabang Sales mati (`frappe.ValidationError`).

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /home/samue/mybench-v16 && bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_desktop_modules`
Expected: FAIL (`preset` ditolak `_ALLOWED_FILTER_KEYS` dan `desktop_api.document` belum ada).

- [ ] **Step 3: Implement `presets`, `name` filter, and `desktop.document`**

- Di `aios_v1/lib/desktop_modules.py`:
  - Tambahkan `"name"` ke `filters` dan `filter_fields` (`{"field": "name", "operator": "like"}`) untuk modul Sales (`sales_invoice`, `sales_order`, `quotation`, `delivery_note`, `customer`, `item`, `item_price`).
  - Tambahkan peta `MODULE_PRESET_FILTERS` di level modul (atau field `"presets"` yang tetap disaring agar internal query tidak bocor ke `_public_module`, hanya `preset_labels: [{"key", "label"}]` yang diekspos di `get_module_catalog`).
  - Tambahkan konfigurasi `DETAIL_SPECS` per modul (`sales_invoice`, `sales_order`, `quotation`, `delivery_note`, `customer`, `item`, `item_price`) berisi daftar field header + spesifikasi child table `items` (jika dokumen transaksi memiliki child table `items`).
- Di `aios_v1/api/desktop.py`:
  - Perluas `_ALLOWED_FILTER_KEYS` dengan `"name"` dan `"preset"`.
  - Di `_read_filters`: validasi `preset` terhadap preset modul terkait (atau lempar `frappe.ValidationError` bila tidak dikenal) dan resolusi `current_month` memakai `resolve_period_bounds`.
  - Tambah `@_safe_api_errors("desktop.document") def document(module: str, name: str):` menggunakan `_require_active_client()`, `_definition(module)` (yang otomatis menerapkan gerbang cabang aktif), `frappe.get_list` / `frappe.get_doc` dengan pengecekan `company` & `has_permission(..., ptype="read")` serta `base_filters` (`docstatus=1`), tanpa membocorkan field di luar `DETAIL_SPECS`.

- [ ] **Step 4: Run test to verify it passes**

Run: `cd /home/samue/mybench-v16 && bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_desktop_modules`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add aios_v1/lib/desktop_modules.py aios_v1/api/desktop.py aios_v1/tests/test_desktop_modules.py
git commit -m "feat(desktop): add server-owned filter presets and read-only document detail API"
```

---

### Task 4: Frontend Tipe, API, Mock, Window Manager Size Hint, Store, dan `ModuleWindow` Preset + Klik Baris

**Files:**
- Modify: `frontend/src/types/index.ts:253-345`
- Modify: `frontend/src/api/modules.ts:58-63`, `:157-171`, `:304-449`, `:820-880`
- Modify: `frontend/src/api/mock/modules.ts:119-200`
- Modify: `frontend/src/composables/useWindowManager.ts:27-52`
- Modify: `frontend/src/stores/modules.ts:58-250`, `:296-339`
- Modify: `frontend/src/components/module/ModuleWindow.vue:24-86`, `:229-294`
- Create Test: `aios_v1/tests/test_sales_command_center_frontend.py`

**Interfaces:**
- Consumes: API `desktop.sales_command_center`, `desktop.document`, `desktop.module` / `list` (dengan `preset`, `name`).
- Produces:
  - `DomainCard` diperluas (`format: 'number' | 'currency' | 'percent'`, `delta_percent?: number | null`, `previous_value?: number`, `breakdown?: QuotationConversionBreakdown`, `action?: { module: string; preset?: string }`)
  - `SalesCommandCenterData`, `CommandActionItem`, `DocumentDetailData` di `frontend/src/types/index.ts`
  - `useWindowManager().open(id: string, title: string, opts?: { w?: number; h?: number })`
  - `useModulesStore().openModule(key: string, opts?: { filters?: ModuleFilters })`
  - `useModulesStore().openDocument(moduleKey: string, docName: string)` (membuka window `doc:${moduleKey}:${docName}`)
  - `useModulesStore().refreshSalesCommandCenter(force = false)`
  - `useModulesStore().refreshDomain(key)` membersihkan `delete this.domainData[key]` pada error agar stale UI tidak bertahan.

- [ ] **Step 1: Write failing static contract test for types, store actions, stale-UI cleanup, and `ModuleWindow` row click**

Di `aios_v1/tests/test_sales_command_center_frontend.py`:
- `test_types_and_api_define_command_center_and_document_contracts`: assert `SalesCommandCenterData`, `DocumentDetailData`, `fetchSalesCommandCenter`, `fetchDocumentDetail` ada dan `'preset'`, `'name'` ada di `ALLOWED_FILTER_KEYS` `api/modules.ts`.
- `test_modules_store_clears_stale_domain_data_and_supports_preset_and_document`: assert `refreshDomain` menghapus `this.domainData[key]` di blok `catch`, dan `openModule` menerima `opts?: { filters?: ModuleFilters }`, serta `openDocument` ada.
- `test_module_window_supports_preset_chip_and_clickable_rows`: assert `ModuleWindow.vue` memakai `modules.openDocument` saat baris diklik dan merender indikator preset aktif, tanpa menyebut nama DocType literal (`test_frontend_no_hardcode.py`).

- [ ] **Step 2: Run static test to verify it fails**

Run: `cd /home/samue/mybench-v16/apps/aios_v1 && pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Implement types, API client/mock, `useWindowManager` size hint, `modules` store updates, and `ModuleWindow` enhancements**

- Perbarui `frontend/src/types/index.ts`, `frontend/src/api/modules.ts`, dan `frontend/src/api/mock/modules.ts` (jaga mock konsisten dengan seluruh tipe baru agar `npm run typecheck` lulus).
- Perbarui `useWindowManager.ts`: `open(id, title, opts?: { w?: number; h?: number })` memakai `opts?.w` / `opts?.h` yang dijepit terhadap `bounds()`.
- Perbarui `stores/modules.ts`:
  - `refreshDomain`: pada `catch`, hapus `delete this.domainData[key]` sehingga data lama dari cabang yang baru dimatikan tidak pernah tertampil di bawah banner error.
  - `openDomain(key)`: bila `key === 'sales'` (atau saat domain memiliki command center), buka dengan `{ w: 980, h: 640 }`.
  - `openModule(key, opts)`: bila `opts?.filters` diberikan, selalu panggil `refreshModule(key, { page: 1, filters: opts.filters })` walaupun `moduleData[key]` sudah ada di cache store.
  - `openDocument(moduleKey, docName)` & `refreshDocument(moduleKey, docName)`.
  - `refreshSalesCommandCenter(force = false)`.
- Perbarui `ModuleWindow.vue`: tampilkan badge/chip bila `preset` aktif (dengan tombol Reset), dan jadikan `<tr class="mod-row-clickable" @click="onOpenRow(row)">` membuka `modules.openDocument(props.moduleKey, String(row.name))` jika `row.name` ada.

- [ ] **Step 4: Run static tests & frontend typecheck**

Run: `cd /home/samue/mybench-v16/apps/aios_v1 && pytest -q aios_v1/tests/test_sales_command_center_frontend.py aios_v1/tests/test_frontend_no_hardcode.py && cd frontend && npm run typecheck`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/types/index.ts frontend/src/api/modules.ts frontend/src/api/mock/modules.ts frontend/src/composables/useWindowManager.ts frontend/src/stores/modules.ts frontend/src/components/module/ModuleWindow.vue aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "feat(frontend): add command center store/API contracts, window size hint, and module row click"
```

---

### Task 5: Frontend Grafik Bulanan `SalesMonthlyChart.vue` (`chart.js` Tree-Shaken + Reaktif Tema/Brand)

**Files:**
- Modify: `frontend/package.json`, `frontend/package-lock.json`
- Create: `frontend/src/components/domain/SalesMonthlyChart.vue`
- Modify: `frontend/src/styles/tokens.css`, `frontend/src/styles/base.css`
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`, `aios_v1/tests/test_frontend_no_hardcode.py`

**Interfaces:**
- Consumes: `MonthlySalesPoint[]` (`{ month: string; label: string; total: number }`), `currency: string`, `currentTheme` / `currentBrand` (`frontend/src/utils/theme.ts`).
- Produces: `<SalesMonthlyChart :points="MonthlySalesPoint[]" :currency="string" />` menggunakan `chart.js` tree-shaken (`Chart`, `BarController`, `BarElement`, `CategoryScale`, `LinearScale`, `Tooltip`), membaca warna lewat `getComputedStyle(el).getPropertyValue(...)` dari CSS tokens (`--accent`, `--accent-soft`, `--line`, `--muted`, `--fg`, `--surface`).

- [ ] **Step 1: Write failing static contract test for `SalesMonthlyChart.vue`**

Di `aios_v1/tests/test_sales_command_center_frontend.py`, tambahkan:
- `test_chart_js_installed_and_tree_shaken_without_hardcoded_colors`: assert `"chart.js"` ada di `frontend/package.json` dependencies, `SalesMonthlyChart.vue` mengimpor dari `'chart.js'` (`Chart.register(...)`, bukan `chart.js/auto`), memakai `getComputedStyle` untuk membaca token CSS, memakai `MutationObserver` atau watch pada `data-theme`/`data-brand` untuk re-render warna, tidak memiliki `#hex` atau `rgb(`/`rgba(`, dan `chart.destroy()` dipanggil di `onUnmounted`.

- [ ] **Step 2: Run static test to verify it fails**

Run: `cd /home/samue/mybench-v16/apps/aios_v1 && pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Install `chart.js` and implement `SalesMonthlyChart.vue`**

- Install dependency aman & terpin: `cd /home/samue/mybench-v16/apps/aios_v1/frontend && npm install chart.js`.
- Buat `frontend/src/components/domain/SalesMonthlyChart.vue`:
  - Render `<canvas ref="canvasEl" />` di dalam container ber-tinggi token `--chart-h` (`tokens.css`).
  - Helper `readChartPalette()` membaca `--accent`, `--accent-soft`, `--line`, `--muted`, `--fg`, `--surface` via `getComputedStyle(document.documentElement)`.
  - Observasi perubahan atribut `data-theme` dan `data-brand` pada `document.documentElement` (lewat `MutationObserver` + cleanup di `onUnmounted`) serta `props.points` untuk memperbarui warna/data Chart.js tanpa recreate berlebih.
  - Format tooltip & tick sumbu Y memakai `formatCurrency(..., props.currency)`.

- [ ] **Step 4: Run static tests & frontend build**

Run: `cd /home/samue/mybench-v16/apps/aios_v1 && pytest -q aios_v1/tests/test_sales_command_center_frontend.py aios_v1/tests/test_frontend_no_hardcode.py && cd frontend && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/package.json frontend/package-lock.json frontend/src/components/domain/SalesMonthlyChart.vue frontend/src/styles/tokens.css frontend/src/styles/base.css aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "feat(frontend): add theme-aware SalesMonthlyChart using tree-shaken chart.js"
```

---

### Task 6: Frontend Jendela Rincian Dokumen `DocumentDetailWindow.vue` & Integrasi `WindowHost.vue`

**Files:**
- Create: `frontend/src/components/windows/DocumentDetailWindow.vue`
- Modify: `frontend/src/components/shell/WindowHost.vue:8-18`, `:70-91`
- Modify: `frontend/src/styles/base.css`
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`, `aios_v1/tests/test_frontend_no_hardcode.py`

**Interfaces:**
- Consumes: `useModulesStore().documentFor(moduleKey, docName)`, `refreshDocument(moduleKey, docName)`, `useBranchesStore()`, `useChatStore()`, `useUiStore()`.
- Produces: `<DocumentDetailWindow :module-key="string" :doc-name="string" />` terpasang di `WindowHost.vue` untuk `w.id.startsWith('doc:')` (`doc:<moduleKey>:<docName>`).

- [ ] **Step 1: Write failing static contract test for `DocumentDetailWindow.vue` and `WindowHost.vue`**

Di `aios_v1/tests/test_sales_command_center_frontend.py`, tambahkan:
- `test_document_detail_window_mounted_in_window_host_and_has_ask_agent_only`: assert `WindowHost.vue` me-render `<DocumentDetailWindow` untuk `w.id.startsWith('doc:')`, `DocumentDetailWindow.vue` menampilkan header fields + tabel `items` read-only + tombol *"Tanya agent"* (menggunakan `chat.send` / `ui.openAgent()`, tidak pernah memanggil pembuatan draft langsung), dan lulus `test_frontend_no_hardcode.py` (nol warna literal).

- [ ] **Step 2: Run static test to verify it fails**

Run: `cd /home/samue/mybench-v16/apps/aios_v1 && pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Implement `DocumentDetailWindow.vue` and mount it in `WindowHost.vue`**

- Buat `frontend/src/components/windows/DocumentDetailWindow.vue`: tampilkan loading, `ErrorState` + tombol Retry, header ringkasan `fields`, tabel `items` (jika ada), tombol *"Buka di daftar modul"* (`modules.openModule(moduleKey, { filters: { name: docName } })`), dan tombol *"Tanya agent"* yang membuka panel agent cabang terkait dengan prompt aman *"Tolong jelaskan status dan tindak lanjut untuk dokumen <docName>."*.
- Mount di `WindowHost.vue` dengan parsing aman `doc:<moduleKey>:<docName>` (`indexOf(':', 4)`).
- Tambah CSS di `frontend/src/styles/base.css` memakai token `--space-*`, `--radius-*`, `--fs-*`, `--surface*`, `--line`, `--fg`, `--muted`.

- [ ] **Step 4: Run static tests & frontend build**

Run: `cd /home/samue/mybench-v16/apps/aios_v1 && pytest -q aios_v1/tests/test_sales_command_center_frontend.py aios_v1/tests/test_frontend_no_hardcode.py && cd frontend && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/windows/DocumentDetailWindow.vue frontend/src/components/shell/WindowHost.vue frontend/src/styles/base.css aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "feat(frontend): add read-only DocumentDetailWindow in WindowHost"
```

---

### Task 7: Frontend `DomainCommandSection.vue` & Pengayaan `DomainWindow.vue` (Kartu Klik, Grafik, Briefing, Daftar Tindakan, Responsif)

**Files:**
- Create: `frontend/src/components/domain/DomainCommandSection.vue`
- Modify: `frontend/src/components/domain/DomainWindow.vue:1-166`
- Modify: `frontend/src/styles/base.css:2655-2850`
- Test: `aios_v1/tests/test_sales_command_center_frontend.py`, `aios_v1/tests/test_frontend_no_hardcode.py`

**Interfaces:**
- Consumes: `useModulesStore()` (`domainDataFor`, `salesCommandCenter`, `refreshSalesCommandCenter`, `openModule`, `openDocument`), `useChatStore().clearProactiveUnread()`.
- Produces:
  - `DomainWindow.vue` menampilkan:
    1. 6 kartu KPI sebagai tombol interaktif (dengan `delta_percent` badge & ringkasan 3-status konversi penawaran bila `card.breakdown` tersedia), klik memanggil `modules.openModule(card.action.module, { filters: { preset: card.action.preset } })`.
    2. `<DomainCommandSection>` (ketika domain memiliki command center dari server / bukan nama domain literal di `<template>` `DomainWindow.vue`!): grid responsif 2 kolom di desktop lebar, 1 kolom di layar sempit — memuat `<SalesMonthlyChart>` + Briefing Agent deterministik + Daftar Tindakan Harian yang dapat diklik (`target.kind === 'document'` -> `modules.openDocument(...)`; `target.kind === 'module_filter'` -> `modules.openModule(...)`).
    3. Shortcuts modul & ajakan Tanya Agent seperti sebelumnya.
    4. Tombol Refresh memperbarui `refreshDomain` sekaligus `refreshSalesCommandCenter(true)`, dan `onMounted` membersihkan badge unread (`clearProactiveUnread()`).

- [ ] **Step 1: Write failing static contract test for `DomainCommandSection.vue` and `DomainWindow.vue`**

Di `aios_v1/tests/test_sales_command_center_frontend.py`, tambahkan:
- `test_domain_window_and_command_section_wire_clicks_briefing_chart_and_keep_template_domain_agnostic`: assert `DomainWindow.vue` menggunakan `<DomainCommandSection`, kartu memakai elemen `<button>` dengan handler klik, memanggil `clearProactiveUnread()`, `test_no_literal_domain_names_in_domain_window_and_start_menu_templates` tetap hijau (tidak ada kata literal `'Sales'`/`'sales'` di `<template>` `DomainWindow.vue`), dan `DomainCommandSection.vue` menangani kedua jenis `target.kind` (`'document'` dan `'module_filter'`).

- [ ] **Step 2: Run static test to verify it fails**

Run: `cd /home/samue/mybench-v16/apps/aios_v1 && pytest -q aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Implement `DomainCommandSection.vue`, enrich `DomainWindow.vue`, and add responsive 2-column / 1-column CSS**

- Buat `frontend/src/components/domain/DomainCommandSection.vue`: memuat grafik bulanan (`<SalesMonthlyChart>`), kartu briefing deterministik (headline, highlights, ringkasan per detektor, catatan tidak ada draf otomatis), dan daftar tindakan prioritas (`daily` / `analytic`) dengan badge `[DEMO]` bila `item.is_demo`, nominal formatted, timing, dan klik baris ke `openDocument` / `openModule`.
- Perbarui `frontend/src/components/domain/DomainWindow.vue`:
  - Perhatikan aturan ketat `test_frontend_no_hardcode.py:213`: **dilarang** menulis nama bidang literal (`sales`, `Sales`, dll.) di dalam `<template>` `DomainWindow.vue`. Tentukan kemunculan Command Center lewat properti/state server atau `hasCommandCenter` di `<script setup>` (mis. field/flag dari backend atau helper di store).
  - Kartu yang punya `card.action` dirender sebagai `<button type="button" class="domain-card is-clickable" @click="onCardClick(card)">`.
  - Tampilkan `%` untuk `card.format === 'percent'`, badge naik/turun untuk `card.delta_percent`, dan sub-baris ringkas 3 status (`Penuh`, `Sebagian`, `Tidak konversi`, `Menunggu`) bila `card.breakdown` ada.
  - Pastikan ketika `error` muncul dan `entry` sudah dibersihkan di store, konten lama tidak tampil.
- Perbarui `frontend/src/styles/base.css` memakai grid responsif `.domain-command-grid` (2 kolom pada lebar window lega, `@container` / media query 1 kolom di narrow).

- [ ] **Step 4: Run static tests & frontend build**

Run: `cd /home/samue/mybench-v16/apps/aios_v1 && pytest -q aios_v1/tests/test_sales_command_center_frontend.py aios_v1/tests/test_frontend_no_hardcode.py && cd frontend && npm run build`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/domain/DomainCommandSection.vue frontend/src/components/domain/DomainWindow.vue frontend/src/styles/base.css aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "feat(frontend): enrich DomainWindow with Sales Command Center chart, briefing, and actions"
```

---

### Task 8: Penyerapan `Insight Proaktif` ke Command Center & Penyesuaian Pet Fino

**Files:**
- Delete: `frontend/src/components/windows/InsightsWindow.vue`
- Delete: `frontend/src/composables/insightsFilter.ts`
- Modify: `frontend/src/components/shell/WindowHost.vue:13`, `:76`
- Modify: `frontend/src/views/DesktopView.vue:11`, `:48-55`, `:81-83`, `:114-129`
- Modify: `frontend/src/stores/chat.ts:40`, `:47`, `:661-668`
- Modify: `frontend/src/components/base/FinoPet.vue:152-183`
- Modify: `aios_v1/lib/sales_proactive.py:488-511`
- Modify Test: `aios_v1/tests/test_pet_fino.py:90-94`
- Modify Test: `aios_v1/tests/test_pet_fino_v2.py`
- Modify Test: `aios_v1/tests/test_sales_proactive_tahap3.py:418-499`

**Interfaces:**
- Consumes: `useModulesStore().openDomain('sales')`, `useChatStore().clearProactiveUnread()`.
- Produces:
  - Tidak ada lagi ikon desktop `Insight Proaktif` dan file `InsightsWindow.vue` / `insightsFilter.ts`.
  - Query `/?insights=1` di `DesktopView.vue` dan SSE `open_window("insights")` di `stores/chat.ts` otomatis membuka beranda bidang `sales` (`modules.openDomain('sales')`, tetap tergerbang aktivasi cabang Sales) + memanggil `clearProactiveUnread()`.
  - `FinoPet.vue` (`resolveWindowAnchor`) menjaga posisi docking pada title bar jendela berukuran lebar (`980×640`) dan attention berhenti saat beranda Sales dibuka (bukan `InsightsWindow`).
  - Copy overflow di `sales_proactive.py:510` mengarahkan pengguna ke beranda `Sales` di Desk.

- [ ] **Step 1: Update/write tests for Insight absorption and Fino docking + attention behavior**

- Di `aios_v1/tests/test_pet_fino.py:90-93`: ubah `test_insights_window_clears_proactive_unread` menjadi `test_domain_window_clears_proactive_unread` yang memverifikasi `DomainWindow.vue` memanggil `clearProactiveUnread` dan `InsightsWindow.vue` sudah tidak ada.
- Di `aios_v1/tests/test_pet_fino_v2.py`: tambahkan test static contract `test_pet_docked_title_handles_wide_window_without_overlapping_controls` yang memastikan `FinoPet.vue` `resolveWindowAnchor` selalu menjepit posisi di kiri jendela atau aman terhadap `ctrlsW` ketika jendela lebar (`980px`) berada di tepi kanan/kiri layar.
- Di `aios_v1/tests/test_sales_proactive_tahap3.py:418-499`: sesuaikan assertion `test_summary_caps_at_top_10_with_overflow_directing_to_app` agar mencocokkan arahan ke beranda `"Sales"` di Desk (tanpa URL).
- Di `aios_v1/tests/test_sales_command_center_frontend.py`: tambahkan `test_insight_proaktif_absorbed_into_sales_domain` (verifikasi `DesktopView.vue` tidak punya ikon `id: 'insights'`, `WindowHost.vue` tidak mengimpor `InsightsWindow`, dan `chat.ts` `onOpenWindow` mengarahkan `'insights'` ke `openDomain('sales')`).

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd /home/samue/mybench-v16/apps/aios_v1 && pytest -q aios_v1/tests/test_pet_fino.py aios_v1/tests/test_pet_fino_v2.py aios_v1/tests/test_sales_command_center_frontend.py`
Expected: FAIL.

- [ ] **Step 3: Absorb `Insight Proaktif`, adjust `FinoPet.vue`, and update overflow summary text**

- Hapus `frontend/src/components/windows/InsightsWindow.vue` dan `frontend/src/composables/insightsFilter.ts`.
- Perbarui `WindowHost.vue`, `DesktopView.vue`, dan `stores/chat.ts`:
  - `DesktopView.vue`: hapus ikon `insights` dari `desktopIcons`; `openInsightsFromQuery` memanggil `if (salesProactiveActive.value) void modules.openDomain('sales')` lalu membersihkan query URL.
  - `stores/chat.ts`: `onOpenWindow('insights')` memanggil `useModulesStore().openDomain('sales')`.
- Perbarui `FinoPet.vue` (`resolveWindowAnchor`): pastikan saat `winLeft < effW + metrics.gap` (yang lebih sering terjadi ketika jendela selebar `980px` dibuka di tengah layar 1280px atau saat maximize) dan Fino jatuh ke dalam header window, posisinya tetap berada di sisi kanan sebelum `.win-ctrls` dan `y` sejajar tengah `.win-title` tanpa menutupi teks `.win-name`.
- Perbarui `aios_v1/lib/sales_proactive.py:510` menjadi mengarahkan ke beranda `Sales` di Desk (bukan aplikasi `Insight Proaktif`).

- [ ] **Step 4: Run backend & static tests + frontend build**

Run: `cd /home/samue/mybench-v16/apps/aios_v1 && pytest -q aios_v1/tests/test_pet_fino.py aios_v1/tests/test_pet_fino_v2.py aios_v1/tests/test_sales_command_center_frontend.py aios_v1/tests/test_frontend_no_hardcode.py && cd frontend && npm run build && cd /home/samue/mybench-v16 && bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_sales_proactive_tahap3`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git rm frontend/src/components/windows/InsightsWindow.vue frontend/src/composables/insightsFilter.ts
git add frontend/src/components/shell/WindowHost.vue frontend/src/views/DesktopView.vue frontend/src/stores/chat.ts frontend/src/components/base/FinoPet.vue aios_v1/lib/sales_proactive.py aios_v1/tests/test_pet_fino.py aios_v1/tests/test_pet_fino_v2.py aios_v1/tests/test_sales_proactive_tahap3.py aios_v1/tests/test_sales_command_center_frontend.py
git commit -m "feat(desk): absorb Insight Proaktif into Sales Command Center and align Pet Fino"
```

---

### Task 9: Data DEMO Bertanggal Relatif, Regresi Penuh, & Checklist Uji Manual Ten

**Files:**
- Modify: `aios_v1/setup_poc/seed_sales_proactive_demo.py`
- Test: `aios_v1/tests/test_sales_command_center.py`

**Interfaces:**
- Consumes: `aios_v1.setup_poc.seed_sales_proactive_demo`
- Produces: `seed_command_center_demo(company: str | None = None, today: date | None = None) -> dict` dan `cleanup_command_center_demo() -> dict` (seluruh dokumen memakai prefix/label `DEMO`, tanggal relatif terhadap `today`, dapat dibersihkan tuntas tanpa menyentuh data asli klien).

- [ ] **Step 1: Write failing test for relative-date DEMO seed & cleanup**

Di `aios_v1/tests/test_sales_command_center.py`, tambahkan `TestCommandCenterDemoSeed`:
- `test_demo_seed_creates_relative_dated_data_for_6_cards_and_cleanup_removes_all`: panggil `seed_command_center_demo(today=...)`, verifikasi 6 kartu Sales + `monthly_sales` + tindakan harian terisi data berlabel `DEMO`, lalu panggil `cleanup_command_center_demo()` dan pastikan semua dokumen DEMO terhapus tanpa menyisakan sampah (di dalam `IntegrationTestCase` rollback-safe).

- [ ] **Step 2: Run test to verify it fails**

Run: `cd /home/samue/mybench-v16 && bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_sales_command_center`
Expected: FAIL.

- [ ] **Step 3: Implement `seed_command_center_demo` and `cleanup_command_center_demo`**

Di `aios_v1/setup_poc/seed_sales_proactive_demo.py`: buat fungsi seed (dalam `in_test` atau manual trigger admin) yang membuat data berlabel `DEMO` pada bulan berjalan, bulan lalu, beberapa bulan dalam 12 bulan terakhir, `Quotation` 90 hari (Ordered, Partially Ordered, Lost, dan Open aktif), `Sales Order` pending kirim, `Delivery Note` pending tagih, serta `Sales Invoice` unpaid, lengkap dengan fungsi pembersihan idempoten berdasarkan penanda `DEMO`.

- [ ] **Step 4: Run full verification suite (Backend + Static + Flow Utama + Ruff + Frontend Build)**

Run:
```bash
cd /home/samue/mybench-v16 && \
bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_sales_command_center && \
bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_desktop_domains && \
bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_desktop_modules && \
bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_branch_activation && \
bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_branch_gating && \
bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_ai_manager_tools && \
bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_sales_proactive && \
bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_sales_proactive_tahap2 && \
bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_sales_proactive_tahap3 && \
bench --site aios-v16.localhost run-tests --app aios_v1 --module aios_v1.tests.test_flow_utama_contract && \
cd /home/samue/mybench-v16/apps/aios_v1 && \
pytest -q && \
ruff check . && \
cd frontend && \
npm run typecheck && npm run build
```
Expected: seluruh suite PASS tanpa error atau warning lint/typecheck.

- [ ] **Step 5: Commit**

```bash
git add aios_v1/setup_poc/seed_sales_proactive_demo.py aios_v1/tests/test_sales_command_center.py
git commit -m "test(sales): add relative-date DEMO seed helper and verify Sales Command Center"
```

---

## Definition of Done

1. Seluruh 9 tugas selesai dengan commit lokal bersih di branch `feat/plugin-mcp-manager` (tanpa push, tanpa migrate, tanpa `aios-client1.localhost` Sales diaktifkan).
2. Seluruh test suite backend di `aios-v16.localhost`, static tests (`pytest -q`), `ruff check .`, `npm run typecheck`, `npm run build`, dan `test_flow_utama_contract.py` hijau **setelah edit terakhir**.
3. Di Finto Desk, membuka bidang **Sales** menampilkan 6 kartu KPI hidup yang bisa diklik ke daftar modul ter-preset, grafik penjualan 12 bulan (`chart.js` mengikuti tema Light/Dark dan brand Finto/Ekasa), briefing deterministik (0 token LLM), dan daftar tindakan harian yang membuka `DocumentDetailWindow` (atau filter modul yang valid untuk composite key).
4. Ikon `Insight Proaktif` tidak lagi terpisah di desktop, `/?insights=1` & `open_window("insights")` membuka beranda Sales, dan Pet Fino menempel rapi di title bar jendela Command Center serta membersihkan attention saat beranda Sales dibuka.
5. Saat cabang Sales dimatikan di `AIOS Branch Activation`, ikon/akses API/cache Command Center dan dokumen ditolak bersih serta stale UI dibersihkan.
6. Verifikasi manual live oleh Ten pada site aktif (tampilan 2 kolom/1 kolom, Light/Dark, Finto/Ekasa, klik kartu & baris, docking Fino, dan pembersihan data DEMO) lulus.

## Yang Tidak Masuk Rencana

- Beranda Command Center untuk bidang selain Sales (`Finance`, `Accounting`, `Purchasing`).
- Kartu performa `Sales Partner` dan `Territory`.
- Perluasan `ERP_CLIENT_DOCTYPES` atau pembuatan DocType baru.
- Pembuatan `Pending Action Draft` otomatis oleh agent atau pemanggilan LLM untuk menyusun briefing.
- Perubahan tab pengaturan jadwal detektor `Insight Proaktif` di `SettingsWindow.vue` (K9).
- `bench migrate` dan `git push`.
