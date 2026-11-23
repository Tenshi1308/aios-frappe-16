# Desain Revisi: Pet Fino V2 — Menempel Mengikuti Konteks + Warna Ikon Bidang

Tanggal: 23 November 2026
Status: DRAF UNTUK DIREVIEW. V1 sudah selesai dan DITERIMA apa adanya (23 November 2026), termasuk parallax seluruh badan yang mengikuti kursor. Semua keputusan revisi ini sudah DIKUNCI Pengambil Keputusan (sebagian sekitar 19:02–19:03 WIB, sisanya 23 November 2026, 19:19–19:20 WIB). Tidak ada lagi pertanyaan terbuka; draf ini siap lanjut ke alur utama.

Acuan: desain v1 `design-pet-fino-finto-desk-2026-11-23.md` (dikunci 23 November 2026) dan plan v1 `plan-pet-fino-2026-11-23.md`.

## Maksud dan alasan

V1 menaruh Fino diam di pojok kanan bawah desktop. Revisi ini membuat Fino
ikut ke tempat pengguna sedang bekerja: Fino berpindah halus ke jangkar
(anchor) yang sesuai konteks — Start, jendela bidang, chat agent, atau
pencarian — lalu menetap di sana selama konteks itu aktif. Tujuannya Fino
terasa menemani pekerjaan yang sedang dilakukan, bukan hanya menghias
pojok desktop.

Alasan kedua: ikon desktop v1 memakai tile glass yang seragam dan datar.
Revisi ini mengembalikan warna tiap bidang ke ikonnya, supaya tiap bidang
langsung dikenali dari warnanya, sementara tile tetap glass.

## Tujuan

1. Fino berpindah halus mengikuti konteks yang sedang aktif, dan menetap
   di jangkar konteks itu selama konteksnya aktif.
2. Fino kembali ke pojok kanan bawah (perilaku v1) bila tidak ada
   konteks yang aktif.
3. Fino menemani balasan agent di chat AI Agents, di tepi panel chat
   sejajar bubble balasan agent, selama agent memberikan teks; begitu
   juga saat chat AI Agents dalam mode fullscreen.
4. Fino berada di samping judul jendela/module tiap bidang yang sedang
   aktif, dan mengikuti jendela/module terakhir yang dibuka atau
   diklik pengguna.
5. Fino berada di pojok kiri atas jendela pencarian saat pencarian
   dibuka, berpose seolah siap mencari; saat pengguna mengetik, Fino
   berpose seolah sedang mencarikan sesuatu.
6. Ikon desktop tiap bidang diberi warna yang sesuai dengan bidangnya,
   di atas tile glass Finto.

## Bukan tujuan

- Fino tidak berjalan atau terbang sendiri keliling desktop (lanjutan B
  v1, tetap diparkir). Pose berjalan hanya ditampilkan selama Fino
  meluncur antar jangkar, satu pose per arah, bukan Fino berjalan
  sendiri tanpa tujuan.
- Fino tidak berbicara, tidak membuka jendela, dan tidak menggantikan
  panel agent. Fino hanya menunjukkan keadaan lewat ekspresi dan pose,
  dan menemani dari jangkar konteks.
- Mata Fino tidak mengikuti kursor secara terpisah seperti avatar
  pendamping berlapis (pendekatan C v1, ditolak untuk v1; parallax
  seluruh badan v1 DITERIMA apa adanya dan tetap dipakai).
- Tidak ada perubahan pada isi modul, data, atau cara agent bekerja.
- Avatar chat tidak ikut dalam revisi ini; menyusul terpisah seperti
  yang sudah diputuskan di v1.

## Anti-tujuan (yang membuat kerja ini gagal walau kodenya jalan)

- Fino menutupi teks, judul jendela, kolom ketik, atau tombol yang
  sedang dipakai pengguna.
- Fino berpindah mendadak, melompat, atau berpindah terus-menerus
  sampai mengalihkan perhatian dari kerja.
- Fino melawan tarikan pengguna: pengguna menggeser Fino, lalu Fino
  langsung kembali sendiri tanpa ada perubahan konteks.
- Fino menempel di jangkar yang salah (misalnya tetap di jendela lama
  sesudah pengguna pindah ke jendela lain).
- Warna ikon bidang tidak terbaca di salah satu mode warna (Mode
  Terang atau Mode Gelap).
- Fino tampil dengan dua desain berbeda di tempat yang berbeda
  (aturan konsistensi v1 tetap berlaku).

## Batasan

- Hanya di brand Finto. Di brand Ekasa, pet tidak muncul dan ikon
  desktop tetap seperti sekarang.
- Warna, ukuran, blur, dan jarak hanya boleh memakai token yang sudah
  ada di tokens.css. Tidak boleh menulis warna atau ukuran langsung
  di komponen.
- Pet dan ikon desktop hanya mengubah tampilan depan (frontend).
  Tidak ada perubahan data, migrasi, atau push tanpa perintah eksplisit.
- Aset Fino lama (mata coklat, outfit empat bidang) tidak dipakai lagi
  untuk pet maupun avatar chat.
- Kerja dibagi fase: fase investigasi dulu (baca kode saja, tanpa ubah
  kode), baru fase implementasi setelah laporan investigasi direview
  dan disetujui untuk lanjut.
- Prioritas keadaan v1 tetap berlaku tanpa perubahan: error > kerja >
  selesai > perhatian > berpikir > diam. Keadaan error dan fallen
  mengalahkan posisi: saat fallen, Fino diam sampai diklik untuk
  ditolong, tidak ikut berpindah mengikuti konteks.
- Tile glass tetap dipakai di brand Finto; di brand Ekasa tile tetap
  solid seperti sekarang.

## Yang sudah dikunci di v1 (jangan dibuka lagi)

- Brand: Finto Desk / Finto OS saja. Bukan Ekasa Desk.
- Master baru adalah satu-satunya acuan Fino: burung/elang biru,
  jambul biru ujung lime, jubah navy trim emas + medali F, paruh dan
  kaki kuning emas, mata biru terang, wajah dan dada putih, proporsi
  kepala 26%, badan 34%, kaki 20%, ekor 20%, palet navy #0B1F3B,
  biru #0E63FF, cyan #00D4C8, lime #A7F432, violet #8B5CF6.
- Pet v1 = pendekatan A (satu PNG transparan per keadaan, diganti
  sesuai keadaan) + bisa digeser. Tujuh aset: idle, thinking,
  working, celebration, attention, error, fallen (1024x1024, RGBA,
  sudut alpha 0).
- Keputusan 1-8 v1 (23 November 2026, 16:24-16:26): perbaiki 4 aset;
  pet overlay paling atas; tile glass memakai color
  var(--desk-fg, var(--fg)), glass hanya di :root[data-brand='finto'];
  update assert tes lama; visibilitas dan posisi di localStorage
  dengan kunci 'aios.desk.pet.visible' dan 'aios.desk.pet.position';
  tab Pet hanya saat brand Finto, ikon 'sparkle'; done 1,5 detik,
  error singkat lalu fallen, fallen diam sampai diklik; attention
  berhenti bila jendela Insight Proaktif dibuka ATAU pet diklik.
- Posisi awal v1: pojok kanan bawah, di atas taskbar, ukuran awal
  sekitar 120px, mode narrow sekitar 84px; posisi dijepit di dalam
  viewport saat resize atau pindah narrow.
- Parallax v1 DITERIMA apa adanya (23 November 2026, 18:56): seluruh
  badan (gambar PNG) bergeser dan miring sedikit mengikuti kursor,
  karena mata dan muka menyatu di dalam satu gambar per pose dan
  tidak bisa bergerak terpisah. Revisi ini tidak mengubahnya.

## Yang baru diusulkan di revisi ini

### Tabel jangkar (anchor) Fino

Fino menempel di satu jangkar pada satu waktu. Jangkar dipilih dari
konteks yang sedang aktif, dengan urutan sebagai berikut:

| Konteks aktif | Jangkar Fino | Pose |
|---|---|---|
| Tidak ada jendela terbuka | Pojok kanan bawah desktop, di atas taskbar (perilaku v1) | Sesuai keadaan (tabel v1) |
| Start dibuka | Kanan atas Start | Sesuai keadaan (tabel v1) |
| Chat AI Agents dibuka | Tepi panel chat, sejajar bubble balasan agent (DIKUNCI) | Sesuai keadaan (tabel v1); menemani selama agent memberikan teks |
| Chat AI Agents mode fullscreen | Tepi panel chat, sejajar bubble balasan agent (DIKUNCI) | Sesuai keadaan (tabel v1) |
| Jendela/module bidang dibuka | Samping judul jendela/module bidang itu | Sesuai keadaan (tabel v1) |
| Beberapa jendela terbuka | Samping judul jendela/module terakhir yang dibuka atau terakhir diklik pengguna (dari sisi client) | Sesuai keadaan (tabel v1) |
| Pencarian dibuka | Pojok kiri atas jendela pencarian | Siap mencari (lihat bagian Pose pencarian) |
| Pengguna mengetik di pencarian | Pojok kiri atas jendela pencarian | Sedang mencari (lihat bagian Pose pencarian) |

Contoh urutan yang diminta: tiga jendela terbuka (Finance, AI Agents,
Tentang Finto OS); yang terakhir dibuka adalah module Finance, maka
Fino berada di Finance. Bila pengguna mengklik jendela AI Agents,
Fino berpindah mulus ke AI Agents.

### Cara berpindah

- Perpindahan antar jangkar dilakukan halus dengan transisi pelan
  (durasi dan easing memakai token, bukan nilai literal).
- Bila pengguna menutup Start atau meminimalkan jendela aktif, Fino
  pindah ke konteks berikutnya: jendela aktif lain bila ada, kalau
  tidak ada kembali ke pojok kanan bawah (jangkar default).
  (DIKUNCI 19:19.)
- Bila `prefers-reduced-motion` aktif, Fino langsung pindah tanpa
  animasi.

### Aturan drag (DIKUNCI)

- Kalau pengguna menggeser Fino secara manual, Fino mengikuti
  geseran itu dan diam di tempat hasil geseran.
- Kalau ada pemicu konteks (misalnya membuka atau mengklik jendela
  lain), Fino kembali ke jangkarnya.

### Perubahan ukuran saat berpindah (DIKUNCI)

- Ukuran Fino HANYA berubah selama Fino sedang meluncur antar
  jangkar; ukuran tidak pernah berubah saat Fino diam.
- Perubahan ukuran memakai transisi skala halus ease-in-out sekitar
  400ms, sinkron dengan gerakan meluncur (durasi yang sama dengan
  luncuran, memakai token durasi yang sama).
- Skala seragam (uniform, rasio aspek dijaga) lewat transform scale,
  bukan dengan mengubah width/height.
- Selama meluncur, Fino memakai pose berjalan (berjalan-kiri atau
  berjalan-kanan, dipilih dari arah gerakan), supaya otak membaca
  gerakan itu sebagai "Fino berjalan ke sana", bukan "Fino mengecil".
- Alasannya: kalau ukuran berubah mendadak, linear, atau tanpa
  gerakan, tampilannya akan terasa aneh seperti mengembang atau
  mengempis. Perubahan ukuran itu aman karena dibungkus gerakan:
  Fino adalah overlay sehingga tidak mendorong layout apa pun, dan
  ukuran yang mengecil saat menempel justru melindungi konten
  (judul, bubble, kolom ketik) dari tertutup.
- Larangan: tanpa transisi (ukuran berubah mendadak); easing linear;
  skala berubah saat Fino diam.

### Pose pencarian

- Saat pencarian dibuka, Fino berpose seolah siap mencari sesuatu.
- Saat pengguna mengetik di pencarian, Fino berpose seolah sedang
  mencarikan sesuatu.
- DIKUNCI (23 November 2026, 19:19): pakai ulang pose yang sudah
  ada — siap memakai pose idle, sedang mencari memakai pose
  thinking. Tidak ada aset pose pencarian baru.

### Warna ikon bidang

- Tiap bidang sudah punya color token (`d.colorToken` di DesktopView,
  dipakai untuk alas solid saat brand bukan Finto).
- Revisi ini menerapkan warna bidang ke glyph (gambar ikon) di atas
  tile glass Finto; tile tetap glass, tidak kembali ke alas solid.
- Kontras warna tiap bidang harus dicek di Mode Terang dan Mode
  Gelap, karena warna yang terbaca di satu mode belum tentu terbaca
  di mode lainnya.

## Keputusan yang dikunci di revisi ini (23 November 2026, sekitar 19:02–19:03 WIB dan 19:19–19:20 WIB)

1. **Jangkar chat:** tepi panel chat, sejajar bubble balasan agent
   (bukan menempel langsung ke bubble). Karena tepi panel stabil,
   soal Fino mengikuti scroll tidak lagi relevan.
2. **Aturan drag:** kalau pengguna menggeser Fino secara manual,
   Fino mengikuti geseran itu dan diam di tempat hasil geseran;
   kalau ada pemicu konteks (misalnya membuka atau mengklik jendela
   lain), Fino kembali ke jangkarnya.
3. **Sakelar gerakan di tab Pengaturan Pet Fino:** kebutuhan ini
   DIKUNCI — tab Pet Fino mendapat sakelar untuk mematikan gerakan,
   bagi pengguna yang tidak suka gerakan. Nama sakelar diusulkan
   "Gerakan halus". Saat sakelar dimatikan, Fino pindah langsung
   tanpa luncuran halus. Ruang lingkup DIKUNCI 19:20: sakelar
   mematikan SEMUA gerakan — luncuran halus antar jangkar DAN
   parallax kursor; napas idle tetap jalan.
4. **Fallen tidak teleport:** saat fallen, Fino tidak berpindah
   jangkar dan tidak teleport; dia harus diklik/dibangunkan dulu.
5. **Seluruh usulan Reviewer di draf sebelumnya DISETUJUI:**
   jangkar default, transisi pelan, reduced motion, prioritas
   keadaan menang atas posisi, Start ditutup/window diminimalkan ke
   konteks berikutnya, kontras warna.
6. **Aset berjalan:** Fino berjalan ke kiri dan Fino berjalan ke
   kanan (satu pose per arah, ditampilkan selama Fino meluncur
   antar jangkar, arah dipilih dari arah gerakan). Siklus jalan
   penuh (banyak frame) di luar scope.
7. **Aturan perubahan ukuran saat meluncur:** lihat bagian
   "Perubahan ukuran saat berpindah" di atas (hanya selama
   meluncur, ease-in-out sekitar 400ms sinkron dengan luncuran,
   skala seragam via transform scale, pose berjalan selama
   meluncur; larangan: tanpa transisi, easing linear, skala saat
   diam).
8. **Ukuran docked (DIKUNCI 19:19):** sekitar 64px di samping judul
   jendela, sekitar 84px di samping bubble chat. Dicoba pakai angka
   itu dulu.
9. **Pose pencarian (DIKUNCI 19:19):** pakai ulang — siap = idle,
   sedang mencari = thinking. Tidak ada aset pose pencarian baru.
10. **"Start" (DIKUNCI 19:19):** menu Start (flyout) yang sudah ada
    di Desk.
11. **Jangkar saat jendela aktif diminimalkan (DIKUNCI 19:19):**
    pindah ke konteks berikutnya (jendela aktif lain, atau pojok
    default bila tidak ada).
12. **Eskalasi poke (DIKUNCI 19:19):** poke 1–3x reaksi normal,
    poke 4–6x pose bete, poke 7x pose marah sebentar (sekitar 2
    detik) lalu kembali idle; hitungan poke dalam jendela 3 detik
    tanpa poke (hitungan reset). Aset bete dan marah DIKUNCI.
13. **Tabel jangkar (DISETUJUI 19:19):** cocok dengan yang
    dibayangkan Pengambil Keputusan.
14. **Warna ikon (DIKUNCI 19:19):** pakai color token yang sudah
    ada, disamakan dengan warna ikon kecil di dalam module/window
    tiap bidang (menjaga konsistensi).
15. **Ruang lingkup sakelar gerakan (DIKUNCI 19:20):** sakelar
    "Gerakan halus" mematikan SEMUA gerakan — luncuran antar jangkar
    DAN parallax kursor (gerakan mengikuti kursor dari v1). Saat
    sakelar dimatikan, Fino pindah langsung tanpa luncuran dan tidak
    lagi mengikuti kursor. Napas idle tetap jalan (animasi halus
    sekali, bukan gerakan yang dimatikan sakelar ini).

## Usulan Reviewer — semua sudah diputuskan (23 November 2026, sekitar 19:02 WIB dan 19:19–19:20 WIB)

1. **Jangkar default:** bila tidak ada jendela terbuka, Fino kembali
   ke pojok kanan bawah (perilaku v1). Tidak ada jangkar baru untuk
   keadaan tanpa konteks. (DISETUJUI.)
2. **Drag melawan posisi otomatis:** sesudah pengguna menggeser Fino,
   Fino diam di tempat hasil geseran sampai ada perubahan konteks
   berikutnya (jendela dibuka, diklik, ditutup, atau diminimalkan).
   Fino tidak langsung kembali ke jangkar sendiri. (DIKUNCI — lihat Keputusan revisi nomor 2.)
3. **Ukuran saat menempel (docked):** ukuran harus lebih kecil dari
   120px karena judul jendela kecil. Usulan: sekitar 64px di samping
   judul jendela, sekitar 84px di samping bubble chat. DIKUNCI
   19:19: dicoba pakai angka itu dulu; aturan perubahan ukuran saat
   meluncur DIKUNCI (lihat bagian Cara berpindah).
4. **Chat: menempel ke tepi panel, bukan ke bubble:** DIKUNCI —
   Fino menempel ke tepi panel chat (sejajar bubble balasan agent
   yang sedang aktif), bukan ke bubble itu sendiri. Soal mengikuti
   scroll tidak lagi relevan karena tepi panel stabil.
5. **Klarifikasi "Fino memberikan teks":** yang memberikan teks
   adalah agent; Fino menemani bubble balasan agent selama teks
   diberikan. Fino sendiri tidak menulis atau memberikan teks.
6. **Pose pencarian pakai ulang (DIKUNCI 19:19):** siap = idle,
   sedang mencari = thinking. Tidak ada aset pose pencarian baru.
7. **Gerakan halus dan reduced motion:** transisi pelan antar
   jangkar; bila `prefers-reduced-motion` aktif, pindah langsung
   tanpa animasi. (DISETUJUI; ditambah sakelar gerakan di Pengaturan,
   lihat Keputusan revisi nomor 3.)
8. **Prioritas keadaan tetap menang atas posisi:** error dan fallen
   mengalahkan perpindahan jangkar; fallen diam sampai diklik.
   (DISETUJUI; fallen tidak teleport, lihat Keputusan revisi nomor 4.)
9. **Tutup dan minimasi:** saat Start ditutup atau jendela aktif
   diminimalkan, Fino pindah ke konteks berikutnya (jendela aktif
   lain, atau pojok default bila tidak ada). (DISETUJUI.)
10. **Warna ikon:** warna bidang diterapkan ke glyph ikon di atas
    tile glass Finto, tile tetap glass; cek kontras di Mode Terang
    dan Mode Gelap. (DISETUJUI; DIKUNCI 19:19: pakai color token yang
    sudah ada, disamakan dengan warna ikon kecil di dalam
    module/window tiap bidang.)
11. **Sakelar gerakan di tab Pengaturan Pet Fino (DIKUNCI sebagai
    kebutuhan; ruang lingkup DIKUNCI 19:20):** tab Pet Fino mendapat
    sakelar untuk mematikan gerakan. Nama diusulkan "Gerakan halus".
    Saat dimatikan, Fino pindah langsung tanpa luncuran halus.
    Ruang lingkup: sakelar mematikan SEMUA gerakan — luncuran halus
    antar jangkar DAN parallax kursor; napas idle tetap jalan.
12. **Eskalasi poke (DIKUNCI 19:19):** poke 1–3x reaksi normal
    seperti sekarang; poke 4–6x pose bete (annoyed); poke 7x pose
    marah (angry) sebentar saja lalu kembali idle. Hitungan poke
    dalam jendela waktu 3 detik tanpa poke (hitungan reset); durasi
    marah sekitar 2 detik lalu kembali idle. Butuh 2 aset baru
    (bete, marah) — DIKUNCI.

## Keputusan Pengambil Keputusan (23 November 2026, 19:19–19:20 WIB)

1. **Ukuran docked — DIKUNCI 19:19:** sekitar 64px di samping
   judul jendela, sekitar 84px di samping bubble chat. Dicoba pakai
   angka itu dulu. Alasan Reviewer bahwa perubahan ukuran itu aman:
   perubahan dibungkus gerakan meluncur (transisi skala halus), Fino
   adalah overlay sehingga tidak mendorong layout apa pun, dan ukuran
   yang mengecil saat menempel justru melindungi konten dari tertutup.
   Aturan perubahan ukuran saat meluncur sendiri DIKUNCI (hanya
   selama meluncur, ease-in-out sekitar 400ms, skala seragam via
   transform scale, pose berjalan selama meluncur).
2. **Aturan drag melawan posisi otomatis — DIKUNCI:** sesudah
   pengguna menggeser Fino, Fino diam di tempat hasil geseran;
   kalau ada pemicu konteks (misalnya membuka atau mengklik
   jendela lain), Fino kembali ke jangkarnya.
3. **Menempel ke bubble atau ke tepi panel chat — DIKUNCI:** tepi
   panel chat, sejajar bubble balasan agent. Soal mengikuti scroll
   tidak lagi relevan karena tepi panel stabil.
4. **Pose pencarian — DIKUNCI 19:19:** pakai ulang pose yang ada
   (siap = idle, sedang mencari = thinking). Tidak ada aset baru.
5. **Yang dimaksud "Start" — DIKUNCI 19:19:** menu Start (flyout)
   yang sudah ada di Desk.
6. **Jangkar saat jendela aktif diminimalkan — DIKUNCI 19:19:**
   Fino pindah ke konteks berikutnya (jendela aktif lain, atau pojok
   default bila tidak ada).
7. **Eskalasi poke — DIKUNCI 19:19:** poke 1–3x normal, 4–6x
   bete, 7x marah sebentar lalu idle. Angka DIKUNCI: jendela waktu
   3 detik tanpa poke (hitungan reset), durasi marah sekitar 2 detik.
8. **Ruang lingkup sakelar gerakan — DIKUNCI 19:20:** pertanyaan
   ini menanyakan apakah sakelar "Gerakan halus" mematikan semua
   gerakan (luncuran antar jangkar DAN gerakan mengikuti kursor) atau
   hanya mematikan luncuran antar jangkar saja (gerakan mengikuti
   kursor tetap jalan). Diputuskan: sakelar mematikan SEMUA gerakan.
   Saat sakelar dimatikan, Fino pindah langsung tanpa luncuran dan
   tidak lagi mengikuti kursor. Napas idle tetap jalan (animasi halus
   sekali, bukan gerakan yang dimatikan sakelar ini).

Semua pertanyaan di atas sudah diputuskan; tidak ada lagi pertanyaan
terbuka di draf ini.

## Aset

- Tujuh aset v1 dipakai lagi tanpa perubahan: idle, thinking,
  working, celebration, attention, error, fallen.
- Aset baru yang DIKUNCI: Fino berjalan ke kiri dan Fino berjalan
  ke kanan (satu pose per arah, ditampilkan selama Fino meluncur
  antar jangkar, arah dipilih dari arah gerakan). Siklus jalan penuh
  (banyak frame) di luar scope.
- Aset baru yang DIKUNCI (eskalasi poke dikunci 19:19): Fino bete
  dan Fino marah.
- Aset pose pencarian: tidak ada. Diputuskan pakai ulang (siap =
  idle, sedang mencari = thinking).
- Total aset baru V2: 4 aset (berjalan-kiri, berjalan-kanan, bete,
  marah).
- Bila aset baru dibuat, aset dibuat oleh Reviewer (generate dari
  master lalu cutout transparan), bukan oleh Pelaksana; Pelaksana
  hanya menyalin dan memverifikasi, seperti v1.

## Semua pertanyaan sudah diputuskan (23 November 2026, 19:19–19:20 WIB)

1. Tabel jangkar: DISETUJUI — cocok dengan yang dibayangkan.
2. Semua pertanyaan yang menunggu keputusan sudah dijawab:
   ukuran docked (sekitar 64px judul, sekitar 84px bubble),
   pose pencarian (pakai ulang), definisi Start (menu Start),
   jangkar saat diminimalkan (konteks berikutnya), eskalasi poke
   (dikunci penuh dengan angka), ruang lingkup sakelar gerakan
   (semua gerakan).
3. Eskalasi poke: DISETUJUI penuh — poke 1–3x normal, 4–6x bete,
   7x marah sekitar 2 detik lalu idle; jendela 3 detik tanpa poke
   (hitungan reset).
4. Warna tiap bidang: DIKUNCI — pakai color token yang sudah ada
   (`d.colorToken`), disamakan dengan warna ikon kecil di dalam
   module/window tiap bidang.

Tidak ada lagi pertanyaan terbuka. Draf ini siap lanjut ke alur
utama (investigasi Fase 0).
