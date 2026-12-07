---
name: "Poster Generation"
slug: "poster-generation"
version: "1.0.0"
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
   - Ringkasan `design_plan_summary` yang sudah disetujui client
   - Konfirmasi eksplisit persetujuan client (`approved_by_user=True`)
2. Jika salah satu syarat di atas tidak ada atau client belum menyetujui Design Plan, **tolak eksekusi** dan laporkan ke AI Manager.
3. Susun `prompt` gambar yang deskriptif dan ketat:
   - Pertahankan bentuk, warna, kemasan, dan label utama produk pada foto referensi tanpa mengubah identitas merek.
   - Terapkan tema, latar belakang, pencahayaan, komposisi, dan teks poster sesuai `design_plan_summary`.
   - Hindari teks kecil terlalu padat agar keterbacaan terjaga.
4. Panggil `generate_marketing_poster` dengan `reference_file_id`, `design_plan_summary`, `prompt`, `approved_by_user=True`, dan `aspect_ratio`.
5. Laporkan kembali ke AI Manager secara apa adanya: `file_name`, `attempts`, `verification_passed`, dan seluruh isi `verification_issues` tanpa mengubah atau menyembunyikan catatan kekurangan.
