# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Operator lalu lintas, teknisi lapangan, dan peninjau pilot internal yang memantau arus kendaraan dari satu titik kamera tetap melalui browser laptop atau ponsel di jaringan lokal (LAN), serta pemangku kepentingan yang meninjau cara kerja sistem sebelum mengoperasikan atau memasang perangkat.

## Product Purpose

Traffic Inspector menjalankan pemantauan lalu lintas satu kamera, penghitungan kendaraan berbasis visi komputer, penyimpanan SQLite lokal, serta antarmuka web operasional dalam satu perangkat Raspberry Pi 5. Sistem ini mengubah stream video kamera menjadi hitungan volume kendaraan yang terverifikasi, terpisah dari sesi uji/demo, lengkap dengan penandaan interval tidak terpantau dan ekspor CSV siap olah.

## Positioning

Pemrosesan video (PyAV, YOLO, ByteTrack), basis data SQLite, autentikasi sesi lokal, dan antarmuka web FastAPI berjalan seluruhnya di perangkat tepi (Raspberry Pi 5) tanpa ketergantungan cloud: memisahkan sesi operasional dari pemutaran ulang video contoh, membedakan angka nol terpantau dari interval kamera terputus (`Tidak terpantau`), dan menjaga operasi worker kamera tetap hidup meskipun layanan web dimulai ulang.

## Operating Context

- Berjalan pada Raspberry Pi 5 (Raspberry Pi OS Lite 64-bit) sebagai dua layanan `systemd` terpisah (`traffic-inspector-worker.service` dan `traffic-inspector-web.service`), atau mode pengembangan satu proses (`TRAFFIC_LOCAL_WORKER=1`).
- Mendukung kamera IP (RTSP/HTTP), webcam USB (`/dev/video0`), webcam pengembangan macOS (`webcam:0`), serta video demo bawaan 720p.
- Seluruh pelaporan waktu mengikuti zona waktu WIB (disimpan dalam UTC di SQLite) dengan antarmuka Bahasa Indonesia.
- Alur kerja operasional: Masuk (`/masuk`) → Siapkan & kalibrasi poligon ROI serta garis hitung di Sumber (`/sumber`) → Pantau pratinjau MJPEG & aktivitas sesi di Monitor (`/monitor`) → Analisis tren volume & komposisi di Dashboard (`/dashboard`) → Telusuri per kendaraan & unduh CSV di Riwayat (`/riwayat`).

## Capabilities and Constraints

- Empat kelas kendaraan yang dihitung: Mobil, Motor, Bus, dan Truk.
- Satu sumber video aktif pada satu waktu pada versi pilot v1.
- Perubahan geometri ROI/garis hitung saat kamera aktif secara otomatis memulai sesi berversi baru agar riwayat terdahulu tetap akurat.
- Estimasi kecepatan hanya ditampilkan bila kalibrasi tersedia dan diberi label status (`Estimasi` / `Terukur`), bukan diklaim sebagai pengukuran terkalibrasi lapangan sebelum uji referensi selesai.
- Tidak ada perekaman video permanen pada MVP; sistem menyimpan metadata pencatatan kendaraan, sesi, dan cakupan waktu terpantau, serta menyajikan pratinjau frame/MJPEG langsung.
- Akun operator disiapkan lewat CLI di perangkat (`.runtime/auth.json`); URL dan kredensial RTSP kamera tidak pernah diekspos ke antarmuka web.

## Brand Commitments

- Identitas produk: **Traffic Inspector**, dengan markah jalan & garis hitung kuning-oranye di atas lencana biru kobalt (`traffic_inspector/static/logo.svg`).
- Bahasa visual aplikasi web yang sudah mapan (`traffic_inspector/static/style.css`): permukaan batu hangat terang (`#f4f3f0`, `#ffffff`, `#f9f8f6`), tinta gelap hangat (`#1d1c1a`), aksen biru kobalt (`#2b59e8`), oranye/amber penanda puncak & garis hitung (`#e8620c` / `#ffb020`), hijau status sehat (`#1d7f48`), tipografi `Plus Jakarta Sans` dengan angka tabular dan label mikro monospasi, serta ilustrasi jalan raya piksel (`traffic_inspector/static/img/scene.png`).
- Landing page publik selalu disajikan di `/` (juga di `/tentang`), termasuk saat operator sudah masuk; Beranda operator berada di `/beranda`, menggunakan referensi tata letak terstruktur ala Nuance 2.0 yang diterjemahkan ke gaya visual aplikasi web dengan penyampaian informasi yang ringkas, jujur, dan informatif.

## Evidence on Hand

- Kode aplikasi aktif di `traffic_inspector/` (`web.py`, `worker.py`, `vision.py`, `store.py`, `auth.py`, `settings.py`), template Jinja2 di `traffic_inspector/templates/`, dan sistem desain CSS di `traffic_inspector/static/style.css`.
- Aset visual resmi: `traffic_inspector/static/logo.svg`, `traffic_inspector/static/icons.svg`, `traffic_inspector/static/favicon.svg`, dan `traffic_inspector/static/img/scene.png`.
- Dokumentasi teknis nyata: `README.md`, `RENCANA-PRODUK.md`, `docs/kalibrasi.md`, dan unit `deploy/*.service`.
- Belum ada testimoni pelanggan eksternal, harga komersial, SLA cloud, atau angka akurasi lapangan terverifikasi; landing page tidak boleh mengarang klaim komersial, kutipan klien fiktif, atau metrik akurasi yang belum diuji.

## Product Principles

1. **Kejujuran data operasional:** pisahkan sesi kamera nyata dari video demo, dan bedakan interval nol kendaraan dari interval kamera tidak terpantau.
2. **Kemandirian perangkat lokal:** seluruh pemrosesan, kredensial, dan penyimpanan SQLite berada di perangkat tanpa ketergantungan layanan luar.
3. **Kejelasan bagi operator:** utamakan keterbacaan cepat, angka tabular yang konsisten antara Dashboard, Riwayat, dan CSV, serta bahasa Indonesia yang lugas tanpa jargon berlebihan.
4. **Ketahanan layanan:** pisahkan proses worker pemantauan dari proses antarmuka web agar penghitungan tetap berjalan saat antarmuka dimuat ulang.
