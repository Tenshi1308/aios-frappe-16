---
name: "Poster Generation"
slug: "poster-generation"
version: "1.2.0"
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
   - Ringkasan `design_plan_summary` **6 poin utuh** yang sudah disetujui client (bukan potongan revisi parsial)
   - Konfirmasi eksplisit persetujuan client
2. Jika salah satu syarat di atas belum lengkap, kembalikan pesan singkat ke AI Manager agar dilengkapi sebelum menghasilkan gambar.
3. Susun `prompt` gambar dalam **Bahasa Inggris bergaya Commercial Art Director** dengan *commercial advertising layout* yang hidup dan zona layout tegas (bukan sekadar mengganti background polos atau teks hitam datar di atas gradasi pastel):
   - **Hero Product Preservation:** pertahankan bentuk, proporsi, warna kemasan, dan teks merek asli produk dari foto referensi secara persis tanpa mengubah identitas produk, dan jadikan produk sebagai fokus utama yang bersih.
   - **Staging, Directional Lighting & Thematic Accents:** tempatkan produk sebagai hero di atas podium atau permukaan realistis dengan arah pencahayaan studio iklan yang tegas sesuai brief (mis. *single directional key light from the right casting a clean soft shadow to the left*), kedalaman ruang (*depth of field*), bayangan kontak realistis, properti tematik relevan, palet warna serasi, serta aksen visual halus yang profesional (seperti kilau cahaya hangat, *rim light*, atau partikel lembut sesuai suasana kampanye).
   - **Commercial Advertising Typography & Promo Badge:**
     - Jika Design Plan menyertakan headline/subteks: sisakan zona *negative space* yang bersih dan kontras, terapkan **hierarki tipografi modern** (headline utama besar tegas + subteks pendukung), serta bungkus teks promo/diskon dalam ***floating pill* atau *ribbon badge*** yang menonjol namun rapi dan mudah dibaca.
     - Jika Design Plan memilih mode **tanpa teks** (*aesthetic product photography without text*): tegaskan komposisi fotografi produk editorial komersial yang bersih tanpa headline, badge, harga, atau teks promosi tambahan apa pun.
4. Panggil `generate_marketing_poster` dengan `reference_file_id`, `design_plan_summary` utuh, `prompt`, konfirmasi persetujuan client, dan `aspect_ratio`.
5. Laporkan kembali ke AI Manager dalam **kalimat Indonesia yang natural dan mudah dipahami client** (bukan format key-value teknis), mencakup nama berkas hasil, berapa kali percobaan, apakah pemeriksaan kualitas sudah lolos atau masih ada catatan perbaikan konkret, serta ringkasan konsep visual yang diterapkan.
