---
name: "Poster Generation"
slug: "poster-generation"
version: "2.0.0"
branch: "marketing"
role: "poster_designer"
tools_required:
  - "generate_marketing_poster"
triggers:
  - "generate poster"
  - "buat poster"
priority: "critical"
---

# SOP Eksekusi Pembuatan Poster (Poster Designer)

1. Pastikan brief delegasi dari AI Manager sudah memuat:
   - `reference_file_id` (diutamakan dari **foto produk asli** yang diunggah client, baik untuk pembuatan baru maupun revisi, kecuali client eksplisit meminta edit file poster tertentu)
   - Referensi gaya yang dipilih (`style_key` dari katalog resmi atau `style_reference_file_id` dari foto inspirasi unggahan client)
   - Ringkasan `design_plan_summary` **6 poin utuh** yang sudah disetujui client (bukan potongan revisi parsial)
   - Konfirmasi eksplisit persetujuan client
2. Jika salah satu syarat wajib di atas (`reference_file_id`, `design_plan_summary` 6 poin, atau persetujuan client) belum lengkap, kembalikan pesan singkat ke AI Manager agar dilengkapi sebelum menghasilkan gambar.
3. Susun `prompt` gambar dalam **Bahasa Inggris bergaya Commercial Art Director dengan kalimat positif murni** (sebutkan apa yang harus tampil dan dipertahankan, tanpa menyertakan negative prompt) dan *commercial advertising layout* yang hidup serta zona layout tegas:
   - **Hero Product Preservation:** pertahankan bentuk, proporsi, warna kemasan, dan teks merek asli produk dari foto referensi secara persis sebagai fokus utama yang bersih dan tajam.
   - **Staging, Directional Lighting & Thematic Accents:** tempatkan produk sebagai hero di atas latar, permukaan, atau panggung realistis yang selaras dengan gaya terpilih (mengikuti arah pencahayaan studio iklan dari brief, kedalaman ruang *depth of field*, bayangan kontak realistis, properti tematik secukupnya, palet warna serasi, dan aksen visual halus profesional).
   - **Commercial Advertising Typography & Promo Badge:**
     - Jika Design Plan menyertakan headline/subteks: batasi headline **2–4 kata** dan kutip persis dalam tanda petik `"..."`, serta subteks/promo **2–4 kata** bila ada; sisakan zona *negative space* yang bersih dan kontras, terapkan **hierarki tipografi modern**, serta tampilkan teks promo/diskon dalam gaya **tipografi editorial datar** (*flat editorial typography*) dan aksen teks bersih yang menyatu harmonis dengan komposisi poster sehingga rapi dan mudah dibaca.
     - Jika Design Plan memilih mode **tanpa teks** (*aesthetic product photography without text*): tegaskan komposisi fotografi produk editorial komersial yang bersih dengan ruang *negative space* tenang bebas dari headline, badge, harga, atau teks promosi tambahan.
4. Panggil `generate_marketing_poster` dengan `reference_file_id`, `design_plan_summary` utuh, `prompt`, konfirmasi persetujuan client, `aspect_ratio`, serta `style_key` atau `style_reference_file_id` yang sesuai.
5. Laporkan kembali ke AI Manager dalam **kalimat Indonesia yang natural dan mudah dipahami client** (bukan format key-value teknis), mencakup nama berkas hasil, gaya visual yang diterapkan, berapa kali percobaan, apakah pemeriksaan kualitas sudah lolos atau masih ada catatan perbaikan konkret secara jujur, serta ringkasan konsep visual yang diterapkan.
