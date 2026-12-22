# Penghitungan dan kalibrasi kecepatan

## Cara kerja

1. Model YOLO di folder `models/` mendeteksi mobil, motor, bus, dan truk; ByteTrack menghubungkan deteksi antarframe dengan ID sementara.
2. Titik tengah sisi bawah bounding box digunakan sebagai perkiraan posisi kendaraan di jalan. Kendaraan diproses untuk pendataan jika titik tersebut berada dalam ROI.
3. Pada video contoh, garis biru **START / COUNT** memulai pengukuran dan mencatat kendaraan. Garis peach **FINISH** mengakhiri pengukuran. Kendaraan dihitung satu kali per ID per sesi.
4. Sistem mengubah posisi START dan FINISH menjadi koordinat jalan menggunakan homografi, kemudian membagi jarak kedua titik dengan selang waktu video:

   ```text
   kecepatan (km/jam) = jarak (meter) ÷ waktu tempuh (detik) × 3,6
   ```

5. Perpindahan longitudinal minimal **8 meter** wajib terpenuhi. Jika START atau FINISH tidak terdeteksi, timestamp tidak valid, ID terputus, atau jarak tidak cukup, hasil kecepatan tidak ditampilkan.

Timestamp berasal dari video; kecepatan pemrosesan komputer bukan pengganti waktu video. Jika hasil kecepatan tersedia setelah event COUNT, event tersebut diperbarui setelah FINISH.

## Mengatur sumber dan garis

Atur area pengamatan, garis hitung, dan arah kamera aktif di halaman **Sumber**. Untuk pengaturan model atau titik pengukuran kecepatan, gunakan objek `camera` di `config.json` untuk kamera langsung. Konfigurasi tingkat atas berlaku pada video contoh. Variabel `TRAFFIC_CONFIG` dapat menunjuk ke berkas konfigurasi lain. Mulai ulang layanan pemantauan setelah konfigurasi berkas berubah.

- `roi`: poligon area pendataan.
- `start_line`, `counting_line`, `finish_line`: masing-masing dua titik garis.
- `direction`: arah lintasan yang dihitung. Untuk garis yang ditulis dari kiri ke kanan, `1` berarti titik kendaraan bergerak dari atas ke bawah; `-1` membalik arah.
- `confidence`, `image_size`: pengaturan deteksi YOLO. `image_size` adalah skala untuk gambar penuh dan mengecil mengikuti area deteksi. Model ekspor selalu memakai ukuran saat diekspor.
- `frame_step`: hanya untuk video lokal. Nilai bawaan `1` memproses setiap frame, sehingga video diputar lebih lambat jika perangkat tidak sanggup; `2` memproses satu dari dua frame agar lebih ringan. Timestamp asli tetap digunakan. Melewatkan frame dapat membuat track terputus.

Semua koordinat garis dan ROI dinormalisasi: `[0, 0]` di kiri atas dan `[1, 1]` di kanan bawah. Untuk video 1280 × 720, ubah titik piksel `(x, y)` menjadi `[x / 1280, y / 720]`. Contohnya `(640, 360)` menjadi `[0.5, 0.5]`.

Untuk menyimpan satu frame acuan:

```sh
ffmpeg -ss 5 -i data/traffic-highway.mp4 -frames:v 1 /tmp/traffic-frame.png
```

Buka gambar dengan editor yang menampilkan posisi piksel kursor, pilih titik di jalan, lalu masukkan hasil normalisasinya ke `config.json`. Pada video contoh START dan COUNT memiliki koordinat yang sama; garis-garis tersebut dapat dipisahkan untuk sumber lain. Periksa arah dan posisi garis pada video setelah sesi baru dimulai.

## Kalibrasi kecepatan

### Asumsi video contoh

Kalibrasi diperkirakan dari sembilan titik marka pada sekitar frame 500 (1280 × 720), di tiga batas lajur dan tiga siklus. Model mengasumsikan lebar lajur **3,6576 m** dan siklus marka **12 m** (3 m marka dan celah 9 m); ukuran nyata dan titik marka belum diverifikasi. START/COUNT dan FINISH diproyeksikan kira-kira 12 m pada model tersebut.

Kamera bergerak sepanjang video, sementara aplikasi menggunakan kalibrasi dan garis tetap. Pergeseran ini, titik yang sulit dikenali, dan asumsi dimensi dapat menyebabkan kesalahan besar. Hasil tetap diberi label `Est.` dan tidak tervalidasi; diperlukan titik acuan terukur dan stabilisasi atau kalibrasi per frame untuk meningkatkan keandalan.

### Kalibrasi ulang

Untuk memperoleh skala yang lebih dapat dipertanggungjawabkan:

1. Gunakan frame asli dari kamera yang tetap posisi, arah, dan zoom-nya.
2. Pilih empat titik yang terlihat di permukaan jalan, tersebar di sekitar area START–FINISH.
3. Ukur atau dapatkan koordinat nyata keempat titik dalam meter. Pasangkan titik gambar dan titik jalan pada urutan yang sama, berkeliling membentuk bidang cembung.
4. Isi `calibration` di bagian konfigurasi sumber yang sedang disiapkan. Koordinat gambar dinormalisasi; koordinat jalan dalam meter, dengan sumbu Y sejajar arah jalan. Nilai berikut hanya contoh format dan **bukan** kalibrasi video bawaan:

   ```json
   {
     "quality": "measured",
     "source": "/path/ke/video.mp4",
     "image_points": [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]],
     "ground_points_m": [[0, 0], [10, 0], [10, 20], [0, 20]],
     "min_longitudinal_m": 8
   }
   ```

   Masukkan objek tersebut sebagai nilai kunci `calibration`. Untuk data terukur, jangan sertakan `area` di luar bidang titik yang diukur. Nilai `min_longitudinal_m` tidak boleh kurang dari 8.

5. Pastikan titik potong kendaraan dengan START dan FINISH berada dalam bidang kalibrasi dan uji kembali. Mulai ulang layanan pemantauan, lalu uji sumber tersebut. Rekaman event lama tetap mengacu pada sesi asalnya.

`quality: measured` menunjukkan konfigurasi menggunakan ukuran yang dimasukkan pengguna. Pilihan ini sendiri tidak membuktikan bahwa ukuran atau hasil kecepatannya akurat.

## Memvalidasi hasil

Kalibrasi mengatur skala; validasi menguji hasilnya terhadap referensi. Untuk kendaraan yang sama, catat waktu atau frame, jenis/lajur, kecepatan aplikasi, dan kecepatan referensi dari alat yang sesuai. Usahakan referensi mengukur rata-rata pada ruas dan waktu START–FINISH yang sama; kecepatan radar pada satu titik dapat berbeda jika kendaraan berubah kecepatan.

Sebagai uji awal, bandingkan sejumlah kendaraan berbeda dari beberapa lajur dan kondisi. Pisahkan data untuk menyetel kalibrasi dari data untuk mengevaluasi hasil. Laporkan rata-rata selisih absolut, kecenderungan terlalu tinggi atau rendah, rentang kesalahan, serta jumlah kendaraan yang berhasil diukur. Jumlah sampel harus disesuaikan dengan tujuan; tidak ada klaim akurasi tanpa pembandingan tersebut.

Video highway bawaan belum memiliki pengukuran jalan atau kecepatan referensi yang terverifikasi. Dataset seperti [BrnoCompSpeed](https://github.com/JakubSochor/BrnoCompSpeed) dapat digunakan untuk menguji metode dengan data referensi, tetapi tidak otomatis memvalidasi video bawaan.


Setelah mengubah geometri kamera melalui antarmuka, salin nilai `roi`, `counting_line`, dan `direction` yang final ke objek `camera` pada berkas instalasi. Pasangkan geometri tersebut dengan `start_line`, `finish_line`, dan `calibration` yang diukur, lalu mulai ulang worker. Worker memakai kalibrasi instalasi saat geometri yang tersimpan cocok dengan geometri kalibrasi.
