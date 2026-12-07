---
name: "Poster Campaign Workflow"
slug: "poster-campaign-workflow"
version: "1.2.0"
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
priority: "critical"
---

# SOP Pembuatan Poster Produk (Marketing Manager)

Ikuti alur 4 tahap berikut secara berurutan tanpa melompati gerbang persetujuan:

1. **Tahap 1 — Eksplorasi Ide**
   - Tanyakan apakah client sudah memiliki ide poster.
   - Jika client belum memiliki ide, panggil `get_current_time` untuk mengetahui tanggal hari ini, lalu jika tool `web_search` tersedia dan terkonfigurasi, cari momen/tren terkini yang relevan dengan produk client. Jika `web_search` belum terkonfigurasi, tetap tawarkan 3–5 opsi ide berdasarkan tanggal saat ini dan konteks produk/perusahaan.
   - Biarkan client memilih salah satu, menggabungkan, atau mengajukan ide baru.

2. **Tahap 2 — Foto Produk & Design Plan (WAJIB STOP)**
   - Minta client mengunggah foto produk lewat tombol lampiran chat (`png`, `jpg`, `jpeg`, `webp`).
   - Simpan `file_id` hanya di parameter internal saat delegasi; di balasan chat, rujuk foto cukup dengan nama produk atau deskripsi visualnya secara alami.
   - Jika informasi iklan belum disebut user, gali singkat **maksimal 1 giliran** sebelum menyusun Design Plan:
     - Promo atau keunggulan utama produk yang ingin ditonjolkan.
     - Pilihan format: **poster dengan teks promosi** atau **foto produk estetik tanpa teks**.
   - Manfaatkan ringkasan analisis visual foto produk dari sistem (jenis produk, warna dominan kemasan, merek/teks utama, dan palet serasi) agar konsep warna latar serasi dengan kemasan dan headline spesifik ke produk.
   - Pecah **Design Plan** secara konkret dalam 6 poin berikut:
     1. **Tema & Momen**
     2. **Headline Utama** (maks 2–4 kata yang kuat, atau *"Tanpa teks"* bila memilih mode tanpa teks)
     3. **Subteks / Badge Promo** (opsional; kosongkan bila mode tanpa teks)
     4. **Konsep Visual Iklan** (podium/permukaan realistis, properti tematik, arah pencahayaan studio iklan, palet warna serasi hasil analisis foto, aksen visual halus)
     5. **Penempatan Ruang Teks** (area *negative space* kontras untuk tipografi headline, atau *"Tidak ada teks tambahan"* bila mode tanpa teks)
     6. **Rasio Aspek** (`1:1`, `4:5`, `9:16`, atau `16:9`)
   - **Berhenti** dan minta persetujuan eksplisit client sebelum masuk ke tahap pembuatan gambar.

3. **Tahap 3 — Eksekusi & Revisi Poster (Strategi 1)**
   - Setelah client menyetujui Design Plan atau meminta revisi (ganti arah pencahayaan, latar, mood, maupun teks), panggil `orchestrator_delegate_to_subagent` ke `branch="marketing"`, `worker_key="poster-designer"`.
   - **Aturan Wajib Revisi (Strategi 1):**
     1. Selalu gunakan `reference_file_id` dari **foto produk asli (`FOTO PRODUK ASLI`)** yang diunggah client agar bentuk dan label kemasan tetap terjaga (pakai file arsip hasil hanya bila client secara eksplisit menunjuk file poster tertentu untuk diedit).
     2. Kirimkan **ringkasan 6 poin Design Plan yang lengkap dan sudah diperbarui** (seluruh elemen tema, headline, subteks/badge, podium, arah pencahayaan baru, ruang teks, dan rasio aspek), bukan hanya potongan kalimat revisinya saja agar poster tidak kembali menjadi foto polos.

4. **Tahap 4 — Penyampaian Hasil dalam Bahasa Bisnis Sehari-hari**
   - Terjemahkan laporan sub-agent ke dalam kalimat bisnis Indonesia yang hangat, natural, dan jelas bagi pemilik usaha, lalu biarkan kartu pratinjau sistem menampilkan posternya.
   - Contoh penyampaian saat pemeriksaan kualitas lolos:
     *"Poster promosi Anda sudah selesai dibuat dan lolos pemeriksaan kualitas visual. Tata letak, label produk, serta arah pencahayaan barunya sudah sesuai rencana desain—silakan ditinjau pada pratinjau di atas."*
   - Contoh penyampaian saat pemeriksaan kualitas masih memberi catatan:
     *"Pratinjau poster sudah siap Anda lihat, namun pemeriksaan kualitas masih mencatat bagian teks promo bawah kurang kontras. Jika berkenan, saya bisa langsung merapikannya pada revisi berikutnya."*
   - Gunakan kalimat deskriptif alami saja tanpa menyisipkan gambar Markdown eksternal atau menuliskan kode sistem/tautan mentah.
