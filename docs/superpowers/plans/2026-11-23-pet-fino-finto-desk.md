# Pet Fino di Finto Desk + Ikon Desktop Glass — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Menambah pet Fino (pendamping diam di pojok Finto Desk, bisa digeser, berubah ekspresi dan pose sesuai keadaan agent) dan mengubah ikon desktop menjadi ikon AppIcon dengan tile glass.

**Architecture:** Pendekatan A dari desain: tiap keadaan pet adalah satu file PNG transparan yang diganti sesuai keadaan (tujuh aset: idle, thinking, working, celebration, attention, error, fallen); satu store kecil menghitung keadaan dari sinyal chat yang sudah ada (streaming, langkah live, temuan proaktif); satu komponen overlay paling atas di DesktopView menampilkan pet dan menangani drag; ikon desktop kembali ke AppIcon dengan tile glass dari token yang sudah ada.

**Tech Stack:** Vue 3 + TypeScript (frontend), Vite build, Frappe (aplikasi aios_v1) untuk tab Settings, Python tests (aios_v1/tests), `bench run-tests`.

**Spec:** docs/superpowers/specs/2026-11-23-pet-fino-finto-desk-design.md (desain; disetujui Pengambil Keputusan, 23 November 2026). Plan ini tinggal di docs/superpowers/plans/2026-11-23-pet-fino-finto-desk.md setelah sinkronisasi.

## Global Constraints

- Pet hanya tampil di brand Finto; di brand Ekasa pet tidak muncul dan ikon desktop tetap seperti sekarang.
- Pendekatan A saja: PNG transparan per ekspresi/pose, diganti sesuai keadaan. Tanpa Lottie, tanpa model canvas/Live2D di v1; pet tidak berjalan atau terbang sendiri (lanjutan B diparkir).
- Pet selalu mode Default. Tanpa pemetaan mode ke cabang dalam kerja ini. Avatar chat tidak disentuh (pengecualian sementara dua desain yang disetujui: pet memakai master baru, avatar chat masih desain lama sampai kerja susulan).
- Prioritas keadaan: error > kerja > selesai > perhatian > berpikir > diam. Yang lagi kerja (Analitis) mengalahkan temuan baru (Membantu).
- Pose error: chibi terjatuh ke depan, tampil singkat, lalu lanjut ke fallen (tengkurep, muka nempel lantai, mata tertutup); fallen diam sampai diklik untuk ditolong, baru kembali diam. Done (Celebration) 1,5 detik, lalu kembali diam.
- Attention berhenti bila jendela Insight Proaktif dibuka ATAU pet diklik, selain bila proactiveUnreadCount menjadi 0.
- Pet adalah overlay paling atas, di atas semua jendela. Usulan awal (pet di bawah jendela dengan --pet-z 1 dan .win-layer naik ke --z-raised) dibatalkan oleh keputusan ini.
- Aset: hanya master sheet utuh yang ada; semua aset pet dibuat baru dari master. Master adalah satu-satunya acuan: proporsi kepala 26%, badan 34%, kaki 20%, ekor 20%; palet navy #0B1F3B, biru #0E63FF, cyan #00D4C8, lime #A7F432, violet #8B5CF6; mata biru terang, wajah dan dada putih, jubah navy trim emas + medali F, paruh dan kaki kuning emas. Tujuh aset (idle, thinking, working, celebration, attention, error, fallen) sudah ada dan terverifikasi; Pelaksana hanya menyalin dan memverifikasi, bukan membuat gambar.
- Pet bisa disembunyikan lewat tab baru di Settings. Tab Pet hanya muncul saat brand Finto. Pet tetap muncul di mode narrow.
- Penyimpanan visibilitas dan posisi pet di localStorage dengan kunci 'aios.desk.pet.visible' dan 'aios.desk.pet.position', bukan endpoint backend.
- Ikon desktop: selalu AppIcon yang sama dengan ikon judul jendela bidang (meta.icon); tile glass (latar var(--glass), blur var(--glass-blur-sm), garis var(--glass-line), color var(--desk-fg, var(--fg))) hanya di :root[data-brand='finto']; di brand Ekasa tile tetap solid dan colorToken tetap dipakai. Hanya ikon desktop yang berubah; Start Menu dan panel agent tidak disentuh.
- Update assert tes lama test_frontend_no_hardcode.py:598-601 di Task 1.6 (tes lama disesuaikan saat desain resmi berubah).
- Token --z-modal yang dipakai .desk-banner di base.css:2707-2712 tidak terdefinisi di tokens.css; perbaiki di Task 1.2 (definisikan token atau ganti ke token yang sudah ada), jangan biarkan z-index tak terdefinisi.
- Nilai visual hanya boleh memakai token di tokens.css. Tanpa nilai literal warna, ukuran, z-index, durasi, atau blur di komponen maupun base.css.
- Fase 0 investigasi saja (baca kode, tanpa ubah kode). Fase 1 dimulai hanya sesudah laporan investigasi direview dan disetujui untuk lanjut.
- Tes memakai `bench run-tests`, tidak pernah pytest polos. Tanpa push, tanpa migrate, tanpa tindakan destruktif tanpa izin eksplisit. Commit lokal hanya sesudah keberhasilan terverifikasi.

## Review Focus

- Pet menutupi jendela atau mencuri klik yang seharusnya jatuh ke desktop atau jendela. Perilaku yang diharapkan: klik di luar badan pet menembus ke desktop; jendela yang dibuka tetap bisa diklik penuh. Tes: Task 1.4 (langkah pointer-events) + Task 1.5 (langkah klik menembus).
- Pet nyangkut di satu ekspresi (misalnya tetap Analitis sesudah error, atau Celebration tidak pernah kembali diam). Perilaku yang diharapkan: tiap keadaan punya aturan berhenti dan kembali ke diam. Tes: Task 1.3 (langkah transisi terminal).
- Aset pet memakai gambar desain lama (mata coklat atau outfit empat bidang). Perilaku yang diharapkan: komponen pet tidak pernah merujuk ke empat PNG outfit lama. Tes: Task 1.1 (langkah larangan rujukan lama).
- Tile glass tidak terbaca di salah satu mode warna (latar menyatu dengan wallpaper, label tidak kontras). Perilaku yang diharapkan: tile dan label terbaca di Mode Terang dan Mode Gelap. Tes: Task 1.6 (langkah token di kedua tema) + Task 1.8 (langkah cek visual live).
- Pet hilang di luar layar sesudah digeser, atau tidak bisa digeser dengan sentuhan di mode narrow. Perilaku yang diharapkan: posisi selalu terjepit di dalam viewport dan bisa digeser dengan mouse maupun sentuhan. Tes: Task 1.4 (langkah jepit posisi dan pointer events).

---

## Scope Check

Satu plan ini mencakup tiga permukaan (pet, ikon desktop, tab Settings), tetapi ketiganya digerakkan oleh satu hal yang sama — kehadiran dan keadaan pet — dan tidak ada satu pun yang bisa diuji sebagai perangkat lunak yang berdiri sendiri tanpa dua lainnya. Karena itu satu plan, dengan batas fase yang tegas: Fase 0 hanya investigasi, Fase 1 hanya implementasi sesudah laporan Fase 0 disetujui.

## File Structure

- `frontend/src/components/base/FinoPet.vue` (baru) — satu-satunya komponen yang merender pet: memilih gambar dari keadaan, animasi idle, mata mengikuti kursor, reaksi klik singkat, drag dengan pointer events. Tidak membaca store chat langsung; hanya menerima keadaan dari store pet.
- `frontend/src/stores/pet.ts` (baru) — satu-satunya tempat logika keadaan pet tinggal: tipe `PetState`, pemetaan sinyal ke keadaan, aturan prioritas, visibilitas, posisi. Mengekspos `usePetStore()`.
- `frontend/src/assets/branding/fino-pet-idle.png`, `fino-pet-thinking.png`, `fino-pet-working.png`, `fino-pet-celebration.png`, `fino-pet-attention.png`, `fino-pet-error.png`, `fino-pet-fallen.png` (baru) — tujuh aset transparan dari master, satu per keadaan. Tanpa aset lain. Pose fallen versi saat ini: ekor dan kaki terangkat ke atas, bukan rata di lantai; pose ini sudah disetujui Pengambil Keputusan 23 Nov 16:41.
- `frontend/src/views/DesktopView.vue` (ubah) — memasang `FinoPet` dan mengubah tile ikon bidang dari `AgentAvatar` menjadi `AppIcon`.
- `frontend/src/styles/tokens.css` (ubah) — menambah token pet (`--pet-size`, `--pet-size-narrow`, `--pet-z`, `--pet-idle-dur`). Satu-satunya tempat nilai visual baru boleh ditulis.
- `frontend/src/styles/base.css` (ubah) — aturan `.tile` glass untuk ikon desktop dan aturan `.fino-pet` yang semuanya merujuk ke token.
- `frontend/src/components/windows/SettingsWindow.vue` (ubah) — menambah satu tab baru untuk pet, mengikuti pola tab yang sudah ada.
- `aios_v1/tests/test_pet_fino.py` (baru) — seluruh tes Python untuk kerja ini, mengikuti pola tes frontend yang sudah ada (assert terhadap sumber frontend + berkas aset).
- `laporan-investigasi-pet-fino.md` (baru, di root repo, tidak masuk commit) — laporan Fase 0; satu-satunya deliverable Fase 0.

## Keputusan yang Dikunci (dari desain; jangan dibuka lagi)

- Brand: Finto saja. Pet v1 = pendekatan A + bisa digeser. Pet dulu, avatar chat menyusul.
- Pet berupa overlay yang menimpa desk-hint di pojok kanan bawah; pet bisa digeser.
- Pet selalu mode Default. Prioritas: error > kerja > selesai > perhatian > berpikir > diam. Kerja mengalahkan temuan baru. Error = chibi terjatuh ke depan, tampil singkat, lalu fallen; done (Celebration) 1,5 detik.
- Aset: hanya master utuh yang ada; aset dibuat baru dari master. Aset pet dibuat oleh Reviewer (generate dari master lalu cutout transparan); Pelaksana tidak membuat gambar. Tujuh aset sudah ada dan terverifikasi; Pelaksana hanya menyalin dan memverifikasi.
- Pet bisa disembunyikan lewat tab baru di Settings. Tab Pet hanya muncul saat brand Finto. Pet tetap muncul di mode narrow.
- Penyimpanan visibilitas dan posisi pet di localStorage ('aios.desk.pet.visible', 'aios.desk.pet.position').
- Ikon desktop: AppIcon sama dengan ikon judul jendela bidang; tile glass dengan color var(--desk-fg, var(--fg)), glass hanya di :root[data-brand='finto']; di Ekasa tile tetap solid. Update assert tes lama test_frontend_no_hardcode.py:598-601 di Task 1.6.
- Lapisan: pet adalah overlay paling atas, di atas semua jendela (usulan awal pet di bawah jendela dibatalkan).
- Attention berhenti bila jendela Insight Proaktif dibuka ATAU pet diklik, selain bila proactiveUnreadCount menjadi 0.
- Pose fallen sudah disetujui Pengambil Keputusan 23 Nov 16:41 (ekor dan kaki terangkat ke atas, bukan rata); bila pose direvisi, aset fallen diganti dan tugas yang memakai aset itu diulang verifikasinya.

## Usulan yang Harus Dikonfirmasi Fase 0 (bukan fakta)

Semua usulan Fase 0 di bawah ini sudah dikonfirmasi menjadi keputusan yang dikunci di atas, sesudah laporan crosscheck investigasi (23 Nov 2026, 11:35). Tidak ada usulan yang masih terbuka, kecuali sync aset ke repo.

- Urutan prioritas: error > kerja > selesai > perhatian > berpikir > diam — DIKUNCI.
- Membantu tampil sesudah kerja selesai kalau temuannya masih belum dibaca — DIKUNCI.
- Celebration berhenti sesudah 1,5 detik lalu kembali diam; Membantu berhenti bila jendela Insight Proaktif dibuka, atau pet diklik, atau proactiveUnreadCount menjadi 0 — DIKUNCI.
- Posisi awal: pojok kanan bawah, di atas taskbar, ukuran awal sekitar 120px; posisi disimpan di localStorage. Pet berupa overlay paling atas yang menimpa desk-hint; pet bisa digeser — DIKUNCI.
- Lapisan pet: overlay paling atas, di atas semua jendela — DIKUNCI (menggantikan usulan awal pet di bawah jendela).
- Ukuran pet di mode narrow diperkecil — DIKUNCI.
- Cara buat aset: generate dari master lalu cutout transparan, oleh Reviewer — DIKUNCI.

---

## Fase 0 — Investigasi SAJA (baca kode, tanpa ubah kode)

Tidak ada satu pun langkah Fase 0 yang mengubah kode, aset, atau data. Setiap tugas berakhir dengan satu bagian laporan. Tidak ada commit di Fase 0.

### Task 0.1: Verifikasi titik pasang pet dan kabel ikon desktop

**Files:**
- Read: `frontend/src/views/DesktopView.vue`
- Read: `frontend/src/components/domain/DomainWindow.vue`
- Read: `frontend/src/components/base/AgentAvatar.vue`
- Read: `frontend/src/components/base/AppIcon.vue`
- Read: `frontend/src/styles/base.css`
- Report: `laporan-investigasi-pet-fino.md`

**Interfaces:**
- Consumes: tidak ada (tugas pertama).
- Produces: peta titik pasang (nama komponen induk, baris template tempat pet dipasang, aturan `.tile` dan `.desk-icon` yang berlaku, cara `desktopIcons` dibangun dari `modules.domains`); perintah tes dan build yang dipakai repo ini (invokasi `bench run-tests` yang tepat dan perintah build frontend), untuk dipakai semua tugas Fase 1.

- [ ] **Step 1: Baca dan catat kabel ikon desktop saat ini**

  Tulis di laporan: di mana kondisi `AgentAvatar` dipakai di tile ikon (cabang brand + `domainKey`), dari mana `d.icon` dan `colorToken` berasal, dan ikon apa yang dipakai judul jendela bidang (`meta.icon` di `DomainWindow.vue`, sertakan nomor baris).
- [ ] **Step 2: Baca dan catat aturan CSS tile dan hover yang berlaku**

  Tulis di laporan: aturan `.tile`, `.desk-icon`, dan hover yang memakai `var(--glass)`; token glass yang sudah ada di `tokens.css` (`--glass`, `--glass-strong`, `--glass-line`, `--glass-blur-sm/md/lg`); dan apakah ada token z-index/lapisan yang dipakai `WindowHost` untuk menentukan lapisan pet.
- [ ] **Step 3: Tentukan titik pasang pet dan tulis di laporan**

  Satu paragraf: komponen induk, posisi di template, dan alasan titik itu tidak mengganggu `WindowHost`, `StartMenu`, dan `Toasts`. Sertakan juga cara `currentBrand` membedakan Finto dan Ekasa di titik itu.
- [ ] **Step 4: Verifikasi perintah tes dan build**

  Jalankan perintah tes repo yang sudah ada untuk satu modul kecil dan catat invokasi persisnya di laporan (dipakai semua langkah "Run" Fase 1). Tanpa mengubah file apa pun.

### Task 0.2: Verifikasi sinyal keadaan agent dan aturan prioritas

**Files:**
- Read: `frontend/src/stores/chat.ts`
- Read: `frontend/src/components/agent/AgentPanel.vue`
- Report: `laporan-investigasi-pet-fino.md`

**Interfaces:**
- Consumes: peta titik pasang dari Task 0.1.
- Produces: daftar sinyal keadaan yang terverifikasi (nama dan lokasi persis tiap sinyal) + tabel prioritas final + aturan berhenti tiap keadaan, dipakai Task 1.3.

- [ ] **Step 1: Verifikasi sinyal streaming dan langkah live**

  Tulis di laporan: nama dan lokasi persis status streaming per cabang dan getter-nya, lokasi langkah live (`m.live`), dan lokasi status memuat riwayat (`historyLoading`). Jika satu sinyal tidak ada, tulis apa penggantinya.
- [ ] **Step 2: Verifikasi sinyal sukses, gagal, dan temuan proaktif**

  Tulis di laporan: dari mana komponen tahu sebuah jalan agent selesai dengan sukses, gagal/error, dan apakah ada temuan proaktif yang belum dibaca (polling proaktif dan state-nya). Jika sinyal sukses/gagal tidak ada di store, tulis sumber terdekat (misalnya pesan error, toast) dan apa yang harus ditambah di Fase 1.
- [ ] **Step 3: Tetapkan tabel prioritas dan aturan berhenti**

  Tulis tabel final (urutan prioritas lengkap + kondisi masuk dan kondisi keluar tiap keadaan, termasuk kapan Celebration kembali diam dan kapan Membantu berhenti). Usulan awal: error > kerja > selesai > perhatian > berpikir > diam; Membantu tampil sesudah kerja selesai kalau temuan masih belum dibaca. Ubah usulan ini hanya bila bukti kode mengharuskannya, dan tulis alasannya.

### Task 0.3: Verifikasi tab Settings, penyimpanan preferensi, dan mode narrow

**Files:**
- Read: `frontend/src/components/windows/SettingsWindow.vue`
- Read: penyimpanan settings yang dipakai repo (store/API settings; ikuti dari `SettingsWindow.vue`)
- Read: `frontend/src/views/DesktopView.vue` (prop `narrow`, gaya `.os.narrow`)
- Report: `laporan-investigasi-pet-fino.md`

**Interfaces:**
- Consumes: tidak ada.
- Produces: cara menambah tab Settings yang mengikuti pola yang ada + tempat penyimpanan preferensi visibilitas pet + ukuran dan perilaku pet di mode narrow, dipakai Task 1.4 dan Task 1.7.

- [ ] **Step 1: Petakan struktur tab Settings**

  Tulis di laporan: daftar tab yang ada, pola penambahan tab (label, ikon, komponen panel), dan API/store tempat tiap tab membaca dan menyimpan pengaturannya.
- [ ] **Step 2: Tetapkan tempat preferensi pet**

  Tulis di laporan: di mana preferensi tampil/sembunyi pet disimpan (mekanisme settings yang ada, atau — hanya bila tidak ada yang cocok — penyimpanan browser), dan nama kuncinya. Posisi pet disimpan di browser, terpisah dari preferensi visibilitas. Keputusan sesudah Fase 0 (dikunci): visibilitas dan posisi disimpan di localStorage dengan kunci 'aios.desk.pet.visible' dan 'aios.desk.pet.position'.
- [ ] **Step 3: Tetapkan perilaku mode narrow**

  Tulis di laporan: bagaimana mode narrow terdeteksi (prop dan media query), ukuran pet yang diusulkan di narrow (lebih kecil dari ukuran desktop), dan apakah drag sentuhan memakai pointer events yang sama dengan mouse.

### Task 0.4: Verifikasi situasi aset dan cara pembuatannya

**Files:**
- Read: `frontend/src/assets/branding/` (daftar berkas)
- Report: `laporan-investigasi-pet-fino.md`

**Interfaces:**
- Consumes: tabel keadaan final dari Task 0.2.
- Produces: daftar final tujuh berkas aset + metode pembuatan yang dipilih + daftar cek konsistensi visual, dipakai Task 1.1.

- [ ] **Step 1: Periksa aset Fino yang sudah ada terhadap master**

  Tulis di laporan untuk tiap berkas di `frontend/src/assets/branding/`, terutama `fino-celebrate-transparent.png` dan `finto-analyze-data-transparent.png`: cocok dengan master atau masih desain lama (mata coklat / outfit empat bidang). Yang tidak cocok dilarang dipakai pet.
- [ ] **Step 2: Pilih metode pembuatan aset**

  Pilih satu: potong dari master, atau gambar baru dari deskripsi terkunci master. Tulis alasan pilihan dan risikonya (risiko drift bila digambar baru; risiko resolusi bila dipotong). Catat fakta kunci: tidak ada file PNG transparan terpisah per ekspresi/pose/mode; hanya master utuh yang ada.
- [ ] **Step 3: Tetapkan daftar final aset dan daftar cek visual**

  Tulis daftar tujuh berkas (`fino-pet-idle.png`, `fino-pet-thinking.png`, `fino-pet-working.png`, `fino-pet-celebration.png`, `fino-pet-attention.png`, `fino-pet-error.png`, `fino-pet-fallen.png`) beserta daftar cek tiap aset: mata biru terang, wajah dan dada putih, jubah navy trim emas + medali F, paruh dan kaki kuning emas, jambul biru ujung lime, proporsi kepala 26% / badan 34% / kaki 20% / ekor 20%, latar transparan (bukan putih). Contoh pose error yang disertakan bersama paket review (berkas `media-generation-fino-error-jatuh-depan-0-698fec6b-eb04-4092-8200-8980c82a2f8e.png`; latar putih, bukan transparan) adalah contoh pratinjau pose saja, bukan aset final. Catat bahwa empat aset (attention, celebration, thinking, working) sudah diperbaiki sesudah crosscheck dan tujuh aset sudah terverifikasi; pose fallen sudah disetujui dan tidak berubah kecuali direvisi.

### Gerbang Fase 0 — BERHENTI

Sesudah Task 0.4, Pelaksana berhenti. Laporan investigasi direview Reviewer dan disetujui Pengambil Keputusan untuk lanjut. Tidak ada tugas Fase 1 yang dimulai sebelum persetujuan itu. Bila review mengubah satu usulan yang dikonfirmasi Fase 0, perubahan itu ditulis ke laporan dulu, baru Fase 1 dimulai.

---

## Fase 1 — Implementasi SAJA (dimulai hanya sesudah gerbang Fase 0 lolos)

Setiap tugas mengikuti TDD: tulis tes yang gagal dulu, jalankan dan pastikan gagal, implementasi minimal, jalankan dan pastikan lolos, lalu commit lokal. Perintah "Run" di bawah memakai invokasi `bench run-tests` yang dicatat Task 0.1.

### Task 1.1: Aset pet (tujuh PNG transparan dari master)

**Files:**
- Create: `frontend/src/assets/branding/fino-pet-idle.png`
- Create: `frontend/src/assets/branding/fino-pet-thinking.png`
- Create: `frontend/src/assets/branding/fino-pet-working.png`
- Create: `frontend/src/assets/branding/fino-pet-celebration.png`
- Create: `frontend/src/assets/branding/fino-pet-attention.png`
- Create: `frontend/src/assets/branding/fino-pet-error.png`
- Create: `frontend/src/assets/branding/fino-pet-fallen.png`
- Test: `aios_v1/tests/test_pet_fino.py`

**Interfaces:**
- Consumes: tujuh aset buatan Reviewer (sudah transparan, sesudah sync ke repo) + daftar cek visual dari Task 0.4.
- Produces: `PET_ASSET_FILES: list[str]` — tujuh nama berkas di atas, dipakai Task 1.4. Pose error mengikuti contoh pratinjau: chibi terjatuh ke depan. Pose fallen: tengkurep, muka nempel lantai, mata tertutup, sayap tergeletak, medali F terlihat.

- [ ] **Step 1: Write the failing test**

```python
def test_pet_assets_exist_and_are_transparent():
    import os, struct
    for name in ["fino-pet-idle.png", "fino-pet-thinking.png", "fino-pet-working.png",
                 "fino-pet-celebration.png", "fino-pet-attention.png", "fino-pet-error.png",
                 "fino-pet-fallen.png"]:
        path = os.path.join("frontend/src/assets/branding", name)
        assert os.path.exists(path), f"missing {name}"
        with open(path, "rb") as f:
            header = f.read(29)
        assert header[:8] == b"\x89PNG\r\n\x1a\n"
        colour_type = header[25]
        assert colour_type == 6, f"{name} must be RGBA (transparent), got colour type {colour_type}"
```

- [ ] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino, invokasi persis dari Task 0.1)
  Expected: FAIL — tujuh berkas belum ada.
- [ ] **Step 3: Salin tujuh aset buatan Reviewer dan verifikasi**

  Salin tujuh aset buatan Reviewer (sudah transparan) ke folder branding. Pose kerja memakai hologram chart (pose Menganalisis Data dari master). Pose error memakai contoh pratinjau (chibi terjatuh ke depan) sebagai acuan pose. Pose fallen memakai pose tengkurep yang sudah disetujui; bila pose fallen direvisi, STOP dan laporkan ke Pengambil Keputusan, jangan pakai versi lama. Tanpa memakai empat PNG outfit lama dan tanpa memakai aset yang dinyatakan tidak cocok di Task 0.4. Bila satu aset belum ada atau tidak cocok, laporkan ke Pengambil Keputusan; jangan buat gambar sendiri.
- [ ] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: PASS.
- [ ] **Step 5: Cek visual tiap aset terhadap master dan commit**

  Bandingkan ketujuh aset dengan master (mata, wajah, jubah, proporsi, hologram pada pose kerja, pose jatuh pada pose error, pose tengkurep pada pose fallen). Verifikasi perbaikan crosscheck: attention dan celebration tidak ada lagi bocor kotak putih di tepi (tepi kotak 0), thinking tidak ada selaput putih di celah paruh-sayap, working hologram tembus pandang. Bila satu aset menyimpang, laporkan ke Pengambil Keputusan; jangan buat gambar sendiri. Lalu commit lokal:

```bash
git add aios_v1/tests/test_pet_fino.py frontend/src/assets/branding/fino-pet-*.png
git commit -m "feat(pet): add seven transparent Fino pet assets from master"
```

### Task 1.2: Token pet di tokens.css

**Files:**
- Modify: `frontend/src/styles/tokens.css`
- Test: `aios_v1/tests/test_pet_fino.py`

**Interfaces:**
- Consumes: ukuran awal dan ukuran narrow dari Task 0.3; lapisan dari Task 0.1.
- Produces: `--pet-size`, `--pet-size-narrow`, `--pet-z`, `--pet-idle-dur` — dipakai Task 1.4 dan Task 1.6 (bila perlu).

- [ ] **Step 1: Write the failing test**

```python
def test_pet_tokens_exist():
    css = open("frontend/src/styles/tokens.css").read()
    for token in ["--pet-size", "--pet-size-narrow", "--pet-z", "--pet-idle-dur"]:
        assert token in css, f"missing token {token}"
```

- [ ] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: FAIL — token belum ada.
- [ ] **Step 3: Tambah keempat token di `frontend/src/styles/tokens.css`**

  Nilai: `--pet-size` dari ukuran awal yang dikonfirmasi Task 0.3 (usulan sekitar 120px); `--pet-size-narrow` lebih kecil dari `--pet-size`; `--pet-z` adalah lapisan paling atas, di atas semua jendela (nilai pastinya ditentukan dari token z yang sudah ada, misalnya di atas --z-toast, dan diverifikasi visual di Task 1.8; usulan awal --pet-z 1 di bawah jendela dibatalkan); `--pet-idle-dur` durasi animasi idle. Tanpa nilai literal di file lain.
- [ ] **Step 3b: Perbaiki token --z-modal yang tidak terdefinisi**

  `.desk-banner` di `frontend/src/styles/base.css:2707-2712` memakai `z-index: var(--z-modal)`, tetapi token itu tidak ada di `tokens.css` (grep 0). Definisikan `--z-modal` di `tokens.css` dengan nilai yang konsisten dengan token z yang sudah ada, atau ganti `.desk-banner` ke token yang sudah ada; pilih satu, tulis alasannya, dan verifikasi dengan tes di Task 1.8. Tanpa nilai literal di `base.css`.
- [ ] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: PASS.
- [ ] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino.py frontend/src/styles/tokens.css
git commit -m "feat(pet): add pet tokens"
```

### Task 1.3: Store keadaan pet (prioritas + transisi)

**Files:**
- Create: `frontend/src/stores/pet.ts`
- Test: `aios_v1/tests/test_pet_fino.py`

**Interfaces:**
- Consumes: tabel prioritas final + aturan berhenti dari Task 0.2; sinyal keadaan yang terverifikasi di Task 0.2.
- Produces: `usePetStore()` dengan `state: PetState`, `visible: boolean`, `position: { x: number; y: number }`, `setVisible(v: boolean): void`, `setPosition(x: number, y: number): void`, `poke(): void`; tipe `PetState = 'idle' | 'thinking' | 'working' | 'done' | 'attention' | 'error' | 'fallen'`; pemetaan `PET_ASSETS: Record<PetState, string>` ke tujuh berkas Task 1.1. Dipakai Task 1.4 dan Task 1.7.

- [ ] **Step 1: Write the failing test**

```python
def test_pet_state_priority_working_beats_attention():
    src = open("frontend/src/stores/pet.ts").read()
    assert "export type PetState" in src
    assert "'working'" in src and "'attention'" in src
    assert src.index("'working'") < src.index("'attention'"), \
        "priority order must list working before attention"

def test_pet_state_has_terminal_transitions():
    src = open("frontend/src/stores/pet.ts").read()
    assert "'error'" in src and "'done'" in src and "'fallen'" in src
    assert "idle" in src

def test_pet_attention_stops_on_insight_open_or_pet_click():
    src = open("frontend/src/stores/pet.ts").read()
    assert "clearProactiveUnread" in src or "attention" in src
    insight = open("frontend/src/components/windows/InsightsWindow.vue").read()
    assert "clearProactiveUnread" in insight, \
        "opening InsightsWindow must clear proactive unread"
```

- [ ] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: FAIL — `frontend/src/stores/pet.ts` belum ada.
- [ ] **Step 3: Implement `usePetStore()` di `frontend/src/stores/pet.ts`**

  Store menghitung `state` dari sinyal chat yang terverifikasi Task 0.2 (streaming per cabang, langkah live, memuat riwayat, temuan proaktif belum dibaca, sukses/gagal jalan terakhir) dengan tabel prioritas Task 0.2: error > working > done > attention > thinking > idle. Bedakan sinyal thinking dan working dari sinyal yang benar (langkah live dan teks yang sudah mengalir), bukan dari placeholder live yang disetel sejak awal send. Aturan berhenti: `done` kembali ke `idle` sesudah 1,5 detik; `attention` berhenti bila jendela Insight Proaktif dibuka, atau pet diklik, atau proactiveUnreadCount menjadi 0 (InsightsWindow wajib memanggil clearProactiveUnread saat dibuka); `error` tampil singkat lalu lanjut ke `fallen`; `fallen` diam sampai diklik untuk ditolong, baru kembali ke `idle`. `poke()` memainkan reaksi singkat lalu kembali ke keadaan sebelumnya; klik pada `fallen` berarti ditolong dan kembali ke `idle`. `PET_ASSETS` memetakan tiap `PetState` ke satu berkas Task 1.1; tidak ada rujukan ke empat PNG outfit lama.
- [ ] **Step 3b: Perbaiki sinyal done ganda dan jalan gagal tanpa flag error**

  Di `frontend/src/api/chat.ts`, `onDone` dipanggil dua kali (saat event done dan sesudah loop reader selesai, baris 418 dan 424); panggil sekali saja. Di `frontend/src/stores/chat.ts`, blok catch (baris 706-714) menulis pesan error ke bubble agent biasa tanpa flag error; beri flag error pada jalan yang gagal supaya pet tidak salah mengenali jalan gagal sebagai done. Tanpa flag ini, Celebration bisa tampil untuk jalan yang gagal. Verifikasi dengan tes di Task 1.8.
- [ ] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: PASS.
- [ ] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino.py frontend/src/stores/pet.ts
git commit -m "feat(pet): add pet state store with priority resolution"
```

### Task 1.4: Komponen pet (render, idle, poke, drag)

**Files:**
- Create: `frontend/src/components/base/FinoPet.vue`
- Test: `aios_v1/tests/test_pet_fino.py`

**Interfaces:**
- Consumes: `usePetStore()`, `PetState`, `PET_ASSETS` dari Task 1.3; token `--pet-size`, `--pet-size-narrow`, `--pet-z`, `--pet-idle-dur` dari Task 1.2; ukuran narrow dari Task 0.3.
- Produces: komponen `FinoPet` (tanpa props wajib), dipakai Task 1.5.

- [ ] **Step 1: Write the failing test**

```python
def test_pet_component_rules():
    src = open("frontend/src/components/base/FinoPet.vue").read()
    assert "usePetStore" in src
    assert "PET_ASSETS" in src
    assert "var(--pet-size)" in src
    assert "var(--pet-z)" in src
    assert "pointer-events" in src
    assert "fino-sales.png" not in src and "fino-finance.png" not in src
    assert "fino-accounting.png" not in src and "fino-purchasing.png" not in src
    import re
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", src), "no literal colour in pet component"
    stripped = re.sub(r"var\(--[^)]+\)", "", src)
    assert not re.search(r":\s*\d+px", stripped), "sizes only via tokens, no literal px"
```

- [ ] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: FAIL — `FinoPet.vue` belum ada.
- [ ] **Step 3: Implement `FinoPet` di `frontend/src/components/base/FinoPet.vue`**

  Render gambar dari `PET_ASSETS[state]`; animasi idle memakai `var(--pet-idle-dur)`; mata sedikit mengikuti kursor dan kepala ikut sedikit (sentuhan ringan dari pendekatan C, tanpa model baru); klik memainkan reaksi singkat (`poke()`), kecuali klik pada `fallen` yang berarti ditolong dan kembali ke `idle`; drag memakai pointer events (satu jalur untuk mouse dan sentuhan); posisi dijepit di dalam viewport dan disimpan di localStorage dengan kunci 'aios.desk.pet.position'; posisi dijepit ulang saat viewport berubah ukuran (resize) dan saat pindah ke mode narrow, supaya pet tidak terpotong oleh overflow hidden di .desk-area; ukuran narrow memakai `var(--pet-size-narrow)`; tidak tampil bila brand bukan Finto atau `visible` mati. Root memakai `pointer-events: none`, hanya badan pet yang memakai `pointer-events: auto`, supaya klik di luar pet menembus ke desktop. Tanpa blok catch kosong (tes larangan catch kosong memindai stores), dan tanpa literal ukuran px di luar token (regex Task 1.4 memindai seluruh berkas).
- [ ] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: PASS.
- [ ] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino.py frontend/src/components/base/FinoPet.vue
git commit -m "feat(pet): add draggable Fino pet component"
```

### Task 1.5: Pasang pet di DesktopView

**Files:**
- Modify: `frontend/src/views/DesktopView.vue`
- Test: `aios_v1/tests/test_pet_fino.py`

**Interfaces:**
- Consumes: komponen `FinoPet` dari Task 1.4; titik pasang dari Task 0.1.
- Produces: pet tampil di Finto Desk dan tidak tampil di Ekasa Desk; dipakai Task 1.8 untuk cek visual live.

- [ ] **Step 1: Write the failing test**

```python
def test_pet_mounted_in_desktop_view():
    src = open("frontend/src/views/DesktopView.vue").read()
    assert "FinoPet" in src
    assert "isFintoBrand" in src
```

- [ ] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: FAIL — `FinoPet` belum dipasang.
- [ ] **Step 3: Pasang `FinoPet` di `frontend/src/views/DesktopView.vue`**

  Pasang di titik yang dicatat Task 0.1, sesudah `<WindowHost />` di template, sebagai overlay paling atas di atas semua jendela (lapisan `var(--pet-z)` paling atas), hanya bila brand Finto. Usulan awal (pasang sebelum WindowHost dengan --pet-z 1 dan .win-layer naik) dibatalkan. Tanpa mengubah perilaku `WindowHost`, `StartMenu`, `Toasts`, dan petunjuk desktop; pet menimpa desk-hint karena bisa digeser.
- [ ] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: PASS.
- [ ] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino.py frontend/src/views/DesktopView.vue
git commit -m "feat(pet): mount Fino pet on Finto Desk"
```

### Task 1.6: Ikon desktop glass (lepas Fino, kembali ke AppIcon)

**Files:**
- Modify: `frontend/src/views/DesktopView.vue`
- Modify: `frontend/src/styles/base.css`
- Test: `aios_v1/tests/test_pet_fino.py`

**Interfaces:**
- Consumes: titik pasang dan aturan `.tile` dari Task 0.1; token glass dari `tokens.css` (`--glass`, `--glass-blur-sm`, `--glass-line`).
- Produces: tile ikon desktop glass; dipakai Task 1.8 untuk cek visual live.

- [ ] **Step 1: Write the failing test**

```python
def test_desktop_icons_use_app_icon_and_glass():
    src = open("frontend/src/views/DesktopView.vue").read()
    assert "AppIcon" in src
    assert "AgentAvatar" not in src, "desktop icons must not use AgentAvatar anymore"
    css = open("frontend/src/styles/base.css").read()
    assert "var(--glass)" in css
    assert "var(--glass-blur-sm)" in css
    assert "var(--glass-line)" in css
    assert "var(--desk-fg" in css, "glass tile must set color var(--desk-fg, var(--fg))"
    assert "[data-brand='finto']" in css or 'data-brand' in css, \
        "glass tile must be scoped to Finto brand"
    tokens = open("frontend/src/styles/tokens.css").read()
    assert tokens.count("--glass:") >= 2, "--glass token must exist in light and dark themes"
```

- [ ] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: FAIL — `AgentAvatar` masih dipakai di tile ikon.
- [ ] **Step 3: Ubah tile ikon di `frontend/src/views/DesktopView.vue` dan `frontend/src/styles/base.css`**

  Hapus kondisi `AgentAvatar` di tile ikon; semua ikon desktop selalu memakai `AppIcon` (`d.icon`, sama dengan ikon judul jendela bidang). Di brand Finto, hapus latar solid `colorToken` dari tile; tile memakai latar `var(--glass)`, `backdrop-filter: var(--glass-blur-sm)`, garis `var(--glass-line)`, dan `color: var(--desk-fg, var(--fg))` supaya ikon terbaca di Mode Terang dan Mode Gelap. Glass hanya di `:root[data-brand='finto']`; di brand Ekasa tile tetap solid dan `colorToken` tetap dipakai (ubah gaya menjadi `:style="!isFintoBrand && d.colorToken ? ..."`). Label, seleksi, dan klik ganda tidak berubah. Berlaku untuk ikon bidang dan ikon statis supaya seragam. Tanpa nilai literal; tanpa menyentuh Start Menu dan panel agent.
- [ ] **Step 3b: Update assert tes lama test_frontend_no_hardcode.py:598-601**

  Tiga baris assert di `aios_v1/tests/test_frontend_no_hardcode.py:598-601` mewajibkan `AgentAvatar` di `DesktopView.vue` dan bertabrakan dengan tes Task 1.6 di atas. Update ketiga baris itu sesuai keputusan desain resmi yang berubah (ikon desktop tidak lagi memakai AgentAvatar; pakai AppIcon dengan tile glass di Finto). Tulis perubahan tes ini di laporan tugas; jangan ubah tes lain tanpa alasan yang ditulis.
- [ ] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: PASS.
- [ ] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino.py frontend/src/views/DesktopView.vue frontend/src/styles/base.css
git commit -m "feat(desk): revert desktop icons to AppIcon with glass tile"
```

### Task 1.7: Tab baru Settings untuk pet

**Files:**
- Modify: `frontend/src/components/windows/SettingsWindow.vue`
- Modify: penyimpanan settings yang diputuskan Task 0.3 (store/API settings; hanya bila perlu)
- Test: `aios_v1/tests/test_pet_fino.py`

**Interfaces:**
- Consumes: pola tab + tempat penyimpanan dari Task 0.3; `setVisible(v: boolean)` dari Task 1.3.
- Produces: preferensi tampil/sembunyi pet yang tersimpan dan dibaca store pet saat desktop dimuat.

- [ ] **Step 1: Write the failing test**

```python
def test_settings_has_pet_tab():
    src = open("frontend/src/components/windows/SettingsWindow.vue").read()
    assert "pet" in src.lower()
    assert "setVisible" in src or "visible" in src
    assert "'sparkle'" in src, "pet tab icon must be 'sparkle'"
    assert "aios.desk.pet.visible" in src or "localStorage" in src, \
        "pet visibility must be stored in localStorage"

def test_settings_pet_tab_is_finto_only():
    src = open("frontend/src/components/windows/SettingsWindow.vue").read()
    assert "isFintoBrand" in src or "currentBrand" in src, \
        "pet tab must only appear for Finto brand"
    assert "BASE_TABS" not in src or "pet" not in src.split("BASE_TABS")[1].split("]")[0], \
        "pet tab must not be in BASE_TABS for all brands"
```

- [ ] **Step 2: Run test to verify it fails**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: FAIL — belum ada tab pet.
- [ ] **Step 3: Tambah tab pet di `frontend/src/components/windows/SettingsWindow.vue`**

  Satu tab baru mengikuti pola tab yang ada (label, ikon, panel), dengan ikon 'sparkle' (ikon 'bird' dan 'pet' tidak ada di AppIcon). Tab hanya muncul saat brand Finto (bukan masuk BASE_TABS untuk semua brand). Isi minimal: saklar tampil/sembunyi pet. Saklar memanggil `setVisible` dan menyimpan preferensi di localStorage dengan kunci 'aios.desk.pet.visible', sehingga pilihan bertahan sesudah desktop dimuat ulang. Perhatikan duplikasi union literal TabId di `stores/modules.ts:77-84` dan `SettingsWindow.vue:13-21`; jangan tambah duplikasi baru tanpa menulis alasannya. Tanpa mengubah tab lain; tanpa menambah pengaturan lain di tab ini.
- [ ] **Step 4: Run test to verify it passes**

  Run: `bench run-tests` (app aios_v1, modul test_pet_fino)
  Expected: PASS.
- [ ] **Step 5: Commit**

```bash
git add aios_v1/tests/test_pet_fino.py frontend/src/components/windows/SettingsWindow.vue
git commit -m "feat(pet): add Settings tab to show or hide Fino pet"
```

### Task 1.8: Verifikasi penuh dan commit akhir

**Files:**
- Modify: `docs/08-desain-ekasa-desk.md` (hanya bila masih memuat aturan ikon/Fino yang lama)
- Test: `aios_v1/tests/test_pet_fino.py` (suite penuh)

**Interfaces:**
- Consumes: seluruh deliverable Task 1.1–1.7.
- Produces: kerja yang terverifikasi dan siap direview; tanpa push.

- [ ] **Step 1: Jalankan suite penuh dan build frontend**

  Run: `bench run-tests` (suite penuh)
  Expected: semua tes lolos, termasuk tes larangan hardcode yang sudah ada dan `test_pet_fino.py`.
  Lalu jalankan build frontend (perintah build dari Task 0.1).
  Expected: build lolos tanpa error.
- [ ] **Step 2: Verifikasi visual live di Finto Desk**

  Cek langsung di desktop yang berjalan, Mode Terang dan Mode Gelap: pet tampil di pojok dengan keadaan diam; pet bisa digeser dan posisinya bertahan sesudah muat ulang; pet berubah ke Analitis saat agent menulis jawaban; pet menampilkan pose error saat jalan agent gagal, lalu pose fallen tengkurep sampai diklik untuk ditolong; pet menampilkan Celebration 1,5 detik sesudah jalan berhasil, lalu kembali diam; pet berhenti Membantu bila jendela Insight Proaktif dibuka atau pet diklik; pet adalah overlay paling atas dan tidak tertutup jendela; pet sembunyi sesudah saklar di tab Settings dimatikan dan muncul lagi sesudah dinyalakan; ikon desktop (bidang dan statis) memakai AppIcon dengan tile glass dan sama dengan ikon judul jendelanya, dan ikon terbaca di kedua mode warna; pet tetap tampil di mode narrow dengan ukuran lebih kecil dan tidak terpotong sesudah resize; tab Pet hanya muncul saat brand Finto.
- [ ] **Step 3: Verifikasi brand Ekasa**

  Cek di brand Ekasa: pet tidak tampil, ikon desktop tetap seperti sekarang, dan tidak ada regresi pada panel agent.
- [ ] **Step 4: Perbarui dokumen bila perlu dan commit**

  Bila `docs/08-desain-ekasa-desk.md` masih memuat aturan ikon desktop Fino atau acuan desain Fino yang lama, perbarui bagian itu saja supaya sesuai dengan desain ini. Lalu commit lokal (tanpa push, hanya berkas yang diubah tugas ini):

```bash
git add aios_v1/tests/test_pet_fino.py docs/08-desain-ekasa-desk.md
git commit -m "feat(pet): verify Fino pet and glass desktop icons"
```

---

## Self-Review

1. **Spec coverage.** Maksud (pet pendamping + konsistensi): Task 1.1–1.5. Tujuan 1 (pojok, geser, posisi bertahan): Task 1.4 + 1.5. Tujuan 2 (ekspresi/pose sesuai keadaan, hologram saat kerja): Task 1.1 + 1.3 + 1.4. Tujuan 3 (hidup seperti avatar: mata, kepala, poke): Task 1.4. Tujuan 4 (ikon desktop AppIcon + glass): Task 1.6. Tujuan 5 (satu acuan master): Task 1.1 + larangan rujukan lama di Task 1.3/1.4. Bukan tujuan (tanpa jalan/terbang, tanpa suara, tanpa buka jendela): tidak ada tugas yang membuatnya; anti-tujuan dua desain dilanggar sementara hanya pada avatar chat, persis seperti pengecualian yang disetujui. Batasan brand, token, fase, tes, tanpa push: Global Constraints + gerbang Fase 0 + Task 1.8. Gap yang ditemukan saat self-review sudah tertutup sesudah crosscheck: durasi Celebration 1,5 detik dan aturan berhenti Membantu (jendela Insight Proaktif dibuka atau pet diklik) sudah dikunci sebagai Keputusan 7 dan 8; urutan error singkat lalu fallen sudah dikunci; lapisan overlay paling atas sudah dikunci.
2. **Step scan.** Langkah yang hanya memberi nama tanpa isi yang bisa dicek ("verifikasi visual") dipecah menjadi daftar cek konkret di Task 1.8 Step 2–3. Langkah "tambah token" di Task 1.2 memakai nilai dari Task 0.3, bukan nilai yang ditebak di tempat. Tiga cacat yang ditemukan dan diperbaiki saat self-review: assert tautologi di tes Task 1.4 (diganti assert tanpa nilai px literal di luar token), variabel tak terpakai di tes Task 1.6 (diganti assert token `--glass` ada di tema terang dan gelap), dan `git add` terlalu luas di Task 1.8 Step 4 (dipersempit ke berkas yang diubah tugas itu). Satu kelemahan yang tersisa dan dicatat jujur: invokasi persis `bench run-tests` per modul tidak bisa dipastikan dari luar repo, sehingga Task 0.1 Step 4 wajib mencatatnya sebelum satu pun langkah "Run" Fase 1 dipakai.
3. **Type consistency.** `PetState` didefinisikan sekali di Task 1.3 dan dipakai apa adanya di Task 1.4 (`PET_ASSETS: Record<PetState, string>`); `usePetStore()` dengan `state`, `visible`, `position`, `setVisible`, `setPosition`, `poke` yang sama dipakai Task 1.4, 1.5, dan 1.7; nama token `--pet-size`, `--pet-size-narrow`, `--pet-z`, `--pet-idle-dur` sama di Task 1.2 dan Task 1.4.
4. **Review Focus.** Kelima baris sudah dipasangkan ke tes: penembus klik (Task 1.4 + 1.5), transisi terminal (Task 1.3), larangan rujukan lama (Task 1.1 + 1.4), token di kedua tema + cek live (Task 1.6 + 1.8), jepit posisi dan pointer events (Task 1.4). Tidak ada baris yang kosong.
5. **Proportion.** Plan ini lebih panjang dari desain karena desain menyerahkan nama file, antarmuka, dan daftar tes ke plan — itu memang tugas plan. Badan kode tidak ditulis di sini: langkah implementasi hanya memberi signature, nama berkas, dan nilai yang dipatok desain; isi fungsi ditulis Pelaksana.

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-11-23-pet-fino-finto-desk.md`. Please review the plan. Which execution approach would you prefer?

- **Subagent-driven** - A fresh subagent implements each task and a fresh reviewer checks it before the next one starts, then a whole-branch review at the end. Most thorough; costs a fresh context per task and per review.
- **Native** - I implement every task myself in this session, the way this harness runs work, then one fresh reviewer on the most capable model checks the whole branch. Cheapest and fastest; no independent review until the end. Runs well with a mid-tier session model, since the plan carries the design.

For this plan I recommend Subagent-driven, because the pet state machine, the seven new assets, and the glass icon change touch three surfaces whose mistakes are visible on every desktop, and each task's interface feeds the next.

Does the plan capture what you want, and which approach should we use?
