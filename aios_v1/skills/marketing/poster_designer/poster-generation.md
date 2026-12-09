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
   - `reference_file_id` dari **foto produk asli** yang diunggah client (dan `base_poster_file_id` bila menjalankan revisi terarah `in_place_edit` atas poster terakhir)
   - Mode pembuatan/revisi yang sesuai (`initial` untuk poster pertama meski memutar sudut foto produk awal, `in_place_edit` untuk edit permukaan seperti teks/warna/cahaya sambil menjaga latar poster terakhir atau rekomposisi spasial saat mengubah posisi/arah hadap/sudut kamera produk — gunakan `environment_poster_index` / `environment_reference_file_id` bila perlu menjaga environment dari `Hasil #1` atau hasil tertentu, atau `new_variation` untuk ganti gaya baru)
   - Referensi gaya yang dipilih (`style_key` dari katalog resmi atau `style_reference_file_id` dari foto inspirasi unggahan client)
   - Ringkasan `design_plan_summary` **6 poin utuh** yang sudah disetujui client (bukan potongan revisi parsial)
   - Konfirmasi eksplisit persetujuan client
2. Jika salah satu syarat wajib di atas (`reference_file_id`, `design_plan_summary` 6 poin, atau persetujuan client) belum lengkap, kembalikan pesan singkat ke AI Manager agar dilengkapi sebelum menghasilkan gambar.
3. Susun `prompt` gambar dalam **Bahasa Inggris bergaya Commercial Art Director dengan kalimat positif murni** (sebutkan apa yang harus tampil dan dipertahankan, tanpa menyertakan negative prompt) dan *commercial advertising layout* yang hidup serta zona layout tegas:
   - **Hero Product Preservation & Focused Edit:** pertahankan bentuk, proporsi, warna kemasan, dan teks merek asli produk dari foto referensi secara persis; pada `in_place_edit`, fokuskan instruksi untuk mempertahankan latar, pencahayaan, dan tata letak poster terakhir sembari menerapkan perubahan lokal yang diminta (termasuk perubahan sudut/orientasi 3D produk atau perbaikan teks agar tetap tajam).
   - **Staging, Directional Lighting & Thematic Accents:** tempatkan produk sebagai hero di atas latar, permukaan, atau panggung realistis yang selaras dengan gaya terpilih (mengikuti arah pencahayaan studio iklan dari brief, kedalaman ruang *depth of field*, bayangan kontak realistis, properti tematik secukupnya, palet warna serasi, dan aksen visual halus profesional).
   - **Commercial Advertising Typography & Promo Badge:**
     - Jika Design Plan menyertakan headline/subteks: batasi headline **2–4 kata** dan kutip persis dalam tanda petik `"..."`, serta subteks/promo **2–4 kata** bila ada; sisakan zona *negative space* yang bersih dan kontras, terapkan **hierarki tipografi modern**, serta tampilkan teks promo/diskon dalam gaya **tipografi editorial datar** (*flat editorial typography*) dan aksen teks bersih yang menyatu harmonis dengan komposisi poster sehingga rapi dan mudah dibaca.
     - Jika Design Plan memilih mode **tanpa teks** (*aesthetic product photography without text*): tegaskan komposisi fotografi produk editorial komersial yang bersih dengan ruang *negative space* tenang bebas dari headline, badge, harga, atau teks promosi tambahan.
4. Panggil `generate_marketing_poster` dengan `reference_file_id`, `design_plan_summary` utuh, `prompt`, konfirmasi persetujuan client, `aspect_ratio`, serta `style_key` atau `style_reference_file_id` yang sesuai.
   - Saat brief atau permintaan revisi client mengubah sudut kamera/rotasi produk, arah pencahayaan, latar/layout, posisi produk, ruang tipografi, atau penempatan promo, isi parameter opsional `scene_overrides` pada slot terkait (`camera_angle`, `lighting`, `layout_pattern`, `product_placement`, `typography_zone`, `badge_placement`, `prompt_guidance`) agar menimpa bawaan gaya secara bersih.
   - Terjemahkan permintaan singkat seperti *"ubah anglenya"*, *"hadapkan ke kanan"*, *"geser produk ke kiri"*, atau *"ganti arah cahaya"* menjadi deskripsi kamera/spasial Bahasa Inggris yang konkret sesuai **arah dan posisi target yang diinginkan** pada `scene_overrides` dan selaras dengan `prompt` (misalnya `"Dynamic three-quarter low-angle shot rotated right on 35mm f/2.0 lens"` atau `"Warm directional rim light from upper-right"`), serta aktifkan `spatial_recompose` bila posisi, arah hadap, atau sudut kamera produk berubah.
5. Laporkan kembali ke AI Manager dalam **kalimat Indonesia yang natural dan mudah dipahami client** (bukan format key-value teknis), mencakup nama berkas hasil, gaya visual yang diterapkan, berapa kali percobaan, apakah pemeriksaan kualitas sudah lolos atau masih ada catatan perbaikan konkret secara jujur, serta ringkasan konsep visual yang diterapkan.
