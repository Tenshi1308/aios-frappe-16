# Desain: Pet Fino di Finto Desk + Ikon Desktop Glass

Tanggal: 23 November 2026
Status: Keputusan 1-8 dikunci 23 November 2026; tujuh aset sudah diperbaiki di salinan lokal Reviewer dan terverifikasi; pose fallen sudah disetujui Pengambil Keputusan 23 Nov 16:41; sync aset ke repo selesai 23 Nov 16:47 (amend 0cd2691)
Acuan gambar: master sheet Fino (IMG_4056.PNG) — Fino The Intelligent Eagle, Finto OS

## Maksud dan alasan

Finto Desk terasa seperti tempat kerja biasa: ikon, jendela, panel agent. Pet Fino
membuatnya terasa ditemani — ada karakter yang diam di pojok desktop, hidup
(bergerak pelan saat diam, berubah ekspresi saat ada yang terjadi), dan bisa
digeser sesuka pengguna. Tujuannya bukan hiasan ramai, tapi pendamping kerja
yang tenang: kalau agent sedang bekerja, Fino ikut terlihat bekerja; kalau
selesai, Fino ikut merayakan sebentar, lalu kembali diam.

Alasan kedua: konsistensi. Desain Fino yang lama (dikunci 19 November 2026)
dan master baru ini berbeda di mata, warna wajah, dan kostum. Kalau keduanya
dipakai bersamaan, bedanya langsung terlihat dan terasa seperti hasil AI.
Karena itu master baru menjadi satu-satunya acuan Fino di semua tempat.

## Tujuan

1. Pet Fino muncul di Finto Desk (bukan di Ekasa Desk), diam di pojok,
   bisa digeser dengan cara ditarik (drag), dan tetap di tempat yang
   pengguna pilih.
2. Pet berubah ekspresi dan pose sesuai keadaan (lihat tabel di bawah),
   termasuk pose bekerja dengan hologram saat agent sedang bekerja.
3. Pet terasa hidup seperti avatar pendamping: mata sedikit mengikuti kursor,
   kepala ikut bergerak sedikit, dan ada reaksi singkat saat diklik.
4. Ikon desktop tidak lagi memakai Fino. Ikon kembali ke ikon yang sama
   dengan ikon judul saat jendela bidang dibuka, dengan tile (kotak alas
   ikon) berdesain glass.
5. Semua tampilan Fino memakai master baru yang sama, supaya konsisten.

## Bukan tujuan

- Pet tidak berjalan atau terbang sendiri keliling desktop (itu lanjutan B,
  diparkir untuk nanti).
- Pet tidak berbicara, tidak membuka jendela, dan tidak menggantikan panel
  agent. Pet hanya menunjukkan keadaan lewat ekspresi dan pose.
- Tidak ada perubahan pada isi modul, data, atau cara agent bekerja.
- Tidak ada perubahan pada Start Menu dan panel agent selain yang
  disebut di bagian "Yang sudah diputuskan".

## Anti-tujuan (yang membuat kerja ini gagal walau kodenya jalan)

- Fino tampil dengan dua desain berbeda di tempat yang berbeda
  (misalnya pet bermata biru tapi avatar chat bermata coklat).
- Pet menutupi jendela dan tidak bisa digeser menjauh, atau klik di luar
  badan pet tidak menembus ke desktop.
- Pet bergerak terus-menerus sampai mengalihkan perhatian dari kerja.
- Ikon desktop dan ikon judul jendela bidang berbeda gambar.

## Batasan

- Hanya di brand Finto. Di brand Ekasa, pet tidak muncul dan ikon
  desktop tetap seperti sekarang.
- Warna, ukuran, blur, dan jarak hanya boleh memakai token yang sudah
  ada di tokens.css (misalnya --glass, --glass-line, --glass-blur-sm).
  Tidak boleh menulis warna atau ukuran langsung di komponen.
- Pet dan ikon desktop hanya mengubah tampilan depan (frontend).
  Tidak ada perubahan data, migrasi, atau push tanpa perintah eksplisit.
- Aset Fino lama (mata coklat, outfit empat bidang) tidak dipakai lagi
  untuk pet maupun avatar chat.
- Kerja dibagi fase: fase investigasi dulu (baca kode saja, tanpa ubah
  kode), baru fase implementasi setelah laporan investigasi direview
  dan disetujui untuk lanjut.
- Pet adalah overlay paling atas, di atas semua jendela. Keputusan ini
  menggantikan usulan awal yang menaruh pet di bawah jendela.
- Tile glass hanya berlaku di brand Finto. Di brand Ekasa, tile tetap
  solid seperti sekarang.

## Pendekatan yang dipertimbangkan

### A. Gambar transparan per ekspresi/pose, ganti sesuai keadaan (DIPILIH)

Pet adalah gambar transparan (PNG) yang diganti sesuai keadaan: diam,
berpikir, bekerja, selesai, butuh perhatian, error, dan jatuh tengkurep.
Digambar di atas desktop sebagai lapisan overlay paling atas, bisa
digeser dengan pointer. Gerakan idle (napas pelan) dan mata mengikuti
kursor dibuat dengan animasi ringan.

Kelebihan: paling nyambung dengan cara Desk sekarang dibangun (Vue,
gambar PNG di assets/branding, token CSS), paling ringan, paling
gampang dicek secara visual. Kekurangan: gerakan tidak sehalus animasi
video; setiap ekspresi/pose butuh satu file gambar sendiri.

### B. Animasi Lottie (JSON)

Gerakan halus, hologram bisa bergerak. Kekurangan: file Lottie-nya
belum ada (master hanya gambar diam), membuatnya berat dan berisiko
tidak cocok dengan master. Ditolak untuk v1.

### C. Model interaktif seperti avatar pendamping (canvas / Live2D)

Mata mengikuti kursor, kepala berputar, paling hidup. Kekurangan:
paling berat, butuh model Fino baru, berlebihan untuk pet pojok v1.
Ditolak untuk v1; sentuhan ringannya (mata dan kepala ikut sedikit)
diambil ke pendekatan A.

## Yang sudah diputuskan (23 November 2026)

- Brand: Finto Desk / Finto OS saja. Bukan Ekasa Desk.
- Master baru adalah satu-satunya acuan Fino (menggantikan canonical
  19 November 2026): burung/elang biru, jambul biru ujung lime,
  jubah navy trim emas + medali F, paruh dan kaki kuning emas,
  mata biru terang, wajah dan dada putih, proporsi kepala 26%,
  badan 34%, kaki 20%, ekor 20%, palet navy #0B1F3B, biru #0E63FF,
  cyan #00D4C8, lime #A7F432, violet #8B5CF6.
- Mode/kostum dari master (bukan outfit empat bidang yang lama):
  Default (Assistant), Analyst (Data & Insight), Advisor (Business),
  Automation (Workflow), Mobile (App Assistant), Celebration (Success).
- Pet v1 = pendekatan A + bisa digeser. Lanjutan B (jalan/terbang)
  diparkir.
- Ikon desktop: hanya ikon desktop yang berubah. Pet dan avatar chat
  tetap Fino master baru. Tile semua ikon desktop ikut glass supaya
  seragam (ikon statis yang sudah AppIcon juga ikut).
- Avatar chat: PET DULU (Pengambil Keputusan, 23 Nov 10:21). Avatar chat tidak ikut
  dalam kerja ini; menyusul terpisah. Konsekuensi yang disetujui
  Pengambil Keputusan: sementara ada dua desain (pet master baru, avatar chat desain lama)
  sampai avatar chat menyusul — pengecualian sementara dari
  anti-tujuan konsistensi, supaya scope pet tidak membesar.
- Mode pet: SELALU DEFAULT dulu (Pengambil Keputusan, 23 Nov 10:26). Pet tidak ikut
  ganti mode ngikutin cabang yang dibuka. Pemetaan mode ke cabang
  (Sales/Finance/Accounting/Purchasing pakai mode apa) ditunda sampai
  kerja avatar chat nanti.

## Keputusan 1-8 (dikunci 23 November 2026, 16:24-16:26)

1. Perbaiki 4 aset (attention, celebration, thinking, working) oleh
   Reviewer, lalu sync ulang ke repo (amend commit 0cd2691).
   Perbaikan sudah selesai di salinan lokal dan terverifikasi:
   attention tepi kotak putih 0, celebration tepi kotak putih 0,
   thinking selaput putih di celah paruh-sayap hilang, working
   hologram tembus pandang. Sync ke repo selesai 23 Nov 16:47.
2. Lapisan: pet adalah overlay paling atas, di atas semua jendela.
   Usulan awal builder (pet di bawah jendela dengan --pet-z 1 dan
   .win-layer naik ke --z-raised) dibatalkan oleh keputusan ini.
   Pet dipasang sesudah WindowHost di template, dengan token lapisan
   pet bernilai paling atas. Karena pet paling atas, pet harus tetap
   bisa digeser menjauh dan klik di luar badan pet harus menembus.
3. Tile glass: tile glass memakai color var(--desk-fg, var(--fg));
   glass hanya di :root[data-brand='finto']; di brand Ekasa tile
   tetap solid dan warna latar solid bidang tetap dipakai.
4. Tes lama: update assert test_frontend_no_hardcode.py:598-601 di
   Task 1.6 (tes lama disesuaikan saat desain resmi berubah).
5. Penyimpanan: visibilitas dan posisi pet disimpan di localStorage
   dengan kunci 'aios.desk.pet.visible' dan 'aios.desk.pet.position',
   bukan endpoint backend.
6. Tab Pet di Settings: tab hanya muncul saat brand Finto. Tab tidak
   masuk BASE_TABS untuk semua brand. Ikon tab memakai 'sparkle'
   (ikon 'bird' dan 'pet' tidak ada di AppIcon).
7. Durasi dan urutan jatuh: done (Celebration) 1,5 detik, lalu kembali
   diam; error (kepleset, pose chibi terjatuh ke depan) tampil singkat,
   lalu lanjut ke pose fallen (tengkurep); fallen diam sampai diklik
   untuk ditolong, baru kembali diam. Total aset menjadi 7 (lihat
   bagian Aset). Pose fallen versi saat ini: ekor dan kaki terangkat
   ke atas, bukan rata di lantai; pose ini sudah disetujui
   Pengambil Keputusan 23 Nov 16:41 dan tidak berubah kecuali direvisi.
8. Attention berhenti bila jendela Insight Proaktif dibuka ATAU pet
   diklik (keduanya), selain bila proactiveUnreadCount menjadi 0.

## Perilaku pet (dikunci, sesuai Keputusan 1-8)

Urutan prioritas keadaan: error > kerja > selesai > perhatian >
berpikir > diam. Yang lagi kerja mengalahkan temuan baru yang datang
bersamaan; temuan yang masih belum dibaca tampil sesudah kerja selesai.

| Keadaan | Ekspresi / pose | Aturan berhenti |
|---|---|---|
| Diam, tidak ada aktivitas | Senang / Default, pose diam (napas pelan) | Tetap sampai ada keadaan lain |
| Agent sedang memuat atau berpikir | Berpikir | Berhenti saat sinyal kerja atau selesai masuk |
| Agent sedang bekerja (menulis jawaban atau langkahnya berjalan) | Analitis + hologram chart (pose Menganalisis Data) | Berhenti saat jalan agent selesai atau gagal |
| Tugas selesai / berhasil | Celebration, 1,5 detik | Kembali diam sesudah 1,5 detik |
| Ada temuan proaktif baru / butuh perhatian | Membantu | Berhenti bila jendela Insight Proaktif dibuka, atau pet diklik, atau proactiveUnreadCount menjadi 0 |
| Jalan agent gagal | Error, pose chibi terjatuh ke depan, mata spiral pusing | Tampil singkat, lalu lanjut ke fallen |
| Sesudah error | Fallen, tengkurep, muka nempel lantai, mata tertutup, sayap tergeletak, medali F terlihat | Diam sampai diklik untuk ditolong, baru kembali diam |
| Kursor mendekat atau pet diklik | Mata sedikit mengikuti kursor, kepala ikut sedikit, reaksi singkat sekali (poke) | Kembali ke keadaan sebelumnya; klik pada fallen berarti ditolong |

Usulan arti "lagi bekerja": saat ada cabang agent yang sedang
menulis jawaban (streaming) atau langkahnya sedang berjalan (live).
Di kode sekarang, keadaan itu sudah ada: stores/chat.ts menyimpan
status streaming per cabang dan isStreaming(cabang); AgentPanel
memakainya untuk menampilkan status menulis dan langkah yang berjalan.

Catatan sinyal (temuan crosscheck, harus ditangani implementasi):
placeholder live disetel sejak awal send, sebelum trace atau teks
muncul, sehingga thinking dan working sulit dibedakan dari sinyal
itu saja; api/chat.ts memanggil onDone dua kali; kegagalan stream
atau LLM masuk bubble agent biasa tanpa flag error, sehingga jalan
gagal bisa salah dikenali sebagai done. Implementasi harus memperbaiki
ketiga hal ini: bedakan sinyal thinking dan working, panggil onDone
sekali, dan beri flag error pada jalan yang gagal.

Usulan posisi: pojok kanan bawah, di atas taskbar, ukuran awal
sekitar 120px, bisa digeser ke mana saja. Posisi yang dipilih
pengguna disimpan di localStorage supaya tidak kembali ke awal setiap
kali dibuka. Lapisan pet adalah overlay paling atas, di atas semua
jendela. Posisi dijepit di dalam viewport saat viewport berubah ukuran
atau saat pindah ke mode narrow, supaya pet tidak terpotong.

## Ikon desktop

Keadaan sekarang (dicek ke kode, HEAD 6e4d45c): di DesktopView.vue,
kotak ikon bidang menampilkan avatar Fino bila brand-nya Finto dan
ikon itu punya domainKey, kalau tidak menampilkan AppIcon. Daftar
ikon berasal dari modules.domains (icon d.icon, misalnya tag, dan
colorToken untuk warna alas). Judul jendela bidang di DomainWindow.vue
menampilkan AppIcon dari meta.icon yang sama.

Perubahan: kondisi avatar Fino di ikon desktop dihapus. Semua ikon
desktop selalu menampilkan AppIcon (d.icon), yaitu ikon yang sama
dengan ikon judul jendelanya. Alas ikon (tile) tidak lagi memakai
warna solid bidang (colorToken) di brand Finto, melainkan glass: latar var(--glass),
blur var(--glass-blur-sm), garis var(--glass-line) — token yang sama
dengan yang dipakai kartu login dan menu. Tile glass memakai
color var(--desk-fg, var(--fg)) supaya ikon AppIcon terbaca di Mode
Terang dan Mode Gelap (tanpa ini ikon hilang putih-di-atas-putih atau
navy-di-atas-navy). Glass hanya di :root[data-brand='finto']; di brand
Ekasa tile tetap solid dan colorToken tetap dipakai. Efek hover yang sudah ada
(.desk-icon:hover memakai var(--glass)) tetap berlaku.

## Aset

Master yang dikirim Pengambil Keputusan adalah satu gambar utuh, bukan file terpisah
per ekspresi/pose. Karena itu kerja ini termasuk menyiapkan aset
transparan per ekspresi/pose dari master.

Tujuh aset final (1024x1024, RGBA, sudut alpha 0):
fino-pet-idle.png, fino-pet-thinking.png, fino-pet-working.png,
fino-pet-celebration.png, fino-pet-attention.png, fino-pet-error.png,
fino-pet-fallen.png.

Dua aset yang sudah ada di frontend/src/assets/branding/ perlu dicek
dulu apakah cocok dengan master atau masih desain lama:
fino-celebrate-transparent.png dan finto-analyze-data-transparent.png.
Kalau tidak cocok, jangan dipakai; buat yang baru dari master.

Cara menyiapkan aset: generate dari master lalu cutout transparan
(rembg u2netp, 1024px, 1 thread). Aset dibuat oleh Reviewer, bukan
oleh Pelaksana; Pelaksana hanya menyalin dan memverifikasi aset yang
sudah ada, jangan buat gambar. Isi tengah bintang di dahi disamakan
jadi putih di semua aset (acuan diam dan error).

Status aset per 23 Nov 16:36 (terverifikasi Reviewer, bukan laporan
tanpa cek): attention dan celebration sudah diperbaiki (tepi kotak
putih 0 di keduanya; total putih attention 3.550 px dari 7.691 px,
celebration 3.497 px dari 6.598 px; sisa putih adalah isi bintang dan
detail wajah, bukan bocor kotak); thinking selaput putih di celah
paruh-sayap hilang; working hologram tembus pandang; idle dan error
bersih dan tidak diubah. Salinan asli disimpan dengan akhiran .orig.
Tujuh aset sudah sync ke repo 23 Nov 16:47 (amend 0cd2691).

Pose fallen: Fino tengkurep, muka nempel lantai, mata tertutup,
sayap tergeletak, medali F terlihat. Penyimpangan yang dicatat jujur:
ekor menjulang ke atas dan kaki terangkat ke belakang, bukan rata di
lantai; pose tetap terbaca jatuh tengkurep dan memperkuat kesan
kepleset. Bila Pengambil Keputusan mau ekor rata, aset ini perlu
dibuat ulang. Draf implementasi harus menandai pose ini sebagai hal
yang bisa berubah bila pose direvisi.

## Yang diserahkan ke Pelaksana (sudah dikunci di sini)

- Nama file dan komponen baru untuk pet, dan di mana tepatnya ia
  dipasang di DesktopView (lihat plan).
- Daftar tes (termasuk tes larangan hardcode yang sudah ada) dan cara
  verifikasi visual live di Finto Desk.
- Cara simpan posisi pet dan ukuran pastinya (localStorage, kunci di
  atas).
- Daftar file aset final (tujuh berkas di atas) dan cara verifikasi
  tiap aset terhadap master.
- Nilai lapisan (z-index) paling atas dan waktu animasi idle yang tepat
  (token di tokens.css, tanpa nilai literal di komponen).

## Pertanyaan terbuka untuk Pengambil Keputusan

1. Pemetaan keadaan ke ekspresi/pose di tabel atas sudah cocok?
   — DIJAWAB: ya, dengan tambahan error singkat lalu fallen, dan
   durasi done 1,5 detik (Keputusan 7).
2. "Lagi bekerja" = saat agent streaming atau langkah live berjalan — benar?
   — DIJAWAB: ya; bedakan thinking dan working dari sinyal yang benar,
   bukan dari placeholder live saja.
3. Posisi pojok kanan bawah dan ukuran awal sekitar 120px sudah cocok?
   — DIJAWAB: ya; posisi dijepit saat resize atau pindah narrow.
4. Avatar chat ikut diganti ke mode master dalam kerja ini juga,
   atau pet dulu dan avatar chat menyusul terpisah? — DIJAWAB
   Pengambil Keputusan 23 Nov 10:21: pet dulu aja. Avatar chat menyusul terpisah.
5. Aset: potong dari master, atau buat gambar baru dari deskripsi
   terkunci master? — DIJAWAB: generate dari master lalu cutout
   transparan, oleh Reviewer.

Yang masih menunggu persetujuan Pengambil Keputusan: draf implementasi.

## Keputusan tambahan (Pengambil Keputusan, 23 Nov 10:29-10:30, jawab satu-satu)

- Prioritas keadaan: kalau agent lagi kerja dan ada temuan baru barengan,
  yang diutamakan yang lagi kerja (Analitis). Usulan Reviewer: Membantu tampil
  sesudah kerja selesai kalau temuannya masih belum dibaca.
- Error: pose terjatuh ke depan, bentuk chibi, sesuaikan dengan
  proporsi master.
- Aset: cuma ada master utuh itu doang. Tidak ada file PNG transparan
  terpisah per ekspresi/pose/mode, baik di Pengambil Keputusan maupun Pak Oscar.
  Aset harus dibuat baru dari master.
- Sembunyi: pet bisa disembunyikan. Perlu tab baru di Settings yang
  mengatur pet ini.
- Layar sempit/sentuh: pet tetap muncul juga di mode narrow.
  Usulan Reviewer: ukurannya diperkecil.

- Overlay (Pengambil Keputusan, 23 Nov 10:46, balas temuan desk-hint): pet menimpa desk-hint saja, karena pet bisa digeser; pet berupa overlay.

- Aset dibuat Reviewer (Pengambil Keputusan, 23 Nov 10:51): bukan Pelaksana, karena kuota gambar Pelaksana terbatas (sekitar 5-10 per periode, reset 1,5-2 jam). Cara: generate dari master lalu cutout transparan (rembg u2netp, 1024px). Contoh error sudah jadi transparan dan dicek di latar navy, bersih. Acuan Fino adalah master + contoh pose error yang disetujui Pengambil Keputusan.

- Bintang disamakan (Pengambil Keputusan, 23 Nov 11:07): isi tengah bintang di dahi disamakan jadi putih di semua aset (acuan diam + error yang disetujui Pengambil Keputusan); 6 aset final masuk repo supaya Pelaksana tahu dan bisa pakai. Sesudah Keputusan 7, jumlah aset menjadi 7.
