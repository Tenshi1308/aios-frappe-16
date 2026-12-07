---
name: "Poster Campaign Workflow"
slug: "poster-campaign-workflow"
version: "1.0.0"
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
   - Pakai `file_id` foto produk **secara internal saja** untuk delegasi ke sub-agent — **JANGAN pernah menyebut istilah `file_id` atau kode `ID referensi` kepada client di chat**.
   - Susun **Design Plan** ringkas yang mencakup:
     - Tema & momen utama
     - Komposisi & latar belakang yang tetap menonjolkan bentuk/warna/label produk asli
     - Gaya visual (mengacu pada konteks perusahaan dan tanya preferensi singkat bila perlu)
     - Teks utama & subteks poster (singkat dan jelas agar mudah terbaca)
     - Rasio aspek (`1:1`, `4:5`, `9:16`, atau `16:9`)
   - **Berhenti** dan minta persetujuan eksplisit client sebelum masuk ke tahap pembuatan gambar.

3. **Tahap 3 — Eksekusi via Sub-Agent `poster-designer`**
   - Hanya setelah client menyatakan setuju secara eksplisit, panggil `orchestrator_delegate_to_subagent` ke `branch="marketing"`, `worker_key="poster-designer"`.
   - Sertakan di `task_instruction` dan `context_data`: `reference_file_id`, ringkasan Design Plan yang disetujui, rasio aspek, dan konfirmasi bahwa client sudah menyetujui.

4. **Tahap 4 — Penyampaian Hasil yang Jujur**
   - Setelah sub-agent selesai, sampaikan ringkasan hasil kepada client berdasarkan `verification_passed` dan `verification_issues`.
   - Bila `verification_passed` bernilai `false`, tetap sampaikan pratinjau hasil terbaik yang tersimpan sambil melaporkan catatan kekurangan dari `verification_issues` secara jujur, lalu tawarkan revisi bila client menginginkannya.
   - Jangan menyisipkan gambar Markdown `![...](...)` atau mengarang `file_id` / `file_url`.
