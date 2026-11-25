# Desain Unifikasi Pola Tampilan Finto Desk

Tanggal: 24 Nov 2026 (diperbarui 25 Nov 2026 untuk Ronde 2, Ronde 3, Ronde 4, Ronde 5 & 6, serta Ronde 7)
Status: Ronde 1 selesai (`d0af07e`); Ronde 2 selesai (`3ecf841`–`e284a77`); Ronde 3 selesai (`7eb257d`–`52d9c52`); Ronde 4 selesai (`48d308a`–`296648f`, beserta pembaruan tes backend `test_desktop_modules.py`); Ronde 5 & 6 selesai (`5475387`–`cf28647`); Ronde 7 selesai (`1718489`–`7c43621`, bersama perbaikan audit hardcode `a315449`–`c100e08`).

## Latar

Finto Desk tumbuh window demi window, dan tiap window membawa gayanya sendiri. Akibatnya judul, kotak field, tabel, pagination, dan spacing tidak konsisten — enam temuan Ten 24 Nov 17:58 semuanya gejala dari satu penyakit yang sama. Tiga ronde perbaikan hari ini membuktikan: memperbaiki gejala satu-satu tidak menghentikan munculnya ketidakkonsistenan baru. Ronde berikut hampir pasti menemukan lagi yang beda.

Tujuan desain ini: satu pola bersama untuk elemen yang berulang, lalu semua window mengikuti pola itu.

## Goals

- Satu pola bersama untuk: judul seksi, baris daftar (teks + badge), kotak field rincian, tabel, pagination, dan spacing antar-kartu.
- Semua window dan komponen domain/module memakai pola yang sama.
- Tidak ada gaya one-off baru: pola untuk elemen berulang hanya boleh masuk lewat base.css (shared), bukan style scoped per-window.
- Perilaku dan isi tidak berubah (hanya tampilan); keputusan Ten yang sudah dikunci (D1, D5, angka 5 dan 20, format pagination, Tdk konv., breakdown satu baris, chips 2 kolom) tetap berlaku.
- Verifikasi visual di data nyata site client.

## Non-goals dan anti-goals

- Bukan redesign total; bukan ganti tema atau brand.
- Bukan menambah fitur baru.
- Anti-goal: menambah pola ketiga di samping pola yang sudah ada. Unifikasi berarti mengurangi jumlah pola, bukan menambah. Misalnya pola doc- dan ac- harus menjadi satu, bukan ditambah pola baru.
- Anti-goal: mengubah perilaku klik, filter, pagination, atau persetujuan.

## Constraints

- Implementasi pakai native, bukan subagent-driven (Ten, 24 Nov 12:44).
- Tanpa push, merge, atau migrate tanpa perintah Ten; commit lokal dengan daftar file eksplisit.
- Tanpa warna hardcode (docs/08); pakai token yang sudah ada.
- Finto OS tidak pernah memakai redirect link ke halaman lain.
- Verifikasi visual di data nyata site client (hanya lihat, tanpa ubah data).

## Pendekatan yang dipertimbangkan

- Cara A: perbaiki enam temuan satu-satu (draf konsistensi 10 tugas yang sudah ditulis). Cepat, tapi pola yang berbeda tetap hidup berdampingan, jadi ronde berikut hampir pasti menemukan ketidakkonsistenan baru. Ditolak Ten 24 Nov 18:04.
- Cara B (dipilih Ten, 24 Nov 18:04): unifikasi dulu — definisikan satu pola bersama per elemen, lalu ubah semua window mengikutinya. Lebih lama, tapi menghentikan whack-a-mole karena tidak ada lagi dua pola yang bersaing.
- Cara yang tidak dipilih: redesign total tema. Di luar kebutuhan, terlalu besar, dan mengubah brand yang sudah Ten kunci.

## Keadaan sekarang (riset Muse, 24 Nov 18:04, read-only)

- 8 window: About, ApprovalCard, Artifact, ChannelFlags, DocumentDetail, Files, PendingDrafts, Settings.
- 13 file membawa style scoped sendiri: ModuleWindow, Taskbar, StartMenu, AgentStep, FinoPet, FintoSelect, PaginationBar, ChannelFlagsWindow, SettingsWindow, ApprovalCardWindow, ArtifactWindow, FilesWindow, PendingDraftsWindow. Inilah akar masalahnya: gaya tinggal di 13 tempat, bukan satu tempat bersama.
- Judul seksi memakai tiga pola: h3.sec (Shortcuts, DomainWindow.vue:302), h5.domain-cmd-title + ikon (DomainCommandSection.vue:181, 192, 236), h3.ac-section-title (ApprovalCardWindow.vue:574, 584).
- Kotak field memakai dua pola: doc-field (DocumentDetailWindow) vs ac-dl (ApprovalCardWindow).
- Tabel memakai empat pola: doc-table, ac-table, pd-table, dan mod-table (tabel daftar modul, ModuleWindow.vue:285). Koreksi 24 Nov 18:47: desain awal bilang tiga, ternyata ada empat. Koreksi 24 Nov 18:50: doc-table dan mod-table ternyata nyaris identik (font, padding, header, dan alignment sama persis; bedanya cuma mod-table punya hover baris dan ukuran wrapper yang sedikit beda) — jadi secara tampilan pola tabel sebenarnya dua: doc/mod/pd vs ac-table.
- Pagination sudah satu komponen bersama (PaginationBar, dipakai ModuleWindow:318, DomainCommandSection:340, ChannelFlagsWindow:223), tapi gayanya tinggal di scoped-nya sendiri, termasuk border dashed (PaginationBar.vue:64).
- Baris tindakan memakai tiga ukuran font dalam satu baris (badge fs-10, customer fs-12-5, ref fs-11) sementara tombol Shortcuts mewarisi ukuran dasar yang lebih besar.
- Rincian Sales Order menampilkan ID Customer dan Customer dengan nilai yang sama (desktop_modules.py:908-909) serta No. PO Customer yang kosong.
- Tinjauan manual Ronde 1 & audit menyeluruh (25 Nov 2026) menemukan sisa ketidakkonsistenan: daftar item `ApprovalCardWindow` tidak dipaginasi sehingga tombol aksi terdorong jauh ke bawah; 4 kelas tombol muat ulang terpisah + ikon `history` untuk reload; 1 `<select>` native tersisa (Persona di `SettingsWindow`); pratinjau `xlsx` di `ArtifactWindow` tanpa `<thead>`; input chat `.ap-ctx`/`.ap-input`/`.ap-foot` belum sejajar `780px` dengan kolom pesan; 3× `.meta-grid` di `SettingsWindow` + `.ac-meta` di `ApprovalCardWindow` belum memakai `.doc-fields`/`.doc-field`; state kosong/memuat/error tersebar di 10 komponen (sebagian polos, sebagian dashed, plus `.pd-retry` one-off); `FilesWindow` memakai CSS grid sendiri bukan `.doc-table`; serta judul seksi shell `StartMenu` (`h4`) dan `SearchFlyout` (`h5`) belum memakai `<h3 class="sec">`.

## Pola bersama yang diusulkan (Muse; Ten kunci saat menyetujui desain ini)

1. Judul seksi: satu pola, yaitu pola Shortcuts (`h3.sec`), tanpa ikon. Semua judul seksi di semua window dan komponen shell (`StartMenu`, `SearchFlyout`) memakai pola ini.
2. Baris daftar: satu ukuran font untuk teks baris (sama dengan teks tombol Shortcuts); badge, nama, dan nomor dokumen sejajar pada satu baseline.
3. Kotak field: satu pola, yaitu pola `doc-field` dari DocumentDetailWindow. Pola `ac-dl`, `.meta-grid` (`SettingsWindow`), dan `.ac-meta` (`ApprovalCardWindow`) dihapus dan diganti `.doc-fields` + `.doc-field`.
4. Tabel: satu pola, yaitu pola `doc-table` (+ `.doc-table-wrap`) dari DocumentDetailWindow. Pola `ac-table`, `pd-table`, `mod-table`, dan daftar berkas `FilesWindow` diselaraskan ke pola ini, termasuk `<thead>` seragam untuk pratinjau `csv` dan `xlsx` di `ArtifactWindow` serta paginasi 5 item/halaman via `PaginationBar` pada tabel item usulan `ApprovalCardWindow` (keputusan Ten, 25 Nov 2026). Hover baris dipertahankan (dari `mod-table`, keputusan Ten 18:52).
5. Pagination: tetap satu komponen `PaginationBar`; hapus border dashed; gaya pagination pindah ke `base.css` agar tidak terpisah dari pola bersama.
6. Spacing: semua gap dan padding antar-kartu dan antar-seksi memakai token spacing yang sama (diukur dari DomainWindow dan ModuleWindow sebagai acuan); style scoped per-window tidak boleh mendefinisikan ulang spacing.
7. Aturan awet & mekanisme pencegahan:
   - Gaya baru untuk elemen berulang hanya boleh masuk lewat `base.css` (atau komponen dasar bersama); style scoped hanya untuk hal yang benar-benar unik di window itu dan tidak dipakai window lain (*Rule of Two*: elemen yang muncul di >= 2 komponen wajib memakai komponen/kelas bersama).
   - Kamus Pola UI menjadi acuan wajib sebelum membuat kelas/komponen baru: judul seksi (`<h3 class="sec">`), field rincian (`.doc-fields > .doc-field`), tabel (`.doc-table-wrap > table.doc-table`), pagination (`<PaginationBar />`, default tabel modul **20 baris per halaman** di backend `DEFAULT_PAGE_SIZE = 20` dan frontend, daftar penuh Command Center tetap 20 per halaman, dan item draf persetujuan aksi tetap 5 per halaman), dropdown (`<FintoSelect />` dengan trigger `32px` `--radius-6` selaras field input, mode single-select untuk `SettingsWindow`, serta mode opsional `multi` checkbox `.finto-select-box` khusus filter `Status` modul dengan ringkasan jujur `emptyLabel` / label tunggal / `<opsi pertama> +N`), rentang tanggal (`<FintoDateRange />` pembungkus `@vuepic/vue-datepicker` v14 tanpa `auto-apply`, `:range="{ partialRange: true }"` untuk 1 hari atau rentang, baris aksi `Pilih` & `Batal`, 4 preset ringkas `Hari ini`, `7 hari`, `Bulan ini`, `Bulan lalu` di dalam kalender, input manual `DD/MM/YYYY` `32px` dengan lebar `>= 225px`, chrome kalender bergaya Finto via `.dp--menu`/`.dp--cell-inner`/`.dp--range-between`/`.dp--today`/`.dp--inner-nav`/`.dp--action-row`/`.dp--preset-dates`, token tema `--dp-*` & `--accent-ink` di semua tema terang/gelap, tanpa `x` ganda, dan Teleport ke `body`), tombol muat ulang (`.desk-refresh` / `.desk-refresh.is-icon` dengan ikon `refresh`), tombol reset filter (`.mod-filter-reset` ikon `x`), state kosong/memuat (`.desk-state`, `border: 1px dashed var(--line)`), banner error (`.desk-error` + `<ErrorState />` default `btn ghost`), toggle geser 3 posisi tema (`.theme-tri-toggle` di tab `Desain`), tata letak kuota ringkas (terpakai/limit + countdown di bawahnya tanpa Sisa/kartu Reset/jam pukul), label chip detektor 1 baris (`Pengiriman SO`, `Surat Jalan`), serta lebar kolom chat (`.ap-thread-inner`, `.ap-prompts`, `.ap-input`, `.ap-foot` sejajar `max-width: 780px; margin-inline: auto`).
   - Penjaga otomatis permanen di `aios_v1/tests/test_sales_command_center_frontend.py` (`TestUnifikasiRonde2Guards`, `TestUnifikasiRonde3Guards`, `TestUnifikasiRonde4Guards`, `TestUnifikasiRonde5_6Guards`, `TestHardcodeAuditFrontendGuards`, & `TestUnifikasiRonde7Guards`) serta `aios_v1/tests/test_hardcode_audit_guards.py`: melarang `<select>` native & `<input type="date">` native di komponen, mewajibkan setiap `<table>` memakai `doc-table`, melarang kelas scoped bersaing (`*-table`, `*-dl`, `*-refresh`, `*-empty`, `*-error`, `*-section-title`) di luar pengecualian yang disetujui (`.tg-error`, `.persona-error`, `.is-error`), menjaga `.ap-prompts` sejajar 780px, menjaga filter ringkas + debounce `400 ms` + opsi status dinamis `frappe.get_meta` + pencarian `or_filters` (`q`), menjaga singkatan label chip di registry & mock, menjaga toggle tema 3 posisi di tab `Desain` + kartu kuota ringkas di tab `Umum`, menjaga keunikan ikon nav `SettingsWindow` (`sliders`, `paw`, `sparkle`), menjaga trigger `FintoSelect` memakai `--radius-6`, menjaga token `--accent-ink` terdefinisi di 6 blok tema `tokens.css`, menjaga chrome kalender Finto (`.dp--*`) dan lebar field `FintoDateRange`, menjaga `FintoDateRange` memakai baris aksi `Pilih`/`Batal` (`partialRange: true`) + 4 preset ringkas + ketik manual `DD/MM/YYYY`, menjaga filter `Status` memakai `FintoSelect` `multi` checkbox sementara `SettingsWindow` tetap single-select, menjaga nilai hilang tampil sebagai kosong/`—` bukan `0`, serta menjaga default paginasi tabel modul `20` (bukan `25`) di backend dan frontend.
8. Keputusan Ten yang sudah ada tetap berlaku di dalam unifikasi ini:
   - Tombol Lihat semua tindakan dan Kembali ke ringkasan menjadi ikon saja (Ten, 17:58); label breakdown "Tdk konv." (Ten, 17:46); breakdown satu baris; chips detector grid 2 kolom.
   - Keputusan Ronde 2 (Ten, 25 Nov 2026): item draf persetujuan aksi dipaginasi 5 per halaman; `.desk-state` memakai `border: 1px dashed var(--line)`; judul shell `StartMenu` & `SearchFlyout` memakai `<h3 class="sec">`; `.ap-input` & `.ap-foot` dibatasi `max-width: 780px` dan ditengahkan; tombol retry di banner error `ChannelFlagsWindow` dan `PendingDraftsWindow` memakai default `btn ghost` dari `ErrorState` (`.cf-btn` dan `.pd-retry` dihapus, sementara `.settings-retry-btn` di `SettingsWindow` dipertahankan); `.ac-note` pada `ApprovalCardWindow` hanya diganti untuk state memuat/error, sedangkan `.ac-note` untuk alasan penolakan, kedaluwarsa, dan pesan fallback tetap dipertahankan.
   - Keputusan Ronde 3 (Ten, 25 Nov 2026, termasuk `U1`–`U6`): pill saran `.ap-prompts` sejajar `780px` rata tengah; filter modul ringkas memakai `<FintoDateRange>` (`@vuepic/vue-datepicker`, input manual + kalender bertema, mengirim `date_from`/`date_to`), `status` memakai `<FintoSelect>` dinamis dari `frappe.get_meta` (menyaring `Draft`/`Cancelled` saat `docstatus=1`), pencarian gabungan `q` memakai ulang `search_fields` via `or_filters`, debounce `400 ms` untuk semua pencarian (`ModuleWindow` & `SearchFlyout`), tanpa tombol `Terapkan` & teks `Reset`, diganti tombol ikon `x`; chip detektor disingkat menjadi `Pengiriman SO` dan `Surat Jalan`; tema tampilan pindah ke tab `Desain` sebagai toggle geser 3 posisi; kartu kuota site hanya terpakai/limit + countdown di bawahnya (tanpa `Sisa`, tanpa kartu Reset terpisah, tanpa jam `pukul`); ikon nav `Personalisasi` → `sliders`, `Pet Fino` → `paw`, `Insight Proaktif` → `sparkle`.
   - Keputusan Ronde 4 (Ten, 25 Nov 2026): trigger `FintoSelect` memakai `--radius-6` agar seragam dengan field filter lain; token `--accent-ink` didefinisikan di seluruh tema terang/gelap `tokens.css` agar teks aktif pada toggle tema/aksen terbaca jelas; chrome kalender `FintoDateRange` disesuaikan ke gaya visual Finto (`.dp--*` v14), format input manual `DD/MM/YYYY`, tinggi `32px` seragam, tanpa ikon `x` ganda, dan lebar field diperlebar (`>= 225px`) agar rentang tanggal terbaca penuh di ukuran default; tes backend `test_desktop_modules.py::test_name_filter_filters_exact_or_like_document_name` diperbarui mengunci kontrak baru (`q` & `search_fields`).
   - Keputusan Ronde 5 & 6 (Ten, 25 Nov 2026): `FintoDateRange` mematikan `auto-apply`, memakai `:range="{ partialRange: true }"` + baris aksi `Pilih`/`Batal` sehingga klik 1 tanggal + `Pilih` menghasilkan rentang 1 hari (`dateFrom === dateTo`) dan klik 2 tanggal + `Pilih` menghasilkan rentang hari/bulan, ditambah 4 preset ringkas (`Hari ini`, `7 hari`, `Bulan ini`, `Bulan lalu`) di dalam kalender tanpa menambah tinggi bar filter sambil mempertahankan ketik manual `DD/MM/YYYY`; `FintoSelect` mendapat mode opsional `multi` checkbox bergaya Finto khusus filter `Status` di `ModuleWindow` (4 pemakaian `SettingsWindow` tetap single-select tanpa perubahan) dengan ringkasan jujur (`Semua status` saat 0 dipilih, nama status saat 1 dipilih, `<status pertama urutan dropdown> +N` saat `>= 2` dipilih), mengembalikan string koma tergabung sehingga kartu preset seperti `Piutang outstanding` langsung mencentang kotak status belum lunas dan menampilkan ringkasan jujur.
   - Keputusan Ronde 7 (Ten, 25 Nov 2026): default paginasi tabel modul diseragamkan dari `25` menjadi **`20` baris per halaman** di backend (`DEFAULT_PAGE_SIZE = 20` di `aios_v1/api/desktop.py`) dan frontend (`modules.ts`, `ModuleWindow.vue`, `mock/modules.ts`), selaras dengan daftar penuh Command Center dan bawaan Frappe Desk; paginasi item draf persetujuan aksi tetap `5` per halaman dan format paginasi tetap seperti sekarang.

## Scope

- Masuk scope: 8 window di atas, ditambah `DomainWindow`, `DomainCommandSection`, `ModuleWindow`, `PaginationBar`, `FintoSelect`, `FintoDateRange`, `AppIcon`, `StartMenu`, `SearchFlyout`, panel chat `.ap-*` (`AgentPanel`), `DesktopView` (banner bootstrap), `base.css`, `desktop_modules.py`, `api/desktop.py`, dan `sales_proactive.py` (label detektor).
- Di luar scope: perubahan angka `5` & `20` Command Center; `D1`–`D6`; branch gating; perilaku klik/persetujuan; tombol retry kotak 32px `.settings-retry-btn` serta `.tg-error`/`.persona-error` di `SettingsWindow`; `voucher_type` & `account` tetap input teks dengan debounce & `q`; harga "—" pada item usulan draf adalah data, bukan layout.

## Yang diserahkan ke builder

- Cara teknis pemindahan tiap pola (urutan migrasi per window, cara menangani scoped style yang bentrok). Builder yang memutuskan, selama hasil akhirnya sesuai pola bersama di atas dan verifikasi visual di data client hijau.
- Ikon panah yang dipakai untuk tombol ikon (asal jelas artinya, lengkap dengan tooltip dan aria-label).

## Verifikasi

- Tes frontend statis yang terdampak + typecheck + build hijau.
- Verifikasi visual tiap window di data nyata site client (hanya lihat), screenshot sebagai bukti; laporkan dengan jujur bagian mana yang belum terverifikasi visual.
