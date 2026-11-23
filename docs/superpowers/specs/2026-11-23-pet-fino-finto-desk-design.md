# Desain: Pet Fino di Finto Desk + Ikon Desktop Glass

Tanggal: 23 November 2026
Status: Menunggu persetujuan Pengambil Keputusan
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
- Pet menutupi jendela kerja atau mengganggu klik pada desktop.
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

## Pendekatan yang dipertimbangkan

### A. Gambar transparan per ekspresi/pose, ganti sesuai keadaan (DIPILIH)

Pet adalah gambar transparan (PNG) yang diganti sesuai keadaan: diam,
berpikir, bekerja, selesai, butuh perhatian. Digambar di atas desktop
sebagai lapisan overlay, bisa digeser dengan pointer. Gerakan idle
(napas pelan) dan mata mengikuti kursor dibuat dengan animasi ringan.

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
  dalam kerja ini; menyusul terpisah. Konsekuensi yang disetujui Pengambil Keputusan:
  sementara ada dua desain (pet master baru, avatar chat desain lama)
  sampai avatar chat menyusul — pengecualian sementara dari
  anti-tujuan konsistensi, supaya scope pet tidak membesar.
- Mode pet: SELALU DEFAULT dulu (Pengambil Keputusan, 23 Nov 10:26). Pet tidak ikut
  ganti mode ngikutin cabang yang dibuka. Pemetaan mode ke cabang
  (Sales/Finance/Accounting/Purchasing pakai mode apa) ditunda sampai
  kerja avatar chat nanti.

## Perilaku pet (usulan, bisa dikoreksi)

| Keadaan | Ekspresi / pose (dari master) |
|---|---|
| Diam, tidak ada aktivitas | Senang / Default, pose diam (napas pelan) |
| Agent sedang memuat atau berpikir | Berpikir |
| Agent sedang bekerja (menulis jawaban atau langkahnya berjalan) | Analitis + hologram chart (pose Menganalisis Data) |
| Tugas selesai / berhasil | Celebration, sebentar saja, lalu kembali diam |
| Ada temuan proaktif baru / butuh perhatian | Membantu |
| Kursor mendekat atau pet diklik | Mata sedikit mengikuti kursor, kepala ikut sedikit, reaksi singkat sekali (poke) |

Usulan arti "lagi bekerja": saat ada cabang agent yang sedang
menulis jawaban (streaming) atau langkahnya sedang berjalan (live).
Di kode sekarang, keadaan itu sudah ada: stores/chat.ts menyimpan
status streaming per cabang dan isStreaming(cabang); AgentPanel
memakainya untuk menampilkan status menulis dan langkah yang berjalan.

Usulan posisi: pojok kanan bawah, di atas taskbar, ukuran awal
sekitar 120px, bisa digeser ke mana saja. Posisi yang dipilih
pengguna disimpan di browser supaya tidak kembali ke awal setiap
kali dibuka. Lapisan pet berada di atas wallpaper, di bawah jendela
yang dibuka, supaya tidak menutupi kerja.

## Ikon desktop (usulan)

Keadaan sekarang (dicek ke kode, HEAD 6e4d45c): di DesktopView.vue,
kotak ikon bidang menampilkan avatar Fino bila brand-nya Finto dan
ikon itu punya domainKey, kalau tidak menampilkan AppIcon. Daftar
ikon berasal dari modules.domains (icon d.icon, misalnya tag, dan
colorToken untuk warna alas). Judul jendela bidang di DomainWindow.vue
menampilkan AppIcon dari meta.icon yang sama.

Perubahan: kondisi avatar Fino di ikon desktop dihapus. Semua ikon
desktop selalu menampilkan AppIcon (d.icon), yaitu ikon yang sama
dengan ikon judul jendelanya. Alas ikon (tile) tidak lagi memakai
warna solid bidang (colorToken), melainkan glass: latar var(--glass),
blur var(--glass-blur-sm), garis var(--glass-line) — token yang sama
dengan yang dipakai kartu login dan menu. Efek hover yang sudah ada
(.desk-icon:hover memakai var(--glass)) tetap berlaku.

## Aset

Master yang dikirim Pengambil Keputusan adalah satu gambar utuh, bukan file terpisah
per ekspresi/pose. Karena itu kerja ini termasuk menyiapkan aset
transparan per ekspresi/pose dari master: Default, Berpikir,
Analitis + hologram, Celebration, Membantu, ditambah pose diam.

Dua aset yang sudah ada di frontend/src/assets/branding/ perlu dicek
dulu apakah cocok dengan master atau masih desain lama:
fino-celebrate-transparent.png dan finto-analyze-data-transparent.png.
Kalau tidak cocok, jangan dipakai; buat yang baru dari master.

Cara menyiapkan aset (diserahkan ke fase investigasi untuk
memutuskan): memotong dari master, atau membuat gambar baru dengan
deskripsi terkunci dari master (proporsi dan ciri di atas).
Apapun caranya, hasilnya harus satu desain yang sama, bukan campuran.

## Yang diserahkan ke builder (belum diputuskan di sini)

- Nama file dan komponen baru untuk pet, dan di mana tepatnya ia
  dipasang di DesktopView.
- Daftar tes (termasuk tes larangan hardcode yang sudah ada) dan cara
  verifikasi visual live di Finto Desk.
- Cara simpan posisi pet dan ukuran pastinya.
- Cara potong/buat aset dari master dan daftar file aset finalnya.
- Nilai lapisan (z-index) dan waktu animasi idle yang tepat.

## Pertanyaan terbuka untuk Pengambil Keputusan

1. Pemetaan keadaan ke ekspresi/pose di tabel atas sudah cocok?
2. "Lagi bekerja" = saat agent streaming atau langkah live berjalan — benar?
3. Posisi pojok kanan bawah dan ukuran awal sekitar 120px sudah cocok?
4. Avatar chat ikut diganti ke mode master dalam kerja ini juga,
   atau pet dulu dan avatar chat menyusul terpisah? — DIJAWAB Pengambil Keputusan
   23 Nov 10:21: pet dulu aja. Avatar chat menyusul terpisah.
5. Aset: potong dari master, atau buat gambar baru dari deskripsi
   terkunci master?

## Keputusan tambahan (Pengambil Keputusan, 23 Nov 10:29-10:30, jawab satu-satu)

- Prioritas keadaan: kalau agent lagi kerja dan ada temuan baru barengan,
  yang diutamakan yang lagi kerja (Analitis). Pengambil Keputusan: "Utamain yang lagi
  kerja ga sih." Usulan (belum dikonfirmasi): Membantu tampil
  sesudah kerja selesai kalau temuannya masih belum dibaca.
- Error: pose terjatuh ke depan, bentuk chibi, sesuaikan dengan
  proporsi master.
- Aset: cuma ada master utuh itu doang. Tidak ada file PNG transparan
  terpisah per ekspresi/pose/mode, baik di Pengambil Keputusan maupun Pak Oscar.
  Aset harus dibuat baru dari master.
- Sembunyi: pet bisa disembunyikan. Perlu tab baru di Settings yang
  mengatur pet ini.
- Layar sempit/sentuh: pet tetap muncul juga di mode narrow.
  Usulan (belum dikonfirmasi): ukurannya diperkecil.
- Masih terbuka: kapan Celebration berhenti dan kembali diam, kapan
  Membantu berhenti, posisi pojok + ukuran awal, dan cara buat aset
  (potong dari master atau gambar baru dari deskripsi terkunci).

- Overlay (Pengambil Keputusan, 23 Nov 10:46, balas temuan desk-hint): pet menimpa desk-hint saja, karena pet bisa digeser; pet berupa overlay.
