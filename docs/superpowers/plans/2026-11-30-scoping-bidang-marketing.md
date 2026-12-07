> **STATUS (2026-12-07): SUPERSEDED UNTUK FASE 1.** Acuan aktif implementasi Fase 1 (pembuatan gambar post di Ekasa Desk) ada di `docs/superpowers/specs/2026-12-07-marketing-poster-design.md` dan `docs/superpowers/plans/2026-12-07-marketing-poster-plan.md`. Dokumen ini dipertahankan hanya sebagai arsip latar & referensi riset Instagram/Meta untuk Fase 2.

# Scoping Bidang Marketing AIOS (30 Nov 2026)

> Versi repo, disesuaikan 7 Des 2026 dari dokumen scoping workspace Muse — path workspace diganti path repo; isi tidak diubah selain itu.

Dokumen investigasi Muse untuk review Ten. Bukan draf prompt untuk builder — builder belum dihubungi, dan tidak ada draf builder di dokumen ini.

## Ringkasan untuk Ten

AIOS mau buka bidang baru: Marketing. Agennya bikin poster/gambar produk client lalu posting ke Instagram. Lampu hijau sudah dari Pak Oscar (30 Nov 2026). Jalur gambar sudah diputuskan dan sudah dites: Agnes AI sebagai utama, Cloudflare sebagai cadangan. Yang masih butuh jawaban Ten ada di Bagian 7 — yang paling mendesak: siapa yang urus aplikasi Meta + App Review untuk posting Instagram, dan sumber berita keyword mau yang mana (yang gratis ternyata tidak boleh dipakai untuk kerjaan komersial).

---

## 1. Tujuan dan latar

### 1.1 Tujuan

Agent Marketing membuat poster/gambar produk untuk client (perusahaan pemakai AIOS), lalu mempostingnya ke Instagram client — dengan alur yang sama ketatnya dengan bidang Sales: tidak ada gambar yang ditunjukkan ke client sebelum lolos verifikasi, dan tidak ada posting sebelum client setuju.

### 1.2 Latar

- AIOS jualan utamanya AI Agent, satu agent per bidang. Marketing akan jadi bidang baru, dengan agent Marketing sendiri.
- Pada 19 Nov 2026, rencana AIOS dibekukan di Lapis B: bidang baru STOP, fokus Sales. Pembukaan freeze ini diputuskan oleh Pak Oscar sendiri — beliau yang mengusulkan bidang Marketing dan memberi lampu hijau pada 30 Nov 2026. Jadi pembukaan freeze ini keputusan pemilik arsitektur, bukan asumsi Muse.
- Masalah yang diselesaikan: client kecil-menengah butuh konten Instagram rutin (poster produk yang nyambung dengan momen terkini) tapi tidak punya desainer. Agen bisa bikin dari foto produk + keyword momen, dengan biaya gambar saat ini $0 di kedua jalur provider.
- Kriteria sukses yang bisa diukur (usulan, perlu persetujuan Ten):
  1. Poster lolos verifikasi orchestrator (bentuk, warna, teks label kebaca, tidak ada teks ngaco).
  2. Produk di poster dikenali sebagai produk yang sama dengan foto referensi.
  3. Posting Instagram berhasil dan tautan/ID posting tercatat.
  4. Tidak ada satu pun posting tanpa persetujuan client.

### 1.3 Istilah yang dipakai di dokumen ini

- **Orchestrator** — agent utama yang memegang percakapan dengan client, membuat plan/concept, dan memverifikasi hasil. Dia tidak menggambar.
- **Sub-agent** — agent pelaksana yang menggambar dari brief ketat. Dia tidak menilai karyanya sendiri.
- **STYLE_BIBLE** — dokumen kunci gaya visual per client (warna, font, tone, larangan). Satu client, satu kunci. Istilah ini dipinjam dari pola referensi (lihat Bagian 5).
- **API** — antarmuka pemrograman, yaitu cara program memanggil layanan lain (mis. memanggil Agnes AI atau Instagram).
- **Graph API / Instagram API** — API resmi Meta untuk membaca dan memposting ke Instagram.
- **App Review** — peninjauan aplikasi oleh Meta: Meta memeriksa aplikasi sebelum aplikasi itu boleh dipakai untuk akun orang lain.
- **Business Verification** — verifikasi bisnis oleh Meta: Meta memeriksa bahwa perusahaan di balik aplikasi itu benar-benar ada.
- **Neuron** — satuan pemakaian Cloudflare Workers AI (10.000 Neuron gratis per hari).
- **Cutout** — memotong produk dari latar fotonya, sehingga yang tersisa hanya produknya saja.
- **Compositing / potong-tempel** — menempel produk hasil cutout ke latar/template lain.

---

## 2. Ruang lingkup dan anti-scope

### 2.1 Ruang lingkup (versi 1)

1. Satu agent Marketing sendiri, mengikuti aturan AIOS "satu agent per bidang". Lintas bidang di-hand off, bukan dikerjakan sendiri.
2. Alur 6 langkah dari Ten (detail di Bagian 3): keyword → pilih → foto produk → plan/concept → setuju → eksekusi gambar → posting.
3. Posting ke Instagram saja (rencana Ten, 30 Nov 2026).
4. Provider gambar: Agnes AI utama, Cloudflare cadangan (detail di Bagian 4).
5. Verifikasi orchestrator atas setiap gambar sebelum ditunjukkan ke client.
6. Dua gate persetujuan: persetujuan plan/concept, dan persetujuan posting.
7. Pencatatan pemakaian per gambar (provider apa, berapa biaya/kuota yang terpakai, untuk client mana).
8. Beranda bidang sendiri di Desk, mengikuti pola Sales Command Center: tiap bidang punya beranda sendiri, dan halaman bidang hilang bila bidang dimatikan.

### 2.2 Anti-scope (tidak dikerjakan di versi 1)

1. Video / short animasi. Pola referensi (claude-animated-shorts) memang bikin video, tapi Marketing versi 1 hanya gambar statis.
2. Posting ke selain Instagram (TikTok, Facebook, WhatsApp, dan lain-lain).
3. Penjadwalan posting otomatis (menjadwalkan posting untuk jam tertentu). Ini pertanyaan terbuka (Bagian 7).
4. Edit generatif yang mengubah produk. Produk harus tetap sama; yang boleh berubah hanya latar/tema.
5. Pengaturan model gambar per client (satu client pakai Agnes, client lain pakai yang lain). Versi 1 pakai satu arsitektur provider untuk semua client: Agnes utama, Cloudflare cadangan.
6. Pembuatan akun Meta, App Review, dan Business Verification oleh agen. Ini kerjaan manusia (Ekasa/client), bukan kerjaan agen — agen hanya memakai token yang sudah disiapkan.
7. Akun Instagram client yang masih akun personal. API Instagram hanya melayani akun Bisnis atau Kreator; mengubah akun personal ke Bisnis/Kreator adalah urusan client, di luar kendali AIOS.
8. Desain template poster baru per client di luar STYLE_BIBLE. Versi 1: satu kunci brand per client, formatnya ditentukan di fase investigasi.

---

## 3. Alur end-to-end

### 3.1 Langkah-langkah

**Langkah 1 — Keyword.** Orchestrator membuat daftar keyword dari dua sumber: produk yang dijual client, dan berita/momen terkini (mis. client mau bikin poster tanggal 10 November → salah satu opsinya Hari Pahlawan). Daftar ditunjukkan ke client. Sumber keyword lihat Bagian 7.

**Langkah 2 — Pilih keyword.** Client pilih dari daftar, atau mengajukan keyword sendiri. Keyword yang dipilih dikunci untuk poster ini.

**Langkah 3 — Foto produk.** Orchestrator minta foto produk/jasa yang dijual. Client mengirim foto. Jalur pengiriman foto (Telegram seperti Sales, atau upload di Desk) masih pertanyaan terbuka (Bagian 7).

**Langkah 4 — Plan/concept.** Orchestrator membuat plan/concept: tema, komposisi, teks poster, dan latar — berdasarkan STYLE_BIBLE client dan keyword yang dipilih.

**Gate persetujuan 1 — Plan/concept.** Client harus setuju dulu. Aturan yang dicopy dari pola referensi: tidak ada eksekusi sebelum plan disetujui. Bila client menolak, orchestrator revisi plan (berapa kali revisi maksimal — pertanyaan terbuka, Bagian 7).

**Langkah 5 — Eksekusi gambar.** Sub-agent menggambar dari brief ketat: foto produk + keyword + tema dikunci. Sub-agent tidak menilai karyanya sendiri.

**Langkah 6 — Verifikasi.** Orchestrator memeriksa hasil gambar terhadap foto produk dan konsep. Yang dicek: bentuk produk sama, warna sama, teks label kebaca, tidak ada teks ngaco, tidak ada objek atau logo tambahan, tidak ada perubahan logo brand. Lolos → tunjukkan ke client. Gagal → sub-agent mengulang (berapa kali maksimal — pertanyaan terbuka, Bagian 7), atau pindah ke provider cadangan (Bagian 4).

**Gate persetujuan 2 — Posting.** Client harus setuju dulu sebelum posting, karena posting itu efek luar dan tidak bisa dibatalkan. Sama seperti persetujuan draf di bidang Sales.

**Langkah 7 — Posting Instagram.** Orchestrator memposting gambar yang sudah disetujui ke Instagram client, lalu mencatat tautan/ID posting dan melaporkannya ke client.

### 3.2 Pembagian kerja

| Pekerjaan | Pemegang |
|---|---|
| Percakapan dengan client | Orchestrator |
| Daftar keyword | Orchestrator |
| Plan/concept | Orchestrator |
| Persetujuan (2 gate) | Client, difasilitasi orchestrator |
| Eksekusi gambar dari brief ketat | Sub-agent |
| Verifikasi hasil vs foto produk + konsep | Orchestrator (bukan sub-agent pembuatnya) |
| Posting ke Instagram | Orchestrator (setelah gate 2 lolos) |
| Pencatatan biaya/kuota per gambar | Sistem (dicatat otomatis) |

### 3.3 Jalur gagal (yang harus ditangani, bukan dibiarkan)

1. Provider utama gagal (error, timeout, promo berakhir) → coba provider cadangan sekali (Bagian 4).
2. Provider cadangan juga gagal → jangan posting apa pun; laporkan ke client bahwa poster tidak bisa dibuat saat ini.
3. Gambar gagal verifikasi berulang → setelah batas ulang tercapai, orchestrator lapor ke client dengan opsi: ubah konsep, ganti foto, atau batal.
4. Client menolak plan → revisi plan sampai batas revisi, lalu tanyakan apakah mau lanjut atau batal.
5. Client menolak hasil gambar yang sudah lolos verifikasi → kembali ke Langkah 4 (revisi plan) atau ganti foto.

---

## 4. Arsitektur provider gambar

### 4.1 Keputusan yang sudah dikunci Ten (30 Nov 2026)

**Agnes AI (agnes-image-2.5-flash) sebagai utama, Cloudflare Workers AI (FLUX.2 klein-4B) sebagai cadangan.**

### 4.2 Agnes AI — utama

- **Kenapa utama:** hasil uji banding 30 Nov 2026 (lihat 4.4) — 3 dari 3 foto lolos di percobaan pertama, dan teks label jauh lebih bagus dari klein-4B.
- **Cara panggil:** POST ke `https://apihub.agnes-ai.com/v1/images/generations`, badan JSON, model `agnes-image-2.5-flash`. Foto referensi dikirim sebagai data URI Base64 di array `image` (top-level). `response_format` harus di dalam `extra_body` (menaruhnya di top-level adalah kesalahan integrasi yang paling umum). Konektor `custom.agnes-ai` milik Muse sudah dibuat dan terverifikasi (bukan kode repo).
- **Batas:** sampai 3 gambar referensi gratis; ukuran output 1K/2K/3K/4K; laju sekitar 10–20 permintaan per menit di 1K.
- **Harga saat ini:** $0 (promo). Harga daftar $0,010–0,024 per gambar.
- **Risiko:** promo bisa berakhir atau berubah harga tanpa pemberitahuan; tidak ada pernyataan izin komersial; tidak ada jaminan uptime; lab kecil (Sapiens AI, Singapura). Mitigasi: Cloudflare cadangan selalu siap; catat biaya per gambar; bila Agnes mulai berbayar, putusan Ten (siapa yang bayar) harus ada sebelum lanjut.

### 4.3 Cloudflare Workers AI — cadangan

- **Kenapa cadangan:** gratis hariannya pasti (10.000 Neuron/hari, reset 00:00 UTC, tanpa kartu) dan lisensi modelnya jelas — FLUX.2 klein-4B itu Apache 2.0, boleh dipakai komersial (terverifikasi dari kartu model resmi di Hugging Face). Konektor `custom.cloudflare` milik Muse sudah dibuat dan terverifikasi (bukan kode repo).
- **Cara panggil:** POST multipart ke `https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/ai/run/@cf/black-forest-labs/flux-2-klein-4b`. Model FLUX.2 menolak badan JSON — multipart wajib. Foto referensi masing-masing harus di bawah 512×512, maksimal 4 gambar (`input_image_0`–`input_image_3`).
- **Batas yang terbukti di tes:** semua teks kecil di label hancur jadi huruf ngaco; filter keamanan Cloudflare memblokir produk berlogo brand terkenal (error 3030, "Your output has been flagged") — di tes kita, sepatu Skechers diblokir 3x dengan 2 prompt berbeda. Kemungkinan penyebab: filter memblokir foto yang menampilkan logo brand terkenal — laporan forum komunitas Cloudflare (Nov 2026): pakaian berlogo Nike selalu kena 3030, logonya dihapus dari foto baru lolos. Jangan dicampur: yang memblokir logo itu filter keamanan layanan, kemungkinan soal merek dagang, bukan soal lisensi (lisensi klein-4B tetap Apache 2.0, boleh komersial).
- **Biaya:** 1 gambar 1024×1024 ≈ 110 Neuron dari jatah 10.000/hari → sekitar 80–95 poster/hari. Tes 30 Nov 2026 menghabiskan ≈ 220 Neuron untuk 2 gambar.

### 4.4 Hasil uji kualitas (30 Nov 2026, sudah dites langsung)

Foto dan prompt SAMA PERSIS di kedua provider: 2 snack Saynara (Keripik Singkong rasa Seblak, Keripik Pisang rasa Milk) + 1 sepatu Skechers. Prompt ketat yang sama (produk harus persis sama, hanya background diganti studio terang minimal, tanpa teks/logo/objek tambahan). Output 1024×1024.

| | Agnes agnes-image-2.5-flash | Cloudflare FLUX.2 klein-4B |
|---|---|---|
| Singkong | Lolos. Semua teks kebaca: "CASSAVA CHIPS", logo "Saynara", "KERIPIK SINGKONG", "#BikinOrangHappy", "SEBLAK". | Lolos, tapi SEMUA teks kecil hancur jadi huruf ngaco. Judul besar masih kebaca. |
| Pisang | Lolos. Semua teks kebaca: "BANANA CHIPS", logo "Saynara", "KERIPIK PISANG", "#BikinOrangHappy", "MILK". | Lolos, tapi SEMUA teks kecil hancur jadi huruf ngaco. Judul besar masih kebaca. |
| Sepatu | Lolos sekali coba. Bentuk, tali, sol, logo "S" utuh; tulisan "SKECHERS" di lidah sedikit cacat tapi kebaca. | GAGAL 3x (2 prompt berbeda), diblokir filter keamanan (error 3030). |
| Teks paling kecil | Masih belum sempurna: keterangan isi/berat di bawah kemasan sebagian ngaco; "100% REAL" kadang terbaca "SOOK REAL". | Hancur semua. |
| Skor | 3/3 lolos | 2/3 lolos |

File hasil: `docs/assets/marketing-test-2026-11-30/` (Agnes: `agnes-*.png`; Cloudflare: `cloudflare-*.png`).

### 4.5 Kapan fallback terjadi

Fallback ke Cloudflare terjadi bila salah satu ini terpenuhi:

1. Agnes mengembalikan error (401/403/429/5xx) atau timeout.
2. Agnes menolak permintaan (mis. promo berakhir, kuota habis, kunci dicabut).
3. Agnes mengembalikan gambar yang gagal verifikasi orchestrator 2x berturut-turut (batas ulang — usulan, perlu putusan Ten).
4. Agnes tidak bisa dipanggil sama sekali (layanan mati).

Aturan fallback: coba Cloudflare sekali untuk poster yang sama. Bila Cloudflare juga gagal atau hasilnya gagal verifikasi, JANGAN posting apa pun — orchestrator lapor ke client bahwa poster tidak bisa dibuat saat ini, dengan alasannya.

### 4.6 Biaya dan siapa yang bayar

- Saat ini $0 di kedua jalur (Agnes promo; Cloudflare 10.000 Neuron/hari gratis).
- Bila Agnes mulai berbayar: harga daftar $0,010–0,024 per gambar. Siapa yang bayar (client vs Ekasa) dan berapa batas biaya per client per hari — masih pertanyaan terbuka (Bagian 7).
- Catatan data: foto produk client diproses di server pihak ketiga (Agnes/Cloudflare). Jangan kirim foto yang client tandai rahasia tanpa izin. [belum dicek: syarat retensi data (berapa lama foto disimpan) masing-masing provider — perlu dicek di fase investigasi.]

---

## 5. Pemetaan pola claude-animated-shorts ke bidang ini

Referensi utama: **mromidev/claude-animated-shorts** (https://github.com/mromidev/claude-animated-shorts) — 5.647 star, 1.135 fork, MIT, dibuat 1 Nov 2026. Skill gratis ini bikin short vertikal 55–70 detik (karakter 2D di dunia 3D, three.js + Remotion, tanpa AI video generator). Pipeline-nya: topic and facts → script → voice → shot plan (`story.ts`) → stills → renders; agents memeriksa frame hasil vs reports + reference frames; hasil akhir render 2K + sound mix. Isinya: SKILL.md, templates, references/STYLE_BIBLE.md (formula visual diukur dari 20 short referensi), 7 laporan terukur, 38 frame referensi, 20 contact sheet (1.200 frame).

Ten konfirmasi 30 Nov 2026: pola skill ini target desainnya ("Betulll, aku mau bikin kyk gitu bgt").

### 5.1 Tabel pemetaan

| Pola referensi (video) | Bidang Marketing (gambar statis) |
|---|---|
| topic and facts (topik + fakta) | Keyword + fakta produk/momen (Langkah 1) |
| script (naskah) | Plan/concept poster: tema, komposisi, teks poster (Langkah 4) |
| voice (suara) | Tidak ada di versi 1 (poster statis, tanpa suara) |
| shot plan (`story.ts`) | Brief ketat eksekusi: foto referensi + keyword + tema + ukuran (Langkah 5) |
| stills (gambar diam) | Poster — deliverable bidang ini |
| renders (render akhir) | Tidak ada — output langsung gambar final |
| agents cek frame vs reports + reference frames | Verifikasi orchestrator: cek hasil vs foto produk + konsep (Langkah 6) |
| STYLE_BIBLE (formula visual) | Kunci brand/style per client (warna, font, tone, larangan) |
| STOP persetujuan storyboard | Gate persetujuan 1 (plan/concept) + gate persetujuan 2 (posting) |

### 5.2 Yang dicopy mentah-mentah

1. **Yang bikin tidak boleh menilai karyanya sendiri.** Sub-agent eksekusi gambar; orchestrator yang memverifikasi. Ini aturan paling penting dari pola referensi.
2. **Tidak ada eksekusi sebelum storyboard disetujui.** Di sini: tidak ada eksekusi gambar sebelum plan/concept disetujui client.
3. **Kunci gaya tertulis (STYLE_BIBLE).** Satu client, satu kunci gaya yang dipakai di semua posternya, supaya hasilnya konsisten antar poster.

### 5.3 Yang TIDAK dicopy

Mesin video (Remotion/three.js), voice, dan sound mix — semuanya tidak relevan untuk gambar statis. Yang dicopy adalah skeleton-nya (pipeline + gate persetujuan + QA), mesin build-nya diganti image generation.

Referensi pendukung (sudah dicek 30 Nov 2026): cth9191/animate (~2.332 star; intake → story check → look check → storyboard → build → delivery; aturan "No animating before the storyboard is approved"); Rourke Heath, "Claude Opus 5.5: How To Make Motion Graphics" (4 langkah: ingredients → approve storyboard → build → sound); docs resmi Anthropic soal skill (https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview).

---

## 6. Penanganan fidelity (kesamaan produk)

### 6.1 Fakta dari tes (30 Nov 2026)

Tidak ada edit generatif yang menjamin produk 100% sama persis. Agnes menjaga teks jauh lebih baik dari klein-4B, tapi teks paling kecil di bawah kemasan masih bisa ngaco. klein-4B menghancurkan semua teks kecil. Jadi "produk sama persis" tidak bisa dijanjikan oleh edit generatif saja.

### 6.2 Tiga tingkat penanganan (usulan)

**Tingkat 1 — Edit generatif penuh (default).** Hasil generate dipakai apa adanya setelah lolos verifikasi orchestrator. Cocok bila teks kecil di label tidak kritis (mis. poster promo yang fokus ke judul besar dan suasana).

**Tingkat 2 — Overlay teks asli.** Hasil generate dipakai sebagai latar/komposisi, lalu teks yang penting (nama produk, harga, teks promo) ditulis ulang di atasnya sebagai teks asli — bukan hasil generate. Jadi teks yang dibaca client selalu benar, walau gambar produknya hasil generate. Cocok bila ada teks promo/harga yang harus tepat.

**Tingkat 3 — Potong-tempel (cutout + template).** Produk dipotong dari foto asli (piksel asli, tidak digambar ulang), lalu ditempel ke latar hasil generate atau template. Produk 100% sama by construction — hanya latarnya yang generatif. Cocok bila client minta label 100% sama. Alat potong yang bisa dipakai: Photoroom, Bria, atau rembg (pustaka open-source) — [belum dicek mana yang paling cocok untuk AIOS; perlu investigasi lanjutan di fase 2].

### 6.3 Aturan pilih tingkat (usulan, perlu persetujuan Ten)

- Client minta label 100% sama → Tingkat 3.
- Poster biasa, teks kecil tidak kritis → Tingkat 1.
- Ada teks promo/harga yang harus tepat → Tingkat 2.
- Bila client tidak menentukan → tanyakan di Langkah 4 (plan/concept), jangan diasumsikan.

### 6.4 Daftar cek verifikasi orchestrator (untuk semua tingkat)

1. Bentuk produk sama dengan foto referensi.
2. Warna produk sama.
3. Teks label kebaca (untuk Tingkat 1: semua teks yang terlihat; untuk Tingkat 2/3: teks overlay/cutout benar).
4. Tidak ada teks ngaco (huruf yang tidak membentuk kata).
5. Tidak ada objek atau logo tambahan yang tidak ada di referensi.
6. Logo brand tidak berubah dan tidak hilang.

---

## 7. Pertanyaan terbuka yang butuh jawaban Ten

### 7.1 Posting Instagram — syarat teknis (sudah diriset 30 Nov 2026)

Hasil riset (dari panduan-panduan yang merujuk docs resmi Meta — docs resmi Meta sendiri belum dibuka langsung di giliran ini, jadi rincian di bawah ini perlu dikonfirmasi ke docs resmi di fase investigasi):

- **Akun harus Bisnis atau Kreator (akun profesional).** API Instagram tidak melayani akun personal sama sekali — akun personal tidak bisa posting lewat API.
- **Dua jalur login.** (a) Instagram Login: akun profesional login langsung ke Instagram, panggilan ke `graph.instagram.com`, izin `instagram_business_basic` + `instagram_business_content_publish`. (b) Facebook Login: akun Instagram ditautkan ke Halaman Facebook, panggilan ke `graph.facebook.com`, izin `instagram_basic` + `instagram_content_publish` + `pages_read_engagement`. Satu aplikasi memakai satu jalur, bukan keduanya. Jalur Instagram Login lebih sederhana bila client tidak punya/tidak mau Halaman Facebook.
- **Butuh aplikasi Meta.** Dibuat di developers.facebook.com, dengan produk Instagram. Aplikasi butuh izin publish di atas.
- **Standard Access vs Advanced Access.** Standard Access (bawaan) hanya berlaku untuk akun yang dikelola pemilik aplikasi — tanpa App Review. Untuk memposting atas nama akun client (akun orang lain), aplikasi butuh **Advanced Access**, yang didapat lewat **App Review + Business Verification**. Ini gerbang terbesar: Meta akan memeriksa aplikasi dan menguji setiap izin yang diminta.
- **Alur posting dua langkah.** (1) Buat wadah media: POST ke `/{ig-user-id}/media` dengan URL gambar + caption → dapat ID wadah. (2) Tunggu wadah berstatus FINISHED, lalu terbitkan: POST ke `/{ig-user-id}/media_publish` dengan ID wadah. Gambar harus berada di URL publik HTTPS (server Instagram yang mengambil gambarnya), format JPEG, ≤8 MB, rasio 4:5 sampai 1.91:1.
- **Batas:** 100 posting terbit via API per akun per 24 jam bergulir.

Sumber: https://rizamo.com/guides/how-to-post-to-instagram-via-api/ ; https://www.postzen.dev/blog/instagram-api-integration-guide ; https://skopx.com/resources/instagram-scheduling-tool-guide

**Pertanyaan ke Ten:**

1. Siapa yang urus aplikasi Meta + App Review + Business Verification — Ekasa atau client? (Ini kerjaan manusia, bisa makan waktu berminggu-minggu.)
   → **Jawaban Ten (1 Des 2026): belum tahu.** Perlu ditanyakan ke Pak Oscar / diputuskan nanti.
2. Apakah client bersedia mengubah akun Instagramnya ke Bisnis/Kreator? Dan apakah perlu ditautkan ke Halaman Facebook, atau cukup jalur Instagram Login saja?
3. Siapa yang pegang token akses Instagram client, dan bagaimana token itu disimpan/diperbarui? (Token Meta kedaluwarsa dan harus diperbarui berkala — mekanismenya perlu dirancang.)
4. Apakah gambar hasil generate perlu di-host di URL publik dulu sebelum posting (syarat API Instagram)? Di mana hostingnya — server Ekasa, atau layanan lain?

### 7.2 Sumber keyword berita/momen (sudah diriset 30 Nov 2026)

**Kalender libur/momen — gratis, bisa langsung dipakai:**

- **Tanggal Merah API** (https://tanggalmerah.upset.dev): gratis, tanpa kunci, tanpa kartu. `GET /api/holidays?year=2026` (daftar libur + cuti bersama per tahun/bulan), `GET /api/check?date=2026-01-01` (cek satu tanggal), `GET /api/years`. CORS aktif.
- **kalender.rezaprama.com** (https://kalender.rezaprama.com/en/api): API publik tanpa kunci. `GET /api/v1/holidays?year=2026&lang=id`, plus workdays, observances (momen keagamaan/budaya, bukan libur), dan konversi kalender. Data CC BY 4.0, kode Apache-2.0.
- **API.MY.ID** (https://api.my.id/en/products.html): API Kalender Libur Indonesia, gratis selamanya.

**Berita — gratisnya ternyata tidak boleh dipakai untuk kerjaan komersial:**

- **GNews** (https://docs.gnews.io/, https://gnews.io/faq): gratis 100 permintaan/hari, 10 artikel per permintaan, jeda 12 jam, riwayat 30 hari, tanpa kartu. Tapi: **paket gratis hanya untuk proyek non-komersial** — proyek komersial wajib paket berbayar (Essential €49,99/bulan, 1.000 permintaan/hari). Jadi gratisnya tidak bisa dipakai untuk poster client.
- **NewsAPI.org**: gratis 100 permintaan/hari, jeda 24 jam, tapi hanya untuk pengembangan/pengujian — tidak boleh dipakai di produksi.
- **NewsData.io**: gratis 200 kredit/hari, jeda 12 jam; izin komersial di paket gratis tidak dinyatakan.
- **GDELT DOC 2.0**: tanpa kunci, tanpa daftar, liputan global banyak bahasa; izin komersial tidak dinyatakan. [belum dicek langsung ke syarat layanannya.]

**Pertanyaan ke Ten:**

5. Untuk berita, pilih yang mana: (a) bayar GNews/NewsAPI (siapa yang bayar?), (b) pakai sumber tanpa kunci (GDELT/RSS Google News) dengan catatan syaratnya dicek dulu di fase investigasi, atau (c) versi 1 hanya pakai kalender libur/momen + keyword dari client sendiri, berita menyusul di versi berikutnya?
   → **Jawaban Ten (1 Des 2026): tidak perlu serumit itu — modelnya sendiri yang mencari infonya lewat pencarian web (seperti pipeline animated shorts Claude di GitHub).** Jadi tidak perlu langganan API berita, tidak perlu GDELT/RSS, dan tidak perlu dibedakan versi 1 vs versi lain untuk sumber keyword.
6. Apakah keyword boleh diambil dari pengetahuan model saja (tanpa API berita), dengan catatan "momen terkini" bisa basi? Atau berita wajib dari sumber live?
   → **Jawaban Ten (1 Des 2026): modelnya mencari sendiri lewat pencarian web** — jadi sumbernya live, bukan sekadar pengetahuan model.

### 7.3 Pertanyaan lain

7. **Jalur foto produk:** client kirim foto lewat mana — Telegram seperti bidang Sales, atau upload di Desk? Foto disimpan di mana, dan berapa lama?
8. **Batas ulang verifikasi:** berapa kali sub-agent boleh mengulang bila gambar gagal verifikasi? (Usulan: 2x, lalu fallback provider, lalu lapor ke client.)
9. **Batas revisi plan:** berapa kali client boleh minta revisi plan/concept setelah disetujui? Apakah revisi setelah eksekusi dikenakan batas juga?
10. **Siapa yang bayar bila Agnes mulai berbayar?** (client vs Ekasa) Dan berapa batas biaya per client per hari?
    → **Jawaban Ten (1 Des 2026): tidak ada yang bayar — tinggal ganti model.** Kalau Agnes mulai berbayar, pindah ke model/provider lain (mis. Cloudflare cadangan) saja.
11. **Privasi foto client:** apakah foto produk + hasil poster boleh disimpan di server Ekasa, dan berapa lama? Apakah ada client yang fotonya tidak boleh dikirim ke layanan pihak ketiga sama sekali?
12. **Beranda + DocType:** apakah bidang Marketing butuh beranda sendiri di Desk (mengikuti pola Sales Command Center)? Apakah perlu DocType baru — aturan anti-bloat AIOS bilang DocType baru hanya dibuat bila domain konfigurasi dan aturan aksesnya beda; bila domainnya sama, gabung ke DocType yang sudah ada. [Perlu investigasi di fase 2.]
13. **Penjadwalan posting:** apakah versi 1 perlu menjadwalkan posting (mis. posting jam 18:00), atau posting langsung saat disetujui saja?

---

## 8. Usulan fase kerja (mengikuti alur AIOS)

Satu prompt = satu pekerjaan. Investigasi dan implementasi tidak pernah dicampur dalam satu prompt. Persetujuan atas plan BUKAN persetujuan atas isi draf prompt.

- **Fase 0 — Selesai (30 Nov 2026).** Riset provider gambar gratis + uji kualitas (Agnes 3/3, Cloudflare 2/3) + konektor (custom.agnes-ai, custom.cloudflare) + keputusan provider (Agnes utama, Cloudflare cadangan).
- **Fase 1 — Dokumen ini (scoping).** Ten review dokumen ini, jawab pertanyaan Bagian 7, dan setujui ruang lingkup + anti-scope. Tanpa persetujuan ini, tidak lanjut ke fase 2.
- **Fase 2 — Investigasi Muse.** Cek kode AIOS (struktur agent per bidang, `llm_client.py`, tool generate_image yang belum ada, penyimpanan hasil gambar, pencatatan biaya/kuota, beranda bidang, DocType yang relevan); buka docs resmi Meta untuk posting Instagram dan konfirmasi rincian Bagian 7.1; cek syarat GDELT/RSS bila Ten memilih jalur itu; cek alat cutout (Photoroom/Bria/rembg) untuk Tingkat 3. Hasil: draf investigasi → Ten setuju → kirim ke builder.
- **Fase 3 — Investigasi builder.** Builder investigasi cari celah/temuan yang terlewat Muse → lapor → Muse verifikasi temuan builder dari kode → lapor ke Ten.
- **Fase 4 — Implementasi.** Muse bikin draf implementasi → Ten setuju → kirim ke builder → builder implementasi → lapor → Muse verifikasi → lapor ke Ten.
- **Fase 5 — Cek manual Ten.** Alur penuh dengan 1 client percobaan (keyword → foto → plan → eksekusi → verifikasi → posting). Belum sesuai → draf perbaikan (ulang dari fase 4). Sudah sesuai → commit lokal; push tetap ditahan sampai Ten memutuskan.

---

## Yang belum dicek

- Rincian docs resmi Meta untuk Instagram API (Bagian 7.1 bersumber dari panduan sekunder yang merujuk docs Meta; docs resminya belum dibuka langsung di giliran ini).
- Syarat retensi data Agnes AI dan Cloudflare (berapa lama foto produk disimpan di server mereka).
- Alat cutout mana yang paling cocok untuk Tingkat 3 (Photoroom vs Bria vs rembg).
- Apakah GDELT/RSS Google News boleh dipakai untuk kerjaan komersial (syarat layanannya belum dibaca langsung).
- Apakah DocType baru diperlukan untuk Marketing, atau konfigurasinya bisa gabung ke DocType yang ada (aturan anti-bloat — perlu cek kode di fase 2).
- Jalur pengiriman foto produk dari client (Telegram vs upload Desk) — belum diputuskan Ten.

---

## Sumber yang dipakai di dokumen ini

- `docs/aturan-aios.md` (dibaca 30 Nov 2026).
- `docs/12-bidang-marketing.md` (dibaca 30 Nov 2026) — alur, lampu hijau, pola referensi, hasil uji kedua provider, keputusan provider.
- `docs/superpowers/plans/2026-11-30-riset-provider-gambar-gratis.md` (dibaca 30 Nov 2026) — riset provider gambar gratis.
- Riset web 30 Nov 2026 (posting Instagram): https://rizamo.com/guides/how-to-post-to-instagram-via-api/ ; https://www.postzen.dev/blog/instagram-api-integration-guide ; https://skopx.com/resources/instagram-scheduling-tool-guide
- Riset web 30 Nov 2026 (sumber keyword): https://upset.dev/tanggalmerah ; https://kalender.rezaprama.com/en/api ; https://api.my.id/en/products.html ; https://docs.gnews.io/ ; https://gnews.io/faq ; https://apidog.com/blog/free-news-api/
