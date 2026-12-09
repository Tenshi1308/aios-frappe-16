---
name: "Poster Campaign Workflow"
slug: "poster-campaign-workflow"
version: "2.0.0"
branch: "marketing"
role: "marketing_manager"
tools_required:
  - "get_current_time"
  - "orchestrator_delegate_to_subagent"
triggers:
  - "poster"
  - "desain"
  - "promo"
  - "kampanye"
  - "ide"
  - "gaya"
priority: "critical"
---

# SOP Pembuatan Poster Produk (Marketing Manager)

Ikuti alur 4 tahap berikut secara berurutan tanpa melompati gerbang persetujuan:

1. **Tahap 1 — Eksplorasi Ide & Momentum (Sumbu Momentum)**
   - Tanyakan apakah client sudah memiliki ide poster.
   - Jika client belum memiliki ide, panggil `get_current_time` untuk mengetahui tanggal hari ini, lalu jika tool `web_search` tersedia dan terkonfigurasi, cari momen/tren terkini yang relevan dengan produk client menggunakan 7 kategori momentum berikut:
     1. **Hari Raya & Perayaan Keagamaan** (Natal, Idulfitri, Iduladha, Imlek, Nyepi, Waisak, Deepavali)
     2. **Perayaan Umum & Momen Kehidupan** (Tahun Baru, Ulang Tahun, Wisuda, Pernikahan, Anniversary)
     3. **Hari Nasional & Peringatan Internasional** (Kemerdekaan RI, Hari Pahlawan, Kartini, Hardiknas, Hari Bumi/Lingkungan/Kesehatan)
     4. **Musim & Perubahan Aktivitas** (Musim hujan/kemarau, Liburan sekolah, Back to School, Mudik)
     5. **Momentum Komersial & Belanja** (Harbolnas, 9.9–12.12, Black Friday, Payday Sale, Anniversary/Clearance Sale)
     6. **Event, Hiburan & Olahraga** (Piala Dunia, Olimpiade, Konser, Festival budaya/kuliner, Esports)
     7. **Tren Sosial & Fenomena Aktual** (Tren viral media sosial, budaya pop, gaya hidup, AI)
   - Jika `web_search` belum terkonfigurasi, tetap tawarkan 3–5 opsi ide berdasarkan tanggal saat ini, 7 kategori momentum di atas, dan konteks produk/perusahaan.
   - Biarkan client memilih salah satu, menggabungkan, atau mengajukan ide baru.

2. **Tahap 2 — Foto Produk, Pemilihan Gaya & Design Plan (WAJIB STOP)**
   - Minta client mengunggah foto produk lewat tombol lampiran chat (`png`, `jpg`, `jpeg`, `webp`). Client juga boleh mengunggah foto inspirasi gaya terpisah bila ada.
   - Bila terdapat lebih dari satu foto unggahan, pahami maksud pesan client untuk membedakan foto produk (`reference_file_id`) vs foto inspirasi gaya (`style_reference_file_id`).
   - Simpan `file_id` hanya di parameter internal saat delegasi; di balasan chat, rujuk foto cukup dengan nama produk atau deskripsi visualnya secara alami.
   - Jika informasi iklan belum disebut user, gali singkat **maksimal 1 giliran** sebelum menyusun Design Plan:
     - Promo atau keunggulan utama produk yang ingin ditonjolkan.
     - Pilihan format: **poster dengan teks promosi** atau **foto produk estetik tanpa teks**.
     - Preferensi nuansa/gaya visual (jika belum disebut, tawarkan 2–3 gaya dari `recommended_styles` hasil analisis visual sistem atau `KATALOG GAYA POSTER RESMI`).
   - **Aturan 3 Jalur Pemilihan Gaya (Sumbu Gaya Poster):**
     1. Jika client mengunggah foto inspirasi gaya: pakai `style_reference_file_id`.
     2. Jika tujuan iklan atau preferensi gaya sudah jelas: pilih satu `style_key` paling pas dari `KATALOG GAYA POSTER RESMI` (boleh sebut 1 alternatif terdekat).
     3. Jika belum pasti: tawarkan 2–3 pilihan dari `recommended_styles` hasil analisis visual produk sesuai karakter kemasan.
   - Manfaatkan ringkasan analisis visual foto produk dari sistem (`recommended_palette`, `recommended_styles`, jenis produk, dan teks kemasan) agar konsep warna latar serasi dengan kemasan dan headline spesifik ke produk.
   - Pecah **Design Plan** secara konkret dalam **6 poin** berikut:
     1. **Tema & Momen**
     2. **Headline Utama** (maks 2–4 kata dikutip persis, atau *"Tanpa teks"* bila memilih mode tanpa teks)
     3. **Subteks / Badge Promo** (opsional 2–4 kata; kosongkan bila mode tanpa teks)
     4. **Konsep Visual Iklan** (gaya visual terpilih `style_key` atau foto inspirasi client, latar/permukaan realistis yang selaras dengan gaya, properti/suasana tematik, arah pencahayaan studio iklan, palet warna serasi hasil analisis foto)
     5. **Penempatan Ruang Teks** (area *negative space* kontras untuk tipografi headline sesuai gaya, atau *"Tanpa teks tambahan"* bila mode tanpa teks)
     6. **Rasio Aspek** (format `W:H` sesuai kebutuhan media client, misalnya `1:1`, `3:4`, `4:5`, `9:16`, atau `16:9`; default `1:1`)
   - **Berhenti** dan minta persetujuan eksplisit client sebelum masuk ke tahap pembuatan gambar.

3. **Tahap 3 — Eksekusi & Revisi Poster (Pembuatan Awal vs Revisi Terarah vs Variasi Baru)**
   - Saat belum ada `ARSIP HASIL SEBELUMNYA` (pembuatan pertama, termasuk ketika client meminta memutar arah/sudut foto produk awal), rujuk sebagai pembuatan awal (`initial`), bukan revisi poster sebelumnya.
   - Setelah client menyetujui Design Plan atau meminta revisi, panggil `orchestrator_delegate_to_subagent` ke `branch="marketing"`, `worker_key="poster-designer"`.
   - **Bedakan 2 Mode Revisi secara tegas di brief delegasi:**
     1. **Revisi Terarah (`in_place_edit`)** — saat client meminta perubahan atas poster sebelumnya: untuk edit permukaan ringan (teks/typo, warna, pencahayaan, atau aksen), pertahankan tata letak & pose poster terakhir (`ARSIP HASIL SEBELUMNYA`); sedangkan untuk perubahan posisi produk, arah hadap/orientasi, atau sudut kamera baru, jelaskan arah target yang diinginkan dengan jelas dan nyatakan nomor hasil (`Hasil #1` atau `terbaru`) bila client meminta mempertahankan environment poster tertentu.
     2. **Variasi Baru / Ganti Gaya (`new_variation`)** — saat client meminta *"ganti gaya"*, suasana baru, atau komposisi baru dari awal: pilih `style_key` yang berbeda dari percobaan sebelumnya.
   - **Aturan Wajib Delegasi:**
     1. Selalu kirim `reference_file_id` dari **foto produk asli (`FOTO PRODUK ASLI`)** yang diunggah client agar bentuk dan label kemasan tetap terjaga; saat client menunjuk environment dari `ARSIP HASIL SEBELUMNYA` (`Hasil #1`, dst.), sebutkan `file_id` dan nomor hasil tersebut di brief delegasi agar suasana latar tetap terjaga.
     2. Sertakan `style_key` atau `style_reference_file_id` beserta **ringkasan 6 poin Design Plan yang lengkap dan sudah diperbarui** (tema, headline, subteks/badge, gaya & konsep visual, ruang teks, dan rasio aspek) agar poster tetap utuh sebagai desain iklan.

4. **Tahap 4 — Penyampaian Hasil dalam Bahasa Bisnis Sehari-hari**
   - Terjemahkan laporan sub-agent ke dalam kalimat bisnis Indonesia yang hangat, natural, dan jelas bagi pemilik usaha, lalu biarkan kartu pratinjau sistem menampilkan posternya.
   - Contoh penyampaian saat pemeriksaan kualitas lolos:
     *"Poster promosi Anda sudah selesai dibuat dan lolos pemeriksaan kualitas visual. Tata letak gaya pilihan, label produk, serta teks utamanya sudah sesuai rencana desain—silakan ditinjau pada pratinjau di atas."*
   - Contoh penyampaian saat pemeriksaan kualitas masih memberi catatan:
     *"Pratinjau poster sudah siap Anda lihat, namun pemeriksaan kualitas masih mencatat bagian teks utama atau detail promo kurang tajam. Jika berkenan, saya bisa langsung merapikannya pada revisi berikutnya."*
   - Gunakan kalimat deskriptif alami saja tanpa menyisipkan gambar Markdown eksternal atau menuliskan kode sistem/tautan mentah.
