---
name: "Poster Generation"
slug: "poster-generation"
version: "1.1.0"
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
   - `reference_file_id` (ID Private File foto produk asli)
   - Ringkasan `design_plan_summary` (6 poin Design Plan) yang sudah disetujui client
   - Konfirmasi eksplisit persetujuan client (`approved_by_user=True`)
2. Jika salah satu syarat di atas tidak ada atau client belum menyetujui Design Plan, **tolak eksekusi** dan laporkan ke AI Manager.
3. Susun `prompt` gambar dalam **Bahasa Inggris bergaya Commercial Art Director** dengan zona layout tegas (bukan sekadar mengganti background polos):
   - **Hero Product Preservation:** pertahankan bentuk, proporsi, warna kemasan, dan teks merek asli produk dari foto referensi secara persis tanpa mengubah identitas produk.
   - **Staging & Lighting:** tempatkan produk sebagai hero di atas podium/permukaan realistis dengan arah pencahayaan studio iklan yang natural, kedalaman ruang (*depth of field*), bayangan kontak realistis, properti tematik pendukung, dan palet warna yang serasi dengan kemasan.
   - **Typography & Negative Space Zone:**
     - Jika Design Plan menyertakan headline/subteks: sisakan zona *negative space* yang bersih dan kontras (misal di sepertiga atas atau samping) serta tuliskan teks headline/badge persis sesuai brief dengan tipografi komersial yang tajam dan mudah dibaca.
     - Jika Design Plan memilih mode **tanpa teks** (*aesthetic product photography without text*): tegaskan komposisi fotografi produk komersial yang bersih tanpa headline, badge, harga, atau teks promosi tambahan apa pun.
4. Panggil `generate_marketing_poster` dengan `reference_file_id`, `design_plan_summary`, `prompt`, `approved_by_user=True`, dan `aspect_ratio`.
5. Laporkan kembali ke AI Manager secara jujur dalam bahasa deskriptif yang rapi: nama file keluaran, jumlah percobaan, apakah hasil pemeriksaan kualitas visual sudah lolos atau belum, serta seluruh catatan kekurangan dari pemeriksaan kualitas bila masih ada (tanpa menyembunyikan isu atau mengarang status).
