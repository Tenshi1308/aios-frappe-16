# Sales Command Center — Design Doc (draf untuk Ten baca)

Tanggal: 24 Nov 2026
Status: DRAF — menunggu persetujuan Ten. Bukan perintah implementasi.
Asal: kandidat ronde 2 no. 6 di rencana maksimalisasi Sales (Bagian E), dipilih Ten 24 Nov 2026 setelah diskusi daily driver.

## Maksudnya apa, dan kenapa sekarang

Staf Sales di perusahaan client membuka Finto Desk tiap pagi untuk kerja.
Hari ini, yang harus dikerjakan itu nyebar: peringatan masuk sebagai pesan
di chat agent, modulnya sendiri-sendiri (Penawaran, Order, Tagihan,
Pengiriman, Customer, Item, Harga Item). Tidak ada satu tempat yang
menjawab "hari ini apa yang paling penting buat Sales?"

Sales Command Center adalah satu halaman beranda buat Sales di dalam
Finto Desk. Buka halaman ini dulu, langsung kelihatan angka penting,
peringatan, dan daftar kerja hari ini, semua di satu layar. Klik satu
baris langsung membuka dokumennya.

Kenapa ini dulu, bukan fitur Sales yang lain: saran produk berikutnya dan
perkiraan penjualan lebih terasa buat agent dan buat pimpinan, bukan buat
staf harian. Layar komando ini yang paling terasa langsung tiap hari buat
orang yang memakai Finto, dan itu yang bikin Finto mau dipakai sebagai
daily driver. Tujuannya: memudahkan agent Sales sekaligus memudahkan
orangnya.

## Siapa yang memakai

- Karyawan Sales perusahaan client, pengguna Finto Desk. Mereka yang
  membuka halaman ini tiap pagi dan mengerjakan daftarnya.
- Agent Sales tetap ada di samping sebagai pembantu. Agent tidak
  memutuskan, tidak membuat draf atau order sendiri.
- Bukan untuk customer. Customer tidak melihat halaman ini.

## Yang dibangun (versi pertama, Sales saja)

Satu halaman beranda Sales di Finto Desk, berisi:

1. Kartu angka: total penjualan bulan ini dan naik turunnya dibanding
   periode sebelumnya; berapa penawaran yang berubah jadi order;
   order yang masih aktif; yang belum dikirim; yang belum ditagih;
   tagihan yang belum dibayar.
2. Grafik bulanan: tren penjualan per bulan, biar kelihatan arahnya.
3. Briefing singkat dari agent: ringkasan pagi ini, hal apa saja yang
   butuh perhatian, disusun dari temuan 8 detektor proaktif Sales yang
   sudah ada (Tahap 1, 2, 3).
4. Daftar tindakan hari ini: urut dari yang paling penting, tiap baris
   bisa diklik dan membuka dokumen atau daftar yang bersangkutan.

Cara membangunnya (usulan, yang memastikan adalah investigasi):
depannya dibangun di Vue sebagai pengayaan jendela bidang Sales yang
sudah ada (DomainWindow.vue: kartu angka, jalan pintas, ajakan tanya
agent), bukan sebagai halaman Workspace Frappe; belakangnya ikut cara
resmi Frappe untuk ambil data dan aturan yang sudah ada. Bukan
membangun sistem dashboard baru dari nol. Prinsip Ten 24 Nov 2026:
frontend Vue, backend Frappe ikut cara resmi Frappe.

## Yang diputuskan Ten (24 Nov 2026)

- Sales dulu saja. Kalau Sales sudah jadi dan diterima, baru bidang lain
  (Finance, Accounting, Purchasing) mengikuti pola yang sama.
- Tiap bidang punya halaman sendiri-sendiri, bukan digabung jadi satu
  halaman raksasa. Alasannya: angka dan kerjaan tiap bidang beda, dan
  mencampur semuanya bikin bingung dan berisiko menampilkan bidang yang
  seharusnya tidak aktif.
- Halaman yang bidangnya dimatikan ikut tidak muncul. Ini mengikuti
  aturan aktivasi cabang per client yang sudah ada: kalau Sales mati,
  beranda Sales tidak tampil, sama seperti ikon dan tab Sales yang
  hilang kemarin.
- Halaman ini berdiri sendiri sebagai beranda bidang. Bukan di dalam
  satu modul (bukan di dalam daftar Sales Order, misalnya), dan bukan
  gelembung chat-nya pet Fino. Fino tetap peliharaan di pojok layar,
  urusannya interaksi kecil, bukan dashboard.

## Yang TIDAK masuk

- Bukan dashboard gabungan semua bidang sekaligus.
- Bukan pengganti chat agent. Chat agent tetap ada, dan halaman ini
  tidak menggantikan percakapan dengan agent.
- Bukan pembuat draf atau order otomatis. Aturan yang sudah dikunci
  tetap berlaku: agent hanya memberi tahu, draf dibuat hanya bila
  karyawan meminta.
- Bukan portal customer, bukan saran produk berikutnya, bukan perkiraan
  penjualan, bukan penjelasan harga dan promo. Itu kandidat lain,
  dikerjakan terpisah bila Ten memilihnya nanti.
- Bukan bidang baru. Freeze Lapis B tetap berlaku: 4 bidang aktif,
  tidak ada bidang baru.
- Bukan mengubah modul Sales yang sudah ada. Modul tetap seperti
  sekarang; yang baru adalah halaman ringkasannya.

## Batasan yang sudah dikunci dari kerja sebelumnya

- Kanal: Desk dulu, Telegram hanya bila pengguna jauh dari Desk.
- Wewenang: hanya memberi tahu, draf tetap menunggu disuruh.
- Data harus hidup: angka dan daftar di halaman ini dibaca dari data
  ERP yang sebenarnya saat itu, bukan angka contoh yang ditulis tangan.
  Untuk membangun dan memverifikasi boleh memakai data contoh berlabel
  DEMO yang bisa dibersihkan, seperti pola Tahap 1-3.
- Tidak ada push tanpa perintah eksplisit Ten. Commit lokal setelah
  verifikasi berhasil.
- Persetujuan atas rencana ini BUKAN persetujuan atas isi draf
  perintah ke builder. Tiap draf dibaca Ten dulu sebelum dikirim.

## Pendekatan yang dipertimbangkan

1. Sales dulu, bidang lain mengikuti pola yang sama (DIPILIH Ten).
   Untungnya: satu pola dibuktikan dulu sampai diterima, baru diulang
   ke bidang lain dengan lebih cepat. Ruginya: Finance, Accounting,
   dan Purchasing harus menunggu giliran.
2. Empat bidang sekaligus (DITOLAK untuk sekarang). Untungnya:
   semua bidang langsung punya beranda. Ruginya: empat kali kerja,
   angka tiap bidang beda-beda, tidak bisa sekadar menyalin kartu
   Sales. Risiko salah besar.
3. Satu dashboard gabungan semua bidang (DITOLAK). Untungnya: satu
   tempat untuk semua. Ruginya: mencampur bidang yang berbeda,
   membingungkan, dan berisiko menampilkan bidang yang dimatikan.
4. Hanya memperkaya pesan chat agent (DITOLAK sebagai pengganti).
   Untungnya: tidak ada halaman baru. Ruginya: justru itu masalahnya
   hari ini, peringatan sudah nyebar di chat dan harus di-scroll.

## Yang masih diserahkan ke investigasi (belum diputuskan)

Ini yang harus dijawab draf investigasi sebelum implementasi, dan Ten
yang memutuskan bentuk akhirnya dari laporan itu:

1. Daftar kartu yang wajib ada di versi pertama. Usulan awal dari
   temuan 19 Nov: total penjualan + pertumbuhan, konversi penawaran,
   order aktif, pending kirim/tagih, tagihan belum dibayar, performa
   partner/territory, grafik bulanan, briefing agent. Catatan jujur:
   partner dan territory belum ada di daftar DocType yang diizinkan
   AIOS (17 DocType, tidak mencakup Sales Partner, Territory, dan
   kawan-kawan), jadi kartu itu mungkin harus ditunda atau butuh
   perluasan daftar — investigasi yang memastikan.
2. Dari mana tiap kartu mengambil datanya: DocType dan field apa,
   dihitung langsung saat halaman dibuka atau dihitung berkala.
3. Isi briefing agent: apakah ringkasan dari 8 detektor yang sudah
   ada, atau ada tambahan lain. Bagaimana briefing itu dibuat.
4. Cara masuk ke halaman ini: dari mana pengguna membukanya
   (menu Start, ikon desktop, atau jadi halaman pertama saat membuka
   Sales). Belum diputuskan.
5. Klik kartu atau baris daftar itu membuka apa persisnya: daftar
   yang sudah tersaring, atau dokumennya langsung.
6. Cara halaman ini mengikuti cabang aktif tanpa bocor. Pelajaran
   20 Nov: saat Sales dimatikan, ikon dan tab hilang, tapi pencarian
   dan modul masih bisa dibuka. Investigasi harus memastikan beranda
   ini tidak bocor seperti itu.
7. Model builder untuk investigasi dan implementasi. Diputuskan saat
   Ten membaca draf, seperti pola sebelumnya.

## Sukses itu kelihatan seperti apa

Pagi hari, staf Sales membuka Finto, membuka beranda Sales, dan dalam
satu layar tahu: penjualan bulan ini bagaimana, penawaran mana yang mau
habis, order mana yang belum dikirim atau ditagih, dan apa tiga hal
pertama yang harus dikerjakan hari ini. Klik satu baris langsung sampai
ke dokumennya. Tidak perlu keliling modul atau meng-scroll chat untuk
mencari tahu.

## Langkah berikut (sesuai alur Ten)

1. Ten membaca dan menyetujui draf desain ini (atau mengoreksinya).
2. Muse menulis plan kerja, Ten menyetujui plan itu.
3. Muse investigasi sendiri (baca kode dan dokumen, tanpa mengubah
   kode), lalu menulis draf investigasi untuk Ten baca.
4. Ten menyetujui draf investigasi, baru dikirim ke builder.
5. Builder investigasi, Muse memverifikasi laporannya, lapor ke Ten.
6. Muse menulis draf implementasi, Ten menyetujui, baru dikirim ke
   builder. Builder implementasi, Muse verifikasi, Ten verifikasi
   manual.

Sumber: rencana-maksimalisasi-sales.md Bagian E no. 6;
investigasi-maksimalisasi-sales-temuan.md baris 135 (Sales Command
Center, sedang; KPI + grafik bulanan + AI Sales Briefing; mekanisme
standar Frappe Workspace); docs-repo 07-referensi-kompetitor-ai-erp.md
(workspace per peran, tampilan Finance vs Sales berbeda sesuai
pekerjaan); diskusi Ten-Muse 24 Nov 2026 (daily driver, per bidang
sendiri-sendiri, Sales dulu).

Koreksi 24 Nov 2026 (Ten): kutipan "mekanisme standar Frappe
Workspace" di atas adalah asal idenya, bukan cara membangunnya.
Cara membangunnya yang benar ada di "Cara membangunnya": depan Vue
(pengayaan DomainWindow.vue), belakang ikut cara resmi Frappe.
