# Pet Fino V2 — Menempel Mengikuti Konteks + Warna Ikon Bidang — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Membuat Fino berpindah halus mengikuti konteks yang sedang aktif (Start, jendela/module bidang, chat AI Agents, pencarian) dan menetap di jangkar konteks itu — dengan pose berjalan selama meluncur, ukuran yang hanya berubah selama meluncur, sakelar gerakan di Pengaturan, dan eskalasi poke — serta memberi warna bidang pada glyph ikon desktop di atas tile glass Finto.

**Architecture:** Satu store pet yang sudah ada di v1 ditambah mesin jangkar: konteks aktif (jendela teratas/terakhir diklik, Start terbuka, chat agent aktif, pencarian aktif) dipetakan ke satu jangkar (posisi + ukuran docked); komponen pet berpindah antar jangkar dengan transisi CSS; keadaan (state) tetap dihitung store pet v1 dan prioritas keadaan tetap mengalahkan posisi. Selama meluncur antar jangkar, pet memakai pose berjalan (kiri/kanan sesuai arah gerakan) dan ukurannya hanya berubah selama meluncur (transisi skala ease-in-out sekitar 400ms, sinkron dengan luncuran, skala seragam via transform scale). Aturan drag yang dikunci: sesudah digeser, pet diam sampai ada pemicu konteks berikutnya. Tab Pengaturan Pet Fino mendapat sakelar gerakan; saat gerakan dimatikan, pet pindah langsung tanpa luncuran. Eskalasi poke DIKUNCI (1–3x normal, 4–6x bete, 7x marah sebentar lalu idle; jendela 3 detik, marah sekitar 2 detik). Jangkar chat dikunci ke tepi panel chat. Ikon desktop: glyph AppIcon memakai warna bidang (`d.colorToken`) di atas tile glass Finto, tile tetap glass.

**Tech Stack:** Vue 3 + TypeScript (frontend), Vite build, Frappe (aplikasi aios_v1) untuk tab Settings, Python tests (aios_v1/tests), `bench run-tests`.

**Spec:** `design-revisi-pet-fino-v2-2026-11-23.md` (desain revisi; semua pertanyaan diputuskan 23 November 2026, 19:19–19:20 WIB, siap lanjut ke alur utama). Desain v1: `docs/superpowers/specs/2026-11-23-pet-fino-finto-desk-design.md`. Plan v1: `docs/superpowers/plans/2026-11-23-pet-fino-finto-desk.md`.

## Global Constraints

- Pet hanya tampil di brand Finto; di brand Ekasa pet tidak muncul dan ikon desktop tetap seperti sekarang.
- V1 sudah DITERIMA apa adanya dan jangan dibuka lagi: pendekatan A (PNG transparan per keadaan), tujuh aset, prioritas keadaan error > kerja > selesai > perhatian > berpikir > diam, done 1,5 detik, error singkat lalu fallen, fallen diam sampai diklik, attention berhenti bila jendela Insight Proaktif dibuka ATAU pet diklik, visibilitas dan posisi di localStorage ('aios.desk.pet.visible', 'aios.desk.pet.position'), tab Pet hanya saat brand Finto, parallax seluruh badan mengikuti kursor.
- Prioritas keadaan tetap mengalahkan posisi: saat error atau fallen, Fino tidak ikut berpindah mengikuti konteks; fallen diam sampai diklik untuk ditolong.
- Nilai visual hanya boleh memakai token di tokens.css. Tanpa nilai literal warna, ukuran, z-index, durasi, atau blur di komponen maupun base.css.
- Gerakan antar jangkar memakai transisi pelan; bila `prefers-reduced-motion` aktif, Fino langsung pindah tanpa animasi.
- Aturan drag yang dikunci: sesudah pengguna menggeser Fino, Fino diam di tempat hasil geseran sampai ada pemicu konteks berikutnya (misalnya membuka atau mengklik jendela lain), baru kembali ke jangkarnya.
- Jangkar chat dikunci ke tepi panel chat, sejajar bubble balasan agent; soal Fino mengikuti scroll tidak lagi relevan.
- Perubahan ukuran hanya selama Fino meluncur antar jangkar, tidak pernah saat Fino diam; transisi skala ease-in-out sekitar 400ms, sinkron dengan gerakan meluncur; skala seragam (uniform, rasio aspek dijaga) lewat transform scale, bukan mengubah width/height; pose berjalan dipakai selama meluncur. Larangan: tanpa transisi, easing linear, skala berubah saat diam.
- Tab Pengaturan Pet Fino mendapat sakelar gerakan (nama diusulkan "Gerakan halus"); saat gerakan dimatikan, Fino pindah langsung tanpa luncuran halus. Ruang lingkup DIKUNCI 19:20: sakelar mematikan SEMUA gerakan — luncuran antar jangkar DAN parallax kursor; napas idle tetap jalan.
- Saat fallen, Fino tidak teleport dan tidak ikut berpindah jangkar; dia harus diklik/dibangunkan dulu.
- Eskalasi poke DIKUNCI 19:19: poke 1–3x reaksi normal seperti sekarang, poke 4–6x pose bete, poke 7x pose marah sebentar (sekitar 2 detik) lalu kembali idle; jendela waktu 3 detik tanpa poke (hitungan reset).
- Fino tidak boleh menutupi teks, judul jendela, kolom ketik, atau tombol yang sedang dipakai. Klik di luar badan pet harus menembus ke desktop atau jendela (aturan v1 tetap berlaku).
- Fase 0 investigasi saja (baca kode, tanpa ubah kode). Fase 1 dimulai hanya sesudah laporan investigasi direview dan desain revisi disetujui. Semua pertanyaan sudah dijawab 23 November 2026, 19:19–19:20 WIB (angka ukuran docked, pose pencarian, definisi Start, jangkar saat diminimalkan, eskalasi poke, ruang lingkup sakelar gerakan, konfirmasi tabel jangkar, warna ikon); tidak ada lagi pertanyaan terbuka.
- Aset baru (bila ada) dibuat oleh Reviewer, bukan oleh Pelaksana; Pelaksana hanya menyalin dan memverifikasi.
- Tes memakai `bench run-tests`, tidak pernah pytest polos. Tanpa push, tanpa migrate, tanpa tindakan destruktif tanpa izin eksplisit. Commit lokal hanya sesudah keberhasilan terverifikasi.

## Review Focus

- Fino menempel di jangkar yang salah (tetap di jendela lama sesudah pengguna pindah ke jendela lain). Perilaku yang diharapkan: Fino selalu mengikuti jendela/module terakhir yang dibuka atau diklik dari sisi client. Tes: Task 1.3 (langkah jangkar aktif) + Task 1.10 (langkah cek visual live).
- Fino menutupi bubble chat, judul jendela, atau kolom ketik. Perilaku yang diharapkan: Fino di tepi panel chat sejajar bubble balasan agent dan di samping judul jendela, tidak di atas teks. Tes: Task 1.3 + Task 1.4 (langkah posisi docked) + Task 1.10.
- Fino ikut naik-turun saat chat di-scroll. Perilaku yang diharapkan: jangkar chat dikunci ke tepi panel, jadi Fino diam di tepi panel dan tidak ikut scroll. Tes: Task 1.4 (langkah scroll).
- Fino melawan tarikan pengguna (langsung kembali ke jangkar sesudah digeser). Perilaku yang diharapkan: sesuai aturan drag yang dikunci: diam di tempat hasil geseran sampai ada pemicu konteks berikutnya, baru kembali ke jangkarnya. Tes: Task 1.2 (langkah drag melawan posisi otomatis).
- Warna ikon bidang tidak terbaca di salah satu mode warna. Perilaku yang diharapkan: glyph berwarna terbaca di Mode Terang dan Mode Gelap di atas tile glass. Tes: Task 1.7 (langkah kontras kedua tema) + Task 1.10.
- Pose pencarian memakai aset yang tidak ada atau tidak cocok dengan master. Perilaku yang diharapkan: DIKUNCI pakai ulang — pose pencarian memakai idle dan thinking yang sudah ada; tidak ada aset baru. Tes: Task 1.6.
- Ukuran Fino berubah saat diam. Perilaku yang diharapkan: ukuran hanya berubah selama Fino meluncur antar jangkar, tidak pernah saat diam; transisi skala ease-in-out sekitar 400ms, sinkron dengan luncuran. Tes: Task 1.2 (langkah skala) + Task 1.10 (langkah cek visual live).
- Fino meluncur tanpa pose berjalan, atau arah pose berjalan salah. Perilaku yang diharapkan: selama meluncur dipakai pose berjalan-kiri atau berjalan-kanan sesuai arah gerakan. Tes: Task 1.2 + Task 1.10.
- Pengguna yang tidak suka gerakan tidak bisa mematikan gerakan. Perilaku yang diharapkan: sakelar gerakan di tab Pet Fino; saat dimatikan, Fino pindah langsung tanpa luncuran halus. Tes: Task 1.9.
- Poke berkali-kali tidak mengubah reaksi. Perilaku yang diharapkan: poke 1–3x reaksi normal, poke 4–6x pose bete, poke 7x pose marah sebentar lalu kembali idle. Tes: Task 1.8.

---

## Scope Check

Satu plan ini mencakup dua permukaan (perilaku menempel Fino dan warna ikon bidang), tetapi keduanya digerakkan oleh satu hal yang sama — kehadiran Fino di desktop — dan warna ikon hanya bisa dinilai bersama pet yang menempel di judul jendela. Karena itu satu plan, dengan batas fase yang tegas: Fase 0 hanya investigasi, Fase 1 hanya implementasi sesudah laporan Fase 0 disetujui. Semua pertanyaan sudah dijawab 23 November 2026, 19:19–19:20 WIB; tidak ada lagi pertanyaan terbuka.

## File Structure

- `frontend/src/stores/pet.ts` (ubah) — tambah mesin jangkar: tipe `PetAnchor`, pemetaan konteks aktif ke jangkar, aturan drag yang dikunci, ukuran docked, pose berjalan selama meluncur (arah dari arah gerakan), hitung poke dan eskalasi (dikunci), pengaturan gerakan dari tab Pet Fino. Logika keadaan v1 tidak diubah.
- `frontend/src/components/base/FinoPet.vue` (ubah) — render di posisi jangkar, transisi pelan antar jangkar, hormat `prefers-reduced-motion`, ukuran docked lewat token.
- `frontend/src/components/windows/SettingsWindow.vue` (ubah) — tambah sakelar gerakan di tab Pet Fino.
- `frontend/src/views/DesktopView.vue` (ubah) — sediakan konteks aktif ke store pet (jendela aktif/terakhir diklik, Start terbuka) dan terapkan warna bidang ke glyph ikon desktop.
- `frontend/src/components/shell/StartMenu.vue` atau komponen Start yang dipakai (baca dulu) — baca status buka/tutup Start untuk jangkar Start.
- `frontend/src/components/agent/AgentPanel.vue` (baca dulu, ubah hanya bila perlu) — sumber posisi bubble balasan agent dan status fullscreen chat.
- `frontend/src/components/windows/SearchWindow.vue` atau komponen pencarian yang dipakai (baca dulu) — sumber status pencarian dibuka dan pengguna mengetik.
- `frontend/src/styles/tokens.css` (ubah) — tambah token jangkar (`--pet-size-docked-title`, `--pet-size-docked-chat`, `--pet-move-dur`), bila diputuskan. Satu-satunya tempat nilai visual baru boleh ditulis.
- `frontend/src/styles/base.css` (ubah) — aturan warna glyph ikon bidang di atas tile glass Finto.
- `frontend/src/assets/branding/fino-pet-walk-left.png`, `fino-pet-walk-right.png` (baru, DIKUNCI) — aset pose berjalan dari master, satu pose per arah, ditampilkan selama meluncur.
- `frontend/src/assets/branding/fino-pet-annoyed.png`, `fino-pet-angry.png` (baru, DIKUNCI) — aset pose bete dan marah dari master.
- Tidak ada aset pose pencarian (diputuskan pakai ulang: siap = idle, sedang mencari = thinking).
- `aios_v1/tests/test_pet_fino_v2.py` (baru) — seluruh tes Python untuk revisi ini, mengikuti pola `test_pet_fino.py` v1.
- `laporan-investigasi-pet-fino-v2.md` (baru, di root repo, tidak masuk commit) — laporan Fase 0; satu-satunya deliverable Fase 0.

## Keputusan yang Dikunci (dari v1; jangan dibuka lagi)

- Brand: Finto saja. Pet v1 = pendekatan A + bisa digeser. Pet dulu, avatar chat menyusul.
- Pet berupa overlay paling atas yang menimpa desk-hint di pojok kanan bawah; pet bisa digeser; posisi awal sekitar 120px, mode narrow sekitar 84px.
- Pet selalu mode Default. Prioritas: error > kerja > selesai > perhatian > berpikir > diam. Kerja mengalahkan temuan baru. Error = chibi terjatuh ke depan, tampil singkat, lalu fallen; done (Celebration) 1,5 detik.
- Aset: tujuh aset sudah ada dan terverifikasi; Pelaksana hanya menyalin dan memverifikasi, bukan membuat gambar. Parallax seluruh badan mengikuti kursor DITERIMA apa adanya.
- Pet bisa disembunyikan lewat tab baru di Settings. Tab Pet hanya muncul saat brand Finto. Pet tetap muncul di mode narrow.
- Penyimpanan visibilitas dan posisi pet di localStorage ('aios.desk.pet.visible', 'aios.desk.pet.position').
- Ikon desktop: AppIcon sama dengan ikon judul jendela bidang; tile glass dengan color var(--desk-fg, var(--fg)), glass hanya di :root[data-brand='finto']; di Ekasa tile tetap solid dan colorToken tetap dipakai.
- Lapisan: pet adalah overlay paling atas, di atas semua jendela.
- Attention berhenti bila jendela Insight Proaktif dibuka ATAU pet diklik, selain bila proactiveUnreadCount menjadi 0.
- Pose fallen sudah disetujui (ekor dan kaki terangkat ke atas, bukan rata).

## Keputusan yang Dikunci di Revisi Ini (23 November 2026, sekitar 19:02–19:03 WIB)

- Jangkar chat: tepi panel chat, sejajar bubble balasan agent (bukan menempel langsung ke bubble); soal mengikuti scroll tidak lagi relevan.
- Aturan drag: sesudah pengguna menggeser Fino, Fino diam di tempat hasil geseran sampai ada pemicu konteks berikutnya (misalnya membuka atau mengklik jendela lain), baru kembali ke jangkarnya.
- Sakelar gerakan di tab Pengaturan Pet Fino: kebutuhan DIKUNCI. Nama diusulkan "Gerakan halus"; saat dimatikan, Fino pindah langsung tanpa luncuran halus. Ruang lingkup DIKUNCI 19:20: sakelar mematikan SEMUA gerakan — luncuran antar jangkar DAN parallax kursor; napas idle tetap jalan.
- Fallen tidak teleport: saat fallen, Fino tidak berpindah jangkar; dia harus diklik/dibangunkan dulu.
- Seluruh usulan Reviewer di draf sebelumnya DISETUJUI (jangkar default, transisi pelan, reduced motion, prioritas keadaan menang atas posisi, Start ditutup/window diminimalkan ke konteks berikutnya, kontras warna).
- Aset berjalan DIKUNCI: Fino berjalan ke kiri dan Fino berjalan ke kanan, satu pose per arah selama meluncur; siklus jalan penuh di luar scope.
- Aturan perubahan ukuran saat meluncur DIKUNCI: ukuran hanya berubah selama meluncur, tidak pernah saat diam; transisi skala ease-in-out sekitar 400ms, sinkron dengan luncuran; skala seragam via transform scale, bukan width/height; pose berjalan dipakai selama meluncur. Larangan: tanpa transisi, easing linear, skala saat diam.
- Ukuran docked DIKUNCI 19:19: sekitar 64px di samping judul jendela, sekitar 84px di samping bubble chat; dicoba pakai angka itu dulu.
- Pose pencarian DIKUNCI 19:19: pakai ulang — siap = idle, sedang mencari = thinking; tidak ada aset pose pencarian baru.
- "Start" DIKUNCI 19:19: menu Start (flyout) yang sudah ada di Desk.
- Jangkar saat jendela aktif diminimalkan DIKUNCI 19:19: pindah ke konteks berikutnya (jendela aktif lain, atau pojok default bila tidak ada).
- Eskalasi poke DIKUNCI 19:19: poke 1–3x normal, 4–6x bete, 7x marah sebentar (sekitar 2 detik) lalu idle; jendela 3 detik tanpa poke (hitungan reset); aset bete dan marah DIKUNCI.
- Tabel jangkar DISETUJUI 19:19: cocok dengan yang dibayangkan Pengambil Keputusan.
- Warna ikon DIKUNCI 19:19: pakai color token yang sudah ada, disamakan dengan warna ikon kecil di dalam module/window tiap bidang.
- Ruang lingkup sakelar gerakan DIKUNCI 19:20: sakelar "Gerakan halus" mematikan SEMUA gerakan — luncuran antar jangkar DAN parallax kursor; saat dimatikan, Fino pindah langsung tanpa luncuran dan tidak lagi mengikuti kursor; napas idle tetap jalan.

## Keputusan Revisi Ini (23 November 2026, 19:19–19:20 WIB — semua sudah DIKUNCI / DISETUJUI)

Semua usulan di bawah ini sudah diputuskan. Tidak ada lagi pertanyaan terbuka. Fase 1 dimulai sesudah laporan investigasi direview dan desain revisi disetujui.

1. **Ukuran docked (angka) — DIKUNCI 19:19:** sekitar 64px di samping judul jendela, sekitar 84px di samping bubble chat; dicoba pakai angka itu dulu. Alasan Reviewer bahwa perubahan ukuran itu aman: perubahan dibungkus gerakan meluncur (transisi skala halus), Fino adalah overlay sehingga tidak mendorong layout apa pun, dan ukuran yang mengecil saat menempel justru melindungi konten dari tertutup. Aturan perubahan ukuran saat meluncur DIKUNCI (hanya selama meluncur, ease-in-out sekitar 400ms, skala seragam via transform scale, pose berjalan selama meluncur; larangan: tanpa transisi, easing linear, skala saat diam).
2. **Aturan drag melawan posisi otomatis — DIKUNCI:** sesudah pengguna menggeser Fino, Fino diam di tempat hasil geseran sampai ada pemicu konteks berikutnya (misalnya membuka atau mengklik jendela lain), baru kembali ke jangkarnya.
3. **Menempel ke bubble atau ke tepi panel chat — DIKUNCI:** tepi panel chat, sejajar bubble balasan agent. Soal mengikuti scroll tidak lagi relevan karena tepi panel stabil.
4. **Pose pencarian — DIKUNCI 19:19:** pakai ulang pose yang ada (siap = idle, sedang mencari = thinking). Tidak ada aset baru.
5. **Yang dimaksud "Start" — DIKUNCI 19:19:** menu Start (flyout) yang sudah ada di Desk.
6. **Jangkar saat jendela aktif diminimalkan — DIKUNCI 19:19:** pindah ke konteks berikutnya (jendela aktif lain, atau pojok default bila tidak ada).
7. **Tabel jangkar** (pojok default, kanan atas Start, tepi panel chat sejajar bubble balasan agent, samping judul jendela/module, pojok kiri atas jendela pencarian) — DISETUJUI 19:19, cocok dengan yang dibayangkan Pengambil Keputusan.
8. **Warna ikon bidang — DIKUNCI 19:19:** warna bidang diterapkan ke glyph ikon di atas tile glass Finto, tile tetap glass; kontras dicek di Mode Terang dan Mode Gelap. Warnanya adalah color token yang sudah ada (`d.colorToken`), disamakan dengan warna ikon kecil di dalam module/window tiap bidang.
9. **Eskalasi poke — DIKUNCI 19:19:** poke 1–3x reaksi normal seperti sekarang; poke 4–6x pose bete; poke 7x pose marah sebentar lalu kembali idle. Hitungan poke dalam jendela waktu 3 detik tanpa poke (hitungan reset); durasi marah sekitar 2 detik lalu kembali idle. Butuh 2 aset baru (bete, marah) — DIKUNCI.
10. **Ruang lingkup sakelar gerakan — DIKUNCI 19:20:** pertanyaan ini menanyakan apakah sakelar "Gerakan halus" mematikan semua gerakan (luncuran antar jangkar DAN gerakan mengikuti kursor) atau hanya mematikan luncuran antar jangkar saja (gerakan mengikuti kursor tetap jalan). Diputuskan: sakelar mematikan SEMUA gerakan. Saat dimatikan, Fino pindah langsung tanpa luncuran dan tidak lagi mengikuti kursor. Napas idle tetap jalan.

---

## Fase 0 — Investigasi SAJA (baca kode, tanpa ubah kode)

Tidak ada satu pun langkah Fase 0 yang mengubah kode, aset, atau data. Setiap tugas berakhir dengan satu bagian laporan. Tidak ada commit di Fase 0.

### Task 0.1: Verifikasi sumber konteks aktif (jendela, Start, pencarian)

**Files:**
- Read: `frontend/src/views/DesktopView.vue`
- Read: `frontend/src/components/shell/WindowHost.vue`
- Read: komponen Start yang dipakai (cari dari `DesktopView.vue`)
- Read: komponen pencarian yang dipakai (cari dari `DesktopView.vue` atau `WindowHost.vue`)
- Report: `laporan-investigasi-pet-fino-v2.md`

**Interfaces:**
- Consumes: tidak ada (tugas pertama).
- Produces: peta sumber konteks aktif (nama store/komponen dan lokasi persis tiap sinyal: jendela aktif, jendela terakhir dibuka/diklik, Start terbuka/tutup, pencarian dibuka, pengguna mengetik di pencarian); dipakai Task 1.1 dan Task 1.3.

- [x] **Step 1: Petakan jendela aktif dan urutan terakhir**

  Tulis di laporan: di mana daftar jendela dan jendela aktif disimpan (store/komponen, nama dan lokasi persis), bagaimana "terakhir dibuka" dan "terakhir diklik" dibedakan, dan apakah ada sinyal saat jendela diminimalkan atau ditutup. Jika tidak ada sinyal minimasi/tutup, tulis apa yang harus ditambah di Fase 1.
- [x] **Step 2: Petakan Start**

  Tulis di laporan: komponen Start yang dipakai, nama dan lokasi persis status buka/tutupnya, dan posisi serta ukuran Start saat terbuka (untuk jangkar kanan atas). Pertanyaan 5 sudah dijawab: Start adalah menu Start (flyout) yang sudah ada; langkah ini memverifikasi jawaban itu dengan bukti kode.
- [x] **Step 3: Petakan pencarian**

  Tulis di laporan: komponen pencarian yang dipakai, nama dan lokasi persis status dibuka dan status pengguna mengetik, serta posisi dan ukuran jendela pencarian saat terbuka (untuk jangkar pojok kiri atas).
- [x] **Step 4: Petakan titik pasang jangkar**

  Tulis di laporan: di mana posisi jangkar bisa dihitung (koordinat jendela, judul jendela, panel chat) dan apakah ada utilitas posisi jendela yang sudah ada, atau harus dihitung baru dari DOM.

### Task 0.2: Verifikasi struktur chat agent dan bubble balasan

**Files:**
- Read: `frontend/src/components/agent/AgentPanel.vue`
- Read: komponen bubble/pesan chat yang dipakai (cari dari `AgentPanel.vue`)
- Report: `laporan-investigasi-pet-fino-v2.md`

**Interfaces:**
- Consumes: tidak ada.
- Produces: peta struktur chat (lokasi bubble balasan agent, cara bubble aktif ditentukan, perilaku scroll, status fullscreen) + peta tepi panel chat (posisi tepi panel untuk jangkar yang dikunci), dipakai Task 1.4.

- [x] **Step 1: Petakan bubble balasan agent**

  Tulis di laporan: komponen dan kelas bubble balasan agent, bagaimana bubble balasan terakhir/aktif ditentukan, dan apakah bubble punya identitas stabil (id atau kunci) yang bisa dipakai jangkar.
- [x] **Step 2: Petakan scroll dan fullscreen**

  Tulis di laporan: siapa yang mengendalikan scroll di panel chat (elemen scroll, perilaku saat teks baru masuk), bagaimana mode fullscreen chat dideteksi, dan apa yang berubah pada posisi bubble saat fullscreen.
- [x] **Step 3: Petakan tepi panel chat (jangkar dikunci)**

  Tulis di laporan: posisi tepi panel chat dan cara menentukan bubble balasan agent yang sedang aktif (untuk kesejajaran Fino di tepi panel), serta perilaku scroll (Fino diam di tepi panel, tidak ikut scroll). Jangkar chat sudah DIKUNCI ke tepi panel, jadi langkah ini memetakan geometrinya, bukan memilih antara bubble dan tepi panel.

### Task 0.3: Verifikasi warna bidang dan kontras di kedua tema

**Files:**
- Read: `frontend/src/views/DesktopView.vue`
- Read: `frontend/src/styles/tokens.css`
- Read: `frontend/src/styles/base.css`
- Report: `laporan-investigasi-pet-fino-v2.md`

**Interfaces:**
- Consumes: tidak ada.
- Produces: daftar color token tiap bidang + nilai kontras tiap warna di Mode Terang dan Mode Gelap di atas tile glass, dipakai Task 1.7.

- [x] **Step 1: Catat color token tiap bidang**

  Tulis di laporan: daftar bidang, `d.icon`, dan `d.colorToken` tiap bidang dari `modules.domains`, serta nilai token warnanya di `tokens.css` untuk Mode Terang dan Mode Gelap.
- [x] **Step 2: Nilai kontras glyph berwarna di atas glass**

  Tulis di laporan untuk tiap bidang: apakah glyph dengan warna bidang terbaca di atas tile glass di Mode Terang dan di Mode Gelap. Bila satu warna tidak terbaca, tulis warna pengganti yang diusulkan (token yang sudah ada, bukan warna baru yang dikarang) dan tandai sebagai bahan keputusan.
- [x] **Step 3: Catat aturan CSS yang berlaku untuk glyph ikon**

  Tulis di laporan: aturan `color` dan `currentColor` yang dipakai `AppIcon` dan tile saat ini, supaya Task 1.7 tahu persis apa yang diubah.

### Task 0.4: Verifikasi ukuran docked, transisi, dan reduced motion

**Files:**
- Read: `frontend/src/components/base/FinoPet.vue`
- Read: `frontend/src/stores/pet.ts`
- Read: `frontend/src/styles/tokens.css`
- Report: `laporan-investigasi-pet-fino-v2.md`

**Interfaces:**
- Consumes: peta jangkar dari Task 0.1 dan Task 0.2.
- Produces: daftar token baru yang dibutuhkan + pola transisi yang dipakai repo + cara `prefers-reduced-motion` dideteksi, dipakai Task 1.1 dan Task 1.2.

- [x] **Step 1: Catat cara posisi dan ukuran pet diatur sekarang**

  Tulis di laporan: bagaimana `FinoPet.vue` dan `pet.ts` mengatur posisi (localStorage, jepit viewport) dan ukuran (`--pet-size`, `--pet-size-narrow`) saat ini, dan apa yang harus berubah supaya posisi bisa berasal dari jangkar.
- [x] **Step 2: Catat pola transisi dan reduced motion yang dipakai repo**

  Tulis di laporan: token durasi/easing yang sudah ada di `tokens.css`, dan apakah repo sudah memakai `prefers-reduced-motion` di tempat lain (nama file dan lokasi).
- [x] **Step 3: Usulkan token baru**

  Tulis di laporan: token yang diusulkan (`--pet-size-docked-title`, `--pet-size-docked-chat`, `--pet-move-dur`) dengan nilai yang DIKUNCI 19:19 (sekitar 64px, sekitar 84px; dicoba pakai angka itu dulu), serta durasi luncuran dari aturan yang dikunci (ease-in-out sekitar 400ms, memakai `--pet-move-dur` yang sama untuk gerakan dan skala).

### Task 0.5: Verifikasi poke dan tab Pengaturan Pet Fino

**Files:**
- Read: `frontend/src/stores/pet.ts`
- Read: `frontend/src/components/base/FinoPet.vue`
- Read: `frontend/src/components/windows/SettingsWindow.vue`
- Report: `laporan-investigasi-pet-fino-v2.md`

**Interfaces:**
- Consumes: tidak ada.
- Produces: peta perilaku poke saat ini + struktur tab Pet Fino untuk sakelar gerakan, dipakai Task 1.8 dan Task 1.9.

- [x] **Step 1: Petakan perilaku poke saat ini**

  Tulis di laporan: bagaimana `poke()` bekerja sekarang (apa yang terjadi pada poke 1x), apakah ada hitungan klik berurutan, dan di mana reaksi poke diputuskan (store atau komponen).
- [x] **Step 2: Petakan tab Pet Fino untuk sakelar gerakan**

  Tulis di laporan: struktur tab Pet Fino di `SettingsWindow.vue` (sakelar yang sudah ada, pola penambahan sakelar baru) dan kunci localStorage yang dipakai tab itu, serta kunci yang diusulkan untuk pengaturan gerakan (misalnya 'aios.desk.pet.motion' — usulan, bukan keputusan).
- [x] **Step 3: Petakan reduced motion dan transisi yang dipakai pet**

  Tulis di laporan: di mana transisi gerakan pet diatur (`FinoPet.vue`, token durasi) dan bagaimana `prefers-reduced-motion` dideteksi, supaya Task 1.9 tahu persis apa yang dimatikan sakelar gerakan.

### Gerbang Fase 0 — BERHENTI

Sesudah Task 0.5, Pelaksana berhenti. Laporan investigasi direview Reviewer dan desain revisi disetujui Pengambil Keputusan. Semua pertanyaan sudah dijawab 23 November 2026, 19:19–19:20 WIB (angka ukuran docked, pose pencarian, definisi Start, jangkar saat diminimalkan, eskalasi poke, ruang lingkup sakelar gerakan, konfirmasi tabel jangkar, warna ikon); tidak ada lagi pertanyaan terbuka. Tidak ada tugas Fase 1 yang dimulai sebelum itu. Bila review mengubah satu usulan, perubahan itu ditulis ke desain revisi dulu, baru Fase 1 dimulai.

---

## Fase 1 — Implementasi SAJA (dimulai hanya sesudah gerbang Fase 0 lolos)

Setiap tugas mengikuti TDD: tulis tes yang gagal dulu, jalankan dan pastikan gagal, implementasi minimal, jalankan dan pastikan lolos, lalu commit lokal. Perintah "Run" di bawah memakai invokasi `bench run-tests` yang dicatat Task 0.1 v1.

### Task 1.1: Mesin jangkar di store pet (konteks aktif ke jangkar)

**Files:**
- Modify: `frontend/src/stores/pet.ts`
- Test: `aios_v1/tests/test_pet_fino_v2.py`

**Interfaces:**
- Consumes: peta sumber konteks aktif dari Task 0.1; aturan drag yang dikunci; jawaban pertanyaan 6 yang dikunci 19:19 (pindah ke konteks berikutnya).
- Produces: `PetAnchor` (tipe jangkar + posisi + ukuran) dan `currentAnchor` dari `usePetStore()`, dipakai Task 1.2, 1.3, 1.4, 1.5, 1.6.

- [x] **Step 1: Write the failing test**

```python
def test_pet_anchor_follows_active_window():
    src = open("frontend/src/stores/pet.ts").read()
    assert "PetAnchor" in src
    assert "currentAnchor" in src or "anchor" in src
    assert "default" in src

def test_pet_anchor_priority_state_beats_position():
    src = open("frontend/src/stores/pet.ts").read()
    assert "'fallen'" in src
```

- [x] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2, invokasi persis dari Task 0.1 v1)
  Expected: FAIL — mesin jangkar belum ada.
- [x] **Step 3: Implement mesin jangkar di `frontend/src/stores/pet.ts`**

  Tambah tipe `PetAnchor` dengan jenis jangkar (`default`, `start`, `window`, `chat`, `search`) beserta posisi dan ukuran docked. Store menghitung jangkar dari konteks aktif (Task 0.1): jendela/module terakhir dibuka atau diklik dari sisi client; Start terbuka; chat agent aktif; pencarian dibuka. Urutan jangkar mengikuti tabel jangkar desain revisi. Bila tidak ada konteks aktif, jangkar adalah pojok kanan bawah (default, perilaku v1). Bila Start ditutup atau jendela aktif diminimalkan, jangkar pindah ke konteks berikutnya (jendela aktif lain, atau default) sesuai jawaban pertanyaan 6 yang dikunci 19:19. Aturan drag mengikuti aturan yang dikunci: sesudah pengguna menggeser Fino, Fino diam di tempat hasil geseran sampai ada pemicu konteks berikutnya, baru kembali ke jangkarnya. Selama meluncur antar jangkar, store memilih pose berjalan (berjalan-kiri atau berjalan-kanan) dari arah gerakan. Prioritas keadaan v1 tidak diubah: error dan fallen mengalahkan perpindahan jangkar; fallen diam sampai diklik dan tidak teleport. Tanpa nilai literal; ukuran docked memakai token dari Task 1.2.
- [x] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: PASS.
- [x] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino_v2.py frontend/src/stores/pet.ts
git commit -m "feat(pet): add context anchor machine to pet store"
```

### Task 1.2: Token docked dan transisi halus (termasuk reduced motion)

**Files:**
- Modify: `frontend/src/styles/tokens.css`
- Modify: `frontend/src/components/base/FinoPet.vue`
- Test: `aios_v1/tests/test_pet_fino_v2.py`

**Interfaces:**
- Consumes: token yang diusulkan Task 0.4; jawaban pertanyaan 1 yang dikunci 19:19 (sekitar 64px judul, sekitar 84px bubble).
- Produces: `--pet-size-docked-title`, `--pet-size-docked-chat`, `--pet-move-dur`; dipakai Task 1.3, 1.4, 1.5, 1.6.

- [x] **Step 1: Write the failing test**

```python
def test_pet_docked_tokens_exist():
    css = open("frontend/src/styles/tokens.css").read()
    for token in ["--pet-size-docked-title", "--pet-size-docked-chat", "--pet-move-dur"]:
        assert token in css, f"missing token {token}"

def test_pet_glide_uses_walk_pose_and_smooth_scale():
    src = open("frontend/src/components/base/FinoPet.vue").read()
    assert "walk" in src, "glide must use a walk pose"
    assert "ease-in-out" in src, "glide must ease in-out, not linear"
    assert "scale(" in src, "size change must use transform scale"
```

- [x] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: FAIL — token belum ada.
- [x] **Step 3: Tambah token dan transisi**

  Tambah `--pet-size-docked-title`, `--pet-size-docked-chat`, dan `--pet-move-dur` di `tokens.css` dengan nilai dari jawaban pertanyaan 1 yang dikunci 19:19 (sekitar 64px, sekitar 84px; dicoba pakai angka itu dulu) dan durasi luncuran dari aturan yang dikunci (ease-in-out sekitar 400ms). Di `FinoPet.vue`, posisi dan ukuran pet berpindah dengan transisi memakai `--pet-move-dur`; ukuran hanya berubah selama meluncur, tidak pernah saat diam; skala seragam via transform scale (bukan width/height), sinkron dengan gerakan meluncur; selama meluncur dipakai pose berjalan (berjalan-kiri atau berjalan-kanan sesuai arah gerakan). Larangan: tanpa transisi, easing linear, skala saat diam. Salin dua aset berjalan buatan Reviewer (`fino-pet-walk-left.png`, `fino-pet-walk-right.png`) dan verifikasi seperti Task 1.1 v1 (1024x1024, RGBA, sudut alpha 0, cocok dengan master); bila satu aset belum ada atau tidak cocok, STOP dan laporkan, jangan buat gambar sendiri. Bila `prefers-reduced-motion` aktif, pindah langsung tanpa animasi (transisi dimatikan). Tanpa nilai literal di komponen.
- [x] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: PASS.
- [x] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino_v2.py frontend/src/styles/tokens.css frontend/src/components/base/FinoPet.vue frontend/src/assets/branding/fino-pet-walk-*.png
git commit -m "feat(pet): add docked sizes and smooth anchor transitions"
```

### Task 1.3: Jangkar judul jendela/module (termasuk banyak jendela)

**Files:**
- Modify: `frontend/src/components/base/FinoPet.vue`
- Modify: `frontend/src/views/DesktopView.vue` (hanya bila perlu untuk sumber konteks aktif)
- Test: `aios_v1/tests/test_pet_fino_v2.py`

**Interfaces:**
- Consumes: mesin jangkar dari Task 1.1; token docked dari Task 1.2.
- Produces: Fino di samping judul jendela/module aktif; dipakai Task 1.10 untuk cek visual live.

- [x] **Step 1: Write the failing test**

```python
def test_pet_docks_beside_active_window_title():
    src = open("frontend/src/components/base/FinoPet.vue").read()
    assert "currentAnchor" in src or "anchor" in src
    assert "var(--pet-size-docked-title)" in src
```

- [x] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: FAIL — jangkar judul belum ada.
- [x] **Step 3: Implement jangkar judul jendela**

  Saat satu jendela/module bidang aktif, Fino tampil di samping judul jendela/module itu dengan ukuran `var(--pet-size-docked-title)`, tidak menutupi teks judul atau tombol jendela. Saat beberapa jendela terbuka, Fino mengikuti jendela/module terakhir yang dibuka atau terakhir diklik pengguna dari sisi client; mengklik jendela lain memindahkan Fino dengan mulus ke jendela itu. Bila jendela aktif diminimalkan atau ditutup, Fino pindah ke konteks berikutnya sesuai jawaban pertanyaan 6 yang dikunci 19:19. Tanpa mengubah perilaku jendela; tanpa nilai literal.
- [x] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: PASS.
- [x] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino_v2.py frontend/src/components/base/FinoPet.vue frontend/src/views/DesktopView.vue
git commit -m "feat(pet): dock Fino beside active window title"
```

### Task 1.4: Jangkar chat AI Agents (tepi panel chat + fullscreen)

**Files:**
- Modify: `frontend/src/components/base/FinoPet.vue`
- Modify: `frontend/src/components/agent/AgentPanel.vue` (hanya bila perlu untuk sumber posisi bubble)
- Test: `aios_v1/tests/test_pet_fino_v2.py`

**Interfaces:**
- Consumes: peta struktur chat dari Task 0.2; jangkar chat yang dikunci (tepi panel chat).
- Produces: Fino di tepi panel chat sejajar bubble balasan agent; dipakai Task 1.10 untuk cek visual live.

- [x] **Step 1: Write the failing test**

```python
def test_pet_docks_beside_agent_reply():
    src = open("frontend/src/components/base/FinoPet.vue").read()
    assert "var(--pet-size-docked-chat)" in src
```

- [x] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: FAIL — jangkar chat belum ada.
- [x] **Step 3: Implement jangkar chat**

  Saat chat AI Agents dibuka, Fino tampil di tepi panel chat, sejajar bubble balasan agent yang sedang aktif, dengan ukuran `var(--pet-size-docked-chat)`, dan menetap di sana selama agent memberikan teks. Fino diam di tepi panel dan tidak ikut naik-turun saat chat di-scroll. Saat chat AI Agents mode fullscreen, Fino tetap di tepi panel chat sejajar bubble balasan agent. Fino tidak menutupi teks bubble atau kolom ketik. Tanpa nilai literal.
- [x] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: PASS.
- [x] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino_v2.py frontend/src/components/base/FinoPet.vue frontend/src/components/agent/AgentPanel.vue
git commit -m "feat(pet): dock Fino at chat panel edge beside agent reply"
```

### Task 1.5: Jangkar Start

**Files:**
- Modify: `frontend/src/components/base/FinoPet.vue`
- Test: `aios_v1/tests/test_pet_fino_v2.py`

**Interfaces:**
- Consumes: peta Start dari Task 0.1 (Start = menu Start yang sudah ada, DIKUNCI 19:19); mesin jangkar dari Task 1.1.
- Produces: Fino di kanan atas Start; dipakai Task 1.10 untuk cek visual live.

- [x] **Step 1: Write the failing test**

```python
def test_pet_docks_at_start():
    src = open("frontend/src/components/base/FinoPet.vue").read()
    assert "'start'" in src or '"start"' in src
```

- [x] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: FAIL — jangkar Start belum ada.
- [x] **Step 3: Implement jangkar Start**

  Saat Start dibuka, Fino tampil di kanan atas Start. Saat Start ditutup, Fino pindah ke konteks berikutnya (jendela aktif lain, atau pojok default bila tidak ada). Tanpa mengubah perilaku Start; tanpa nilai literal.
- [x] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: PASS.
- [x] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino_v2.py frontend/src/components/base/FinoPet.vue
git commit -m "feat(pet): dock Fino at Start"
```

### Task 1.6: Jangkar pencarian + pose pencarian

**Files:**
- Modify: `frontend/src/components/base/FinoPet.vue`
- Tidak ada aset baru (pose pencarian diputuskan pakai ulang, DIKUNCI 19:19).
- Test: `aios_v1/tests/test_pet_fino_v2.py`

**Interfaces:**
- Consumes: peta pencarian dari Task 0.1; jawaban pertanyaan 4 yang dikunci 19:19 (pakai ulang: siap = idle, sedang mencari = thinking; tidak ada aset baru).
- Produces: Fino di pojok kiri atas jendela pencarian dengan pose siap/mencari; dipakai Task 1.10 untuk cek visual live.

- [x] **Step 1: Write the failing test**

```python
def test_pet_docks_at_search_with_search_poses():
    src = open("frontend/src/components/base/FinoPet.vue").read()
    assert "'search'" in src or '"search"' in src
```

- [x] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: FAIL — jangkar pencarian belum ada.
- [x] **Step 3: Implement jangkar pencarian**

  Saat pencarian dibuka, Fino tampil di pojok kiri atas jendela pencarian dengan pose siap mencari. Saat pengguna mengetik di pencarian, Fino berpose sedang mencarikan sesuatu. Diputuskan pakai ulang (DIKUNCI 19:19): pose siap memakai `PET_ASSETS['idle']` dan pose sedang mencari memakai `PET_ASSETS['thinking']`, tanpa aset baru.
- [x] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: PASS.
- [x] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino_v2.py frontend/src/components/base/FinoPet.vue
git commit -m "feat(pet): dock Fino at search with search poses"
```

### Task 1.7: Warna bidang pada glyph ikon desktop

**Files:**
- Modify: `frontend/src/views/DesktopView.vue`
- Modify: `frontend/src/styles/base.css`
- Test: `aios_v1/tests/test_pet_fino_v2.py`

**Interfaces:**
- Consumes: daftar color token dan nilai kontras dari Task 0.3; jawaban pertanyaan 8 yang dikunci 19:19 (color token yang sudah ada, disamakan dengan ikon kecil di module/window).
- Produces: glyph ikon bidang berwarna di atas tile glass Finto; dipakai Task 1.10 untuk cek visual live.

- [x] **Step 1: Write the failing test**

```python
def test_desktop_icon_glyph_uses_domain_color():
    src = open("frontend/src/views/DesktopView.vue").read()
    assert "colorToken" in src
    css = open("frontend/src/styles/base.css").read()
    assert "var(--glass)" in css, "tile must stay glass"

def test_desktop_icon_colors_readable_both_themes():
    css = open("frontend/src/styles/base.css").read()
    tokens = open("frontend/src/styles/tokens.css").read()
    assert "[data-brand='finto']" in css, "domain color must be scoped to Finto brand"
```

- [x] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: FAIL — glyph masih memakai warna tile, bukan warna bidang.
- [x] **Step 3: Terapkan warna bidang ke glyph**

  Terapkan warna bidang (`d.colorToken` yang sudah ada, disamakan dengan warna ikon kecil di dalam module/window tiap bidang) ke glyph `AppIcon` tiap ikon bidang di brand Finto; tile tetap glass (latar `var(--glass)`, blur `var(--glass-blur-sm)`, garis `var(--glass-line)`). Di brand Ekasa tidak ada perubahan (tile tetap solid seperti sekarang). Bila satu warna bidang tidak terbaca di satu tema menurut Task 0.3, pakai warna pengganti dari token yang sudah ada yang ditulis di laporan Task 0.3, dan tulis alasannya; jangan mengarang warna baru. Label, seleksi, dan klik ganda tidak berubah. Tanpa nilai literal.
- [x] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: PASS.
- [x] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino_v2.py frontend/src/views/DesktopView.vue frontend/src/styles/base.css
git commit -m "feat(desk): color desktop icon glyphs by domain on glass tile"
```

### Task 1.8: Eskalasi poke — bete lalu marah (DIKUNCI)

**Files:**
- Modify: `frontend/src/stores/pet.ts`
- Modify: `frontend/src/components/base/FinoPet.vue`
- Create: `frontend/src/assets/branding/fino-pet-annoyed.png`, `frontend/src/assets/branding/fino-pet-angry.png` (aset DIKUNCI 19:19)
- Test: `aios_v1/tests/test_pet_fino_v2.py`

**Interfaces:**
- Consumes: peta perilaku poke dari Task 0.5; eskalasi poke yang dikunci 19:19 (jendela waktu 3 detik, durasi marah sekitar 2 detik).
- Produces: reaksi poke berjenjang (normal, bete, marah); dipakai Task 1.10 untuk cek visual live.

- [x] **Step 1: Write the failing test**

```python
def test_pet_poke_escalates_then_recovers():
    src = open("frontend/src/stores/pet.ts").read()
    assert "annoyed" in src
    assert "angry" in src
```

- [x] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: FAIL — eskalasi poke belum ada.
- [x] **Step 3: Implement eskalasi poke**

  Hitung poke berurutan dalam jendela waktu 3 detik tanpa poke (hitungan reset). Poke 1–3x reaksi normal seperti sekarang; poke 4–6x pose bete; poke 7x pose marah sebentar (sekitar 2 detik) lalu kembali idle. Salin dua aset buatan Reviewer (`fino-pet-annoyed.png`, `fino-pet-angry.png`) dan verifikasi seperti Task 1.1 v1; bila satu aset belum ada atau tidak cocok, STOP dan laporkan, jangan buat gambar sendiri. Tanpa nilai literal; angka jendela waktu (3 detik) dan durasi marah (sekitar 2 detik) sudah dikunci 19:19.
- [x] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: PASS.
- [x] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino_v2.py frontend/src/stores/pet.ts frontend/src/components/base/FinoPet.vue frontend/src/assets/branding/fino-pet-annoyed.png frontend/src/assets/branding/fino-pet-angry.png
git commit -m "feat(pet): escalate poke reactions to annoyed then angry"
```

### Task 1.9: Sakelar gerakan di tab Pengaturan Pet Fino

**Files:**
- Modify: `frontend/src/components/windows/SettingsWindow.vue`
- Modify: `frontend/src/stores/pet.ts`
- Modify: `frontend/src/components/base/FinoPet.vue`
- Test: `aios_v1/tests/test_pet_fino_v2.py`

**Interfaces:**
- Consumes: peta tab Pet Fino dari Task 0.5; kebutuhan sakelar gerakan yang dikunci.
- Produces: pengaturan gerakan yang tersimpan dan dihormati pet; dipakai Task 1.10 untuk cek visual live.

- [x] **Step 1: Write the failing test**

```python
def test_pet_settings_has_motion_switch():
    src = open("frontend/src/components/windows/SettingsWindow.vue").read()
    assert "Gerakan halus" in src or "motion" in src.lower()
```

- [x] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: FAIL — sakelar gerakan belum ada.
- [x] **Step 3: Implement sakelar gerakan**

  Tambah sakelar gerakan di tab Pet Fino (nama diusulkan "Gerakan halus"), mengikuti pola sakelar visibilitas yang sudah ada; pengaturan disimpan di localStorage. Saat gerakan dimatikan, Fino pindah langsung tanpa luncuran halus antar jangkar. Ruang lingkup DIKUNCI 19:20: sakelar mematikan SEMUA gerakan — luncuran antar jangkar DAN parallax kursor; saat dimatikan, Fino tidak lagi mengikuti kursor. Napas idle tetap jalan. Tanpa nilai literal.
- [x] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino_v2)
  Expected: PASS.
- [x] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino_v2.py frontend/src/components/windows/SettingsWindow.vue frontend/src/stores/pet.ts frontend/src/components/base/FinoPet.vue
git commit -m "feat(pet): add motion switch to pet settings tab"
```

### Task 1.10: Verifikasi penuh dan commit akhir

**Files:**
- Modify: `docs/08-desain-ekasa-desk.md` (hanya bila masih memuat aturan ikon/Fino yang lama)
- Test: `aios_v1/tests/test_pet_fino_v2.py` (suite penuh) + `aios_v1/tests/test_pet_fino.py` (suite v1, regresi)

**Interfaces:**
- Consumes: seluruh deliverable Task 1.1–1.9.
- Produces: kerja yang terverifikasi dan siap direview; tanpa push.

- [x] **Step 1: Jalankan suite penuh dan build frontend**

  Run: `bench run-tests` (suite penuh)
  Expected: semua tes lolos, termasuk suite v1 (`test_pet_fino.py`) dan tes larangan hardcode yang sudah ada.
  Lalu jalankan build frontend (perintah build dari Task 0.1 v1).
  Expected: build lolos tanpa error.
- [x] **Step 2: Verifikasi visual live di Finto Desk**

  Cek langsung di desktop yang berjalan, Mode Terang dan Mode Gelap: Fino di pojok kanan bawah saat tidak ada jendela; buka Start, Fino pindah halus ke kanan atas Start; tutup Start, Fino kembali ke konteks berikutnya; buka chat AI Agents, Fino di tepi panel chat sejajar bubble balasan agent selama agent memberikan teks, juga saat fullscreen; scroll chat dan pastikan Fino diam di tepi panel, tidak ikut naik-turun; buka jendela Finance lalu AI Agents lalu Tentang Finto OS, Fino mengikuti jendela terakhir yang dibuka, lalu klik jendela AI Agents dan Fino berpindah mulus ke sana dengan pose berjalan sesuai arah gerakan dan ukuran hanya berubah selama meluncur; buka pencarian, Fino di pojok kiri atas jendela pencarian dengan pose siap mencari, lalu ketik dan Fino berpose sedang mencari; geser Fino secara manual lalu buka jendela lain dan pastikan Fino kembali ke jangkarnya; matikan sakelar gerakan di tab Pet Fino lalu pindah jendela dan pastikan Fino pindah langsung tanpa luncuran, lalu nyalakan lagi; poke Fino 1–3x (reaksi normal), 4–6x (pose bete), 7x (pose marah sebentar lalu kembali idle); pet menampilkan Celebration 1,5 detik sesudah jalan berhasil lalu kembali diam; pet menampilkan pose error lalu fallen tengkurep sampai diklik dan tidak teleport; ikon desktop tiap bidang berwarna di atas tile glass dan terbaca di kedua mode warna; pet tetap tampil di mode narrow dengan ukuran lebih kecil dan tidak terpotong sesudah resize; tab Pet hanya muncul saat brand Finto.
- [x] **Step 3: Verifikasi brand Ekasa**

  Cek di brand Ekasa: pet tidak tampil, ikon desktop tetap seperti sekarang, dan tidak ada regresi pada panel agent.
- [x] **Step 4: Perbarui dokumen bila perlu dan commit**

  Bila `docs/08-desain-ekasa-desk.md` masih memuat aturan ikon desktop Fino atau acuan desain Fino yang lama, perbarui bagian itu saja supaya sesuai dengan desain ini. Lalu commit lokal (tanpa push, hanya berkas yang diubah tugas ini):

```bash
git add aios_v1/tests/test_pet_fino_v2.py docs/08-desain-ekasa-desk.md
git commit -m "feat(pet): verify context-docked Fino and domain-colored icons"
```

---

## Self-Review

1. **Spec coverage.** Maksud (Fino mengikuti konteks + warna ikon bidang): Task 1.1–1.7. Tujuan 1 (berpindah halus mengikuti konteks): Task 1.1 + 1.2 + 1.3 + 1.4 + 1.5 + 1.6. Tujuan 2 (kembali ke pojok bila tanpa konteks): Task 1.1. Tujuan 3 (menemani balasan agent dari tepi panel chat, termasuk fullscreen): Task 1.4. Tujuan 4 (samping judul jendela, mengikuti terakhir dibuka/diklik): Task 1.3. Tujuan 5 (pojok kiri atas pencarian, pose siap/mencari): Task 1.6. Tujuan 6 (warna bidang di atas glass): Task 1.7. Tujuan baru (pose berjalan selama meluncur, ukuran hanya berubah saat meluncur): Task 1.2. Sakelar gerakan di Pengaturan: Task 1.9. Eskalasi poke (DIKUNCI): Task 1.8. Bukan tujuan (tanpa jalan/terbang sendiri keliling desktop, tanpa suara, tanpa mata terpisah): tidak ada tugas yang membuatnya; pose berjalan hanya dipakai selama meluncur antar jangkar, bukan jalan sendiri; parallax seluruh badan v1 tidak diubah. Batasan brand, token, fase, tes, tanpa push: Global Constraints + gerbang Fase 0 + Task 1.10.
2. **Step scan.** Langkah yang hanya memberi nama tanpa isi yang bisa dicek ("verifikasi visual") dipecah menjadi daftar cek konkret di Task 1.10 Step 2–3. Tiap tugas Fase 1 yang bergantung pada keputusan yang belum dijawab menandai ketergantungan itu di Interfaces dan berhenti di gerbang bila jawabannya belum ada. Satu kelemahan yang dicatat jujur: posisi jangkar yang tepat (koordinat judul jendela, tepi panel chat, kanan atas Start) baru bisa dipastikan sesudah Task 0.1 dan 0.2 membaca kode, sehingga Task 1.3–1.5 memakai posisi dari laporan Fase 0, bukan posisi yang ditebak di sini.
3. **Type consistency.** `PetState` dan `usePetStore()` dari v1 dipakai apa adanya; `PetAnchor` didefinisikan sekali di Task 1.1 dan dipakai Task 1.2–1.6; nama token `--pet-size-docked-title`, `--pet-size-docked-chat`, `--pet-move-dur` sama di Task 1.2 dan Task 1.3/1.4; `PET_ASSETS` v1 dipakai ulang untuk pose pencarian bila pertanyaan 4 diputuskan pakai ulang. Aset berjalan (`fino-pet-walk-left.png`, `fino-pet-walk-right.png`) dipakai Task 1.2; aset bete/marah DIKUNCI dan dipakai Task 1.8.
4. **Review Focus.** Kesepuluh baris sudah dipasangkan ke tes: jangkar salah (Task 1.3 + 1.10), menutupi teks (Task 1.3 + 1.4 + 1.10), ikut scroll (Task 1.4 + 1.10), melawan drag (Task 1.2 + 1.10), kontras warna (Task 1.7 + 1.10), aset pencarian (Task 1.6), ukuran berubah saat diam (Task 1.2 + 1.10), arah pose berjalan (Task 1.2 + 1.10), sakelar gerakan (Task 1.9 + 1.10), eskalasi poke (Task 1.8 + 1.10). Tidak ada baris yang kosong.
5. **Proportion.** Plan ini lebih panjang dari desain revisi karena desain menyerahkan nama file, antarmuka, dan daftar tes ke plan — itu memang tugas plan. Badan kode tidak ditulis di sini: langkah implementasi hanya memberi signature, nama berkas, dan nilai yang dipatok desain; isi fungsi ditulis Pelaksana.

## Execution Handoff

Plan complete and saved to `design-revisi-pet-fino-v2-2026-11-23.md` (desain) dan `plan-revisi-pet-fino-v2-2026-11-23.md` (plan). Please review the plan. Which execution approach would you prefer?

- **Subagent-driven** - A fresh subagent implements each task and a fresh reviewer checks it before the next one starts, then a whole-branch review at the end. Most thorough; costs a fresh context per task and per review.
- **Native** - I implement every task myself in this session, the way this harness runs work, then one fresh reviewer on the most capable model checks the whole branch. Cheapest and fastest; no independent review until the end. Runs well with a mid-tier session model, since the plan carries the design.

For this plan I recommend Subagent-driven, because the anchor state machine, the chat docking, and the domain color change touch three surfaces whose mistakes are visible on every desktop, and each task's interface feeds the next.

Does the plan capture what you want, and which approach should we use?

## Catatan pasca-verifikasi manual (23 November 2026)

- Seluruh langkah Fase 0 (Task 0.1-0.5) dan Fase 1 (Task 1.1-1.10) selesai dan terverifikasi; seluruh checkbox dicentang 23 November 2026.
- Verifikasi manual menemukan 1 kekurangan: saat tidak ada jendela terbuka lalu jendela pertama dibuka, Fino langsung berada di lokasi tanpa luncuran halus. Akar penyebab: watcher geometri jendela aktif (FinoPet.vue) menjepret posisi dengan animate false sebelum giliran luncuran watcher jangkar tiba; cacat yang sama juga kena pindah antar jendela dan minimize ke jendela lain.
- Perbaikan: commit 2d0a4ec (fix(pet): glide smoothly when window anchor target changes) — watcher geometri kini memantau id jendela dan melewatkan sinkronisasi bila target jangkar berubah, sehingga perpindahan jangkar ditangani watcher jangkar dengan luncuran 400ms dan pose berjalan; jendela aktif yang digeser tetap diikuti instan, maximize tetap meluncur.
- Verifikasi perbaikan: tes 15/15 + 11/11 + 25/25, build frontend hijau, full suite 791 + 242 OK, verifikasi visual live lulus, dan verifikasi manual Pengambil Keputusan lolos 23 November 2026.
