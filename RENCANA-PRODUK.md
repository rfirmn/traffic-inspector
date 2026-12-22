# Rencana produk Traffic Inspector

Traffic Inspector adalah aplikasi web untuk operator yang perlu memantau arus kendaraan dari kamera, melihat perubahan volume, dan menelusuri kendaraan yang tercatat. Versi pertama ditujukan untuk pilot internal, dengan antarmuka Bahasa Indonesia, zona waktu WIB, dan satu sumber aktif. Seluruh pemrosesan kamera, database, API, dan web berjalan di Raspberry Pi 5. Operator membuka antarmuka dari browser laptop atau ponsel lewat jaringan lokal.

## Halaman dan alur pengguna

| Halaman | Isi dan tindakan utama |
| --- | --- |
| **Masuk** `/masuk` | Nama pengguna dan kata sandi. Setelah masuk, buka Beranda atau kembali ke halaman yang semula dituju. |
| **Beranda** `/beranda` | Nama sumber, kondisi kamera, waktu data terakhir, jumlah kendaraan hari ini, dan beberapa kendaraan terakhir. Tindakan utama **Buka monitor**. Jika sumber belum ada, tampilkan **Siapkan sumber**. |
| **Dashboard** `/dashboard` | Filter Hari ini, 7 hari, dan rentang kustom. Tampilkan total kendaraan, tren volume per jam atau hari, rincian mobil/motor/bus/truk, dan cakupan pemantauan untuk periode tersebut. Pemilihan interval grafik membuka Riwayat dengan filter terkait. |
| **Monitor** `/monitor` | Video 16:9 sebagai fokus, dengan nama sumber dan status di atasnya. Panel samping menampilkan hitungan sesi dan aktivitas terbaru. Letakkan ROI, garis hitung, dan ID kendaraan di kontrol **Anotasi**. Letakkan model dan timestamp di **Detail teknis**. Tampilkan **Putar ulang** untuk video yang selesai. |
| **Riwayat** `/riwayat` | Tabel dengan waktu, jenis kendaraan, ID pelacakan, dan sesi. Filter tanggal, jenis kendaraan, dan sesi. Detail sesi menunjukkan sumber, periode, status akhir, dan jumlah kendaraan. Unduh CSV mengikuti filter yang sama. |
| **Sumber** `/sumber` | Satu sumber pilot dengan nama, tipe, dan pratinjau. Operator dapat melihat status kamera dan menyesuaikan area, garis hitung, serta arah di atas frame kamera yang aktif. Video contoh tersedia sebagai sumber demo. |
| **Akun** `/akun` | Nama pengguna dan keluar. Akun serta kata sandi dikelola di perangkat saat instalasi. |

Alur pertama adalah **Masuk → Siapkan sumber → Uji koneksi dan garis hitung → Aktifkan sumber → Buka Monitor → Lihat hasil di Dashboard**. Pada penggunaan harian, operator membuka Beranda untuk mengecek kondisi. Dari Dashboard, grafik dapat ditelusuri hingga baris kendaraan di Riwayat. Filter disimpan di URL agar tombol kembali dan pemuatan ulang mengembalikan tampilan yang sama.

## Arah visual

- Gunakan sidebar dengan label **Beranda, Dashboard, Monitor, Riwayat, Sumber**, serta menu **Akun** di bawah. Di ponsel tampilkan empat menu utama di navigasi bawah dan letakkan Sumber serta Akun di menu header. Fokus keyboard mengikuti urutan visual.
- Pertahankan hijau sebagai identitas. Gunakan latar `#F5F7F6`, kartu putih, teks `#172622`, dan hijau `#14624A` untuk tindakan utama. Gunakan amber dan merah untuk peringatan dan gangguan, dengan label status yang selalu terbaca. Gunakan Inter dan angka tabular untuk metrik serta waktu.
- Beranda memakai satu kartu kondisi sumber dengan tombol **Buka monitor**, diikuti ringkasan hari ini dan aktivitas terbaru. Dashboard menempatkan filter di atas, metrik di bawahnya, lalu grafik volume sebagai blok terbesar dengan rincian jenis di samping. Monitor menempatkan video di kiri dan aktivitas di kanan, lalu menyusun keduanya vertikal di layar sempit.
- Gunakan judul biasa dan keterangan singkat. Pindahkan informasi model dan kalibrasi ke tempat operator membutuhkannya. Grafik memakai label yang jelas, nilai yang bisa dibuka dengan keyboard, dan ringkasan data yang dapat dibaca tanpa grafik.
- Siapkan tampilan untuk memuat, belum ada sumber, menunggu data, video selesai, menyambung ulang, dan gagal. Saat koneksi putus, pertahankan ringkasan terakhir dengan waktu pembaruannya. Tampilkan nol hanya untuk interval yang terpantau dan tidak memiliki kendaraan tercatat. Tandai interval tanpa cakupan sebagai **Tidak terpantau**.

## Fondasi teknis

1. **Antarmuka.** Gunakan FastAPI untuk merender halaman dengan layout bersama, CSS yang memakai token desain, dan modul JavaScript untuk video, filter, serta grafik. Pakai endpoint yang ada untuk irisan pertama. Buka koneksi MJPEG ketika Monitor ditampilkan dan tutup saat halaman ditinggalkan. Buat lapisan data tetap independen dari tampilan.
2. **Riwayat dan agregasi.** Pertahankan SQLite untuk pilot satu perangkat. Tambahkan migrasi untuk sumber, jenis sesi, versi konfigurasi, waktu pencatatan, serta posisi waktu video jika tersedia. Jaga identitas kendaraan `(session_id, track_id)` dan riwayat lama. Tandai data yang asalnya belum diketahui sebagai **Data lama** sampai bisa diklasifikasikan. Simpan waktu absolut dalam UTC dan bentuk rentang hari berdasarkan WIB.
3. **Aturan hitung.** Dashboard operasional mengambil data sesi pemantauan. Video contoh dan putar ulang dapat ditinjau di riwayat sesi sendiri, sehingga memutar video berulang kali tidak menaikkan angka operasional. Untuk video arsip yang tidak memiliki waktu perekaman tepercaya, tampilkan waktu pemrosesan dan posisi relatif video dengan labelnya. Satu perubahan konfigurasi memulai sesi baru; sesi terdahulu tetap merujuk pada versi yang digunakan saat itu.
4. **Pipeline.** Gunakan kembali PyAV, YOLO, ByteTrack, dan logika hitung sekarang. Jalankan satu proses pemantauan yang dikelola `systemd` di Pi, dengan layanan web terpisah pada perangkat yang sama. Operasi kamera berlanjut saat web dimulai ulang. Publikasikan waktu frame terakhir, status sambungan, dan status penyimpanan agar UI dapat mengenali sumber yang macet serta interval yang tidak terpantau. Batasi resolusi dan FPS preview secara independen dari deteksi, dan bagikan frame preview yang sama ke klien. Tambahkan agregasi tren dan riwayat dengan paginasi yang menggunakan definisi filter yang sama dengan CSV.
5. **Akses dan operasi.** Gunakan komponen autentikasi yang terpelihara untuk sesi server. Lindungi halaman, API, video, ekspor, dan pengaturan sumber dengan autentikasi sebelum pilot jaringan. Simpan kredensial sumber di sisi server dan tampilkan pesan galat yang sudah disaring. Siapkan cadangan serta pemulihan SQLite dan pemasangan berulang pada perangkat target. Simpan metadata kendaraan, dengan preview video berjalan tanpa perekaman permanen pada MVP.
6. **Kecepatan.** Jadikan hitungan kendaraan metrik utama. Tampilkan estimasi kecepatan di detail sesi dengan label **Estimasi** dan jumlah sampel. Kemampuan menghitung kecepatan dari kalibrasi belum membuktikan akurasi lapangan. Pertimbangkan kecepatan sebagai KPI setelah hasil pada kamera tetap dibandingkan dengan referensi terukur.

## Kapasitas Raspberry Pi 5

- **Konfigurasi awal.** Gunakan Raspberry Pi OS Lite 64-bit, pendinginan aktif, dan catu daya USB-C 27 W. Jika membeli unit baru, 8 GB memberi ruang untuk layanan yang berjalan bersamaan. Uji unit yang sudah tersedia sebelum menggantinya. USB SSD bisa dipakai untuk sistem dan SQLite sekaligus membiarkan konektor PCIe tersedia untuk AI HAT+. [Spesifikasi dan aksesori Raspberry Pi 5](https://www.raspberrypi.com/products/raspberry-pi-5/)
- **Detektor.** Mulai dari satu kamera tetap dan uji substream 720p sebagai titik awal. Bandingkan konfigurasi `.pt` yang ada dengan YOLO26n ekspor CPU, misalnya NCNN FP16. Jika kapasitas CPU atau kualitas hitung masih di bawah target, uji AI HAT+ dengan model HEF yang sesuai dan HailoRT. ByteTrack, penghitungan, dan penyimpanan tetap perlu diuji bersama detektor. [Benchmark Raspberry Pi 5 dari Ultralytics](https://docs.ultralytics.com/guides/raspberry-pi), [Panduan Ultralytics untuk Hailo](https://docs.ultralytics.com/integrations/hailo)
- **Uji perangkat.** Jalankan stream kamera target sambil membuka Monitor dari dua browser dan mengakses Dashboard. Catat FPS frame yang benar-benar dianalisis, jeda ke preview, respons Dashboard, suhu dan throttling, serta selisih hitung terhadap pengamatan manual saat lalu lintas padat. Gunakan hasil itu untuk menentukan backend deteksi dan kualitas preview. Ulangi sebagai uji 24 jam sebelum rilis pilot.

## Tahapan dari spike ke aplikasi

| Tahap | Lingkup | Kriteria selesai |
| --- | --- | --- |
| **0. Uji kapasitas di Pi 5** | Satu kamera aktif, detektor, SQLite, dan web prototype berjalan bersamaan di Pi. Bandingkan runtime CPU yang layak dan uji akselerator jika diperlukan. | Ada hasil hitung manual pembanding, pengukuran FPS dan suhu pada perangkat target, serta pilihan runtime untuk tahap berikutnya. |
| **1. Kerangka produk** | Layout bersama, navigasi, Beranda, Monitor, Dashboard awal, dan Riwayat awal. Sambungkan tampilan ke API sekarang dan perlakukan video contoh sebagai demo. | Satu video contoh bisa dibuka, dipantau, selesai, dan diputar ulang. Ringkasan serta aktivitas tersaji dengan data nyata. Layout, navigasi keyboard, dan kondisi dasar diperiksa di 375, 768, dan 1440 px. |
| **2. Data yang konsisten** | Migrasi SQLite, pemisahan data demo dari pemantauan, sesi berversi, agregasi volume, filter, riwayat lengkap, dan CSV. | Hitungan Dashboard, Riwayat, dan CSV cocok untuk filter yang sama. Uji memastikan replay tidak mengubah total operasional, batas hari WIB benar, dan interval kamera putus berbeda dari hitungan nol. |
| **3. MVP untuk pilot** | Masuk dan Akun, konfigurasi satu sumber, pratinjau area dan garis, pemulihan saat kamera terputus, pencadangan, dan paket instalasi. | Operator bisa menyiapkan kamera tetap dan menyelesaikan alur tanpa mengedit JSON. Uji akses memastikan video dan API membutuhkan sesi. Setelah koneksi atau aplikasi pulih, data sebelumnya tetap dapat dibuka. Cadangan berhasil dipulihkan di instalasi uji. |
| **4. Evaluasi pilot dan rilis v1** | Jalankan pada sumber serta perangkat target, lakukan hitung manual pada sampel video, dan perbaiki hambatan utama operator. | Catat selisih hitungan total dan per jenis, jumlah kendaraan yang terlewat atau tercatat ganda, kestabilan koneksi, latensi, dan penggunaan perangkat. Tetapkan ambang penerimaan bersama pemilik pilot sebelum uji dinilai. Rilis v1 setelah perangkat dan alur kerja memenuhi ambang itu. |

Sesudah v1, prioritaskan berdasarkan hasil pilot. Kandidat berikutnya adalah beberapa kamera, peran peninjau, notifikasi ketika sumber putus, dan analisis kecepatan yang telah diuji lapangan.

## Implementasi saat ini

- [Antarmuka](traffic_inspector/templates/) sudah menyediakan Beranda, Dashboard, Monitor, Riwayat, Sumber, serta akun operator. [Layanan web](traffic_inspector/web.py) melindungi halaman, API, preview, dan CSV dengan sesi login lokal.
- [Penyimpanan SQLite](traffic_inspector/store.py) menyimpan sesi, penghitungan, dan interval yang terpantau. Sesi demo dan data lama tetap tersedia di Riwayat. Dashboard membuka data operasional sebagai pilihan awal.
- [Worker](traffic_inspector/worker.py) menjalankan [pipeline video](traffic_inspector/vision.py) dan menerbitkan preview dengan atau tanpa anotasi. [Panduan pemasangan](README.md) mencakup mode demo lokal dan dua layanan `systemd` untuk Pi.
- Penerimaan lapangan tetap membutuhkan uji pada Raspberry Pi 5 dan kamera target. Catat hasil hitung manual, FPS deteksi, latensi UI dan preview, serta suhu perangkat sebelum memilih model dan kapasitas untuk pilot.
