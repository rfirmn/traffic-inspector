# Traffic Inspector

Prototipe lokal untuk mendeteksi, melacak, dan menghitung kendaraan dari video atau satu stream CCTV. Aplikasi menampilkan bounding box, ID sementara, jenis kendaraan, estimasi kecepatan, serta dashboard dengan penyimpanan SQLite.

**Status kecepatan:** konfigurasi bawaan menggunakan ukuran jalan yang diasumsikan, bukan hasil pengukuran lapangan. Angka bertanda `Est.` adalah estimasi prototipe; akurasinya belum diketahui dan tidak boleh digunakan untuk penindakan.

## Persyaratan

- Python 3.12 dan `pip`.
- Koneksi internet untuk memasang dependensi dan mengunduh bobot YOLO26n saat pertama kali dijalankan.
- FFmpeg diperlukan untuk perintah inspeksi video pada panduan ini. Aplikasi menggunakan PyAV untuk membaca video.

## Menjalankan aplikasi

Dari direktori proyek:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app:app --host 127.0.0.1 --port 8000
```

Buka [http://127.0.0.1:8000](http://127.0.0.1:8000). Hentikan server dengan `Ctrl+C`.

Sumber bawaan adalah `data/traffic-highway.mp4`, video lokal 1280 × 720 berdurasi sekitar satu menit. [Video contoh berasal dari repositori rust-road-traffic](https://github.com/LdDl/rust-road-traffic/blob/master/data/4K_Video_of_Highway_Traffic.mp4); nama berkas sumber menyebut 4K, tetapi salinan yang digunakan beresolusi 720p. Periksa hak penggunaan dan distribusinya sebelum memublikasikan salinan video.

Untuk memakai sumber lain:

```sh
TRAFFIC_SOURCE='/path/ke/video.mp4' uvicorn app:app --host 127.0.0.1 --port 8000
```

`TRAFFIC_SOURCE` juga dapat berisi URL stream yang dapat diakses. Sesuaikan ROI, garis, arah, dan kalibrasi untuk setiap sumber baru. Kalibrasi bawaan terikat ke video contoh dan tidak otomatis digunakan untuk sumber lain.

Video lokal diproses sekali. Setelah selesai, tekan **Putar ulang video** untuk membuat sesi baru. Data sesi dan event disimpan di `traffic.db`; aplikasi tidak merekam video. ID kendaraan hanya berlaku dalam sesi pelacakan tersebut. Dashboard menggunakan zona waktu `Asia/Jakarta`: total mencakup seluruh event dalam periode yang dipilih, sedangkan rata-rata estimasi memakai sesi terakhir yang memiliki event dalam periode tersebut. Memutar ulang video menambahkan event baru tanpa menghapus event lama.

## Cara kerja

1. YOLO26n mendeteksi mobil, motor, bus, dan truk; ByteTrack menghubungkan deteksi antarframe dengan ID sementara.
2. Titik tengah sisi bawah bounding box digunakan sebagai perkiraan posisi kendaraan di jalan. Kendaraan diproses untuk pendataan jika titik tersebut berada dalam ROI.
3. Pada video contoh, garis biru **START / COUNT** memulai pengukuran dan mencatat kendaraan. Garis peach **FINISH** mengakhiri pengukuran. Kendaraan dihitung satu kali per ID per sesi.
4. Sistem mengubah posisi START dan FINISH menjadi koordinat jalan menggunakan homografi, kemudian membagi jarak kedua titik dengan selang waktu video:

   ```text
   kecepatan (km/jam) = jarak (meter) ÷ waktu tempuh (detik) × 3,6
   ```

5. Perpindahan longitudinal minimal **8 meter** wajib terpenuhi. Jika START atau FINISH tidak terdeteksi, timestamp tidak valid, ID terputus, atau jarak tidak cukup, hasil kecepatan tidak ditampilkan.

Timestamp berasal dari video; kecepatan pemrosesan komputer bukan pengganti waktu video. Jika hasil kecepatan tersedia setelah event COUNT, event tersebut diperbarui setelah FINISH.

## Mengatur sumber dan garis

Ubah `config.json`, lalu mulai ulang server. Variabel `TRAFFIC_CONFIG` dapat menunjuk ke berkas konfigurasi lain.

- `roi`: poligon area pendataan.
- `start_line`, `counting_line`, `finish_line`: masing-masing dua titik garis.
- `direction`: arah lintasan yang dihitung. Untuk garis yang ditulis dari kiri ke kanan, `1` berarti titik kendaraan bergerak dari atas ke bawah; `-1` membalik arah.
- `confidence`, `image_size`: pengaturan deteksi YOLO.
- `frame_step`: hanya untuk video lokal. Nilai bawaan `2` memproses satu dari dua frame agar lebih ringan; `1` memproses setiap frame dan dapat memperlambat video. Timestamp asli tetap digunakan. Melewatkan frame dapat membuat track terputus.

Semua koordinat garis dan ROI dinormalisasi: `[0, 0]` di kiri atas dan `[1, 1]` di kanan bawah. Untuk video 1280 × 720, ubah titik piksel `(x, y)` menjadi `[x / 1280, y / 720]`. Contohnya `(640, 360)` menjadi `[0.5, 0.5]`.

Untuk menyimpan satu frame acuan:

```sh
ffmpeg -ss 5 -i data/traffic-highway.mp4 -frames:v 1 /tmp/traffic-frame.png
```

Buka gambar dengan editor yang menampilkan posisi piksel kursor, pilih titik di jalan, lalu masukkan hasil normalisasinya ke `config.json`. Pada video contoh START dan COUNT memiliki koordinat yang sama; garis-garis tersebut dapat dipisahkan untuk sumber lain. Periksa arah dan posisi garis pada video setelah server dimulai ulang.

## Kalibrasi kecepatan

### Asumsi video contoh

Pada frame 1280 × 720, titik acuan di `config.json` diperkirakan berada di sekitar `(190, 390)`, `(337, 390)`, `(440, 285)`, dan `(348, 285)`. Sistem mengasumsikan jarak antar garis lajur **3,6576 m** dan satu siklus marka **12 m**: marka 3 m ditambah celah 9 m. Posisi pasangan marka dan ukuran aktualnya belum diverifikasi.

Area pengukuran saat ini melampaui bidang acuan tersebut. Ekstrapolasi perspektif, terutama dekat horizon, sangat sensitif terhadap kesalahan titik; kecepatan dapat meleset besar. Hasil asumsi disimpan sebagai `estimated` dan ditampilkan dengan label `Est.`, terpisah dari hasil kalibrasi berukuran nyata.

### Kalibrasi ulang

Untuk memperoleh skala yang lebih dapat dipertanggungjawabkan:

1. Gunakan frame asli dari kamera yang tetap posisi, arah, dan zoom-nya.
2. Pilih empat titik yang terlihat di permukaan jalan, tersebar di sekitar area START–FINISH.
3. Ukur atau dapatkan koordinat nyata keempat titik dalam meter. Pasangkan titik gambar dan titik jalan pada urutan yang sama, berkeliling membentuk bidang cembung.
4. Isi `calibration` di `config.json`. Koordinat gambar dinormalisasi; koordinat jalan dalam meter, dengan sumbu Y sejajar arah jalan. Nilai berikut hanya contoh format dan **bukan** kalibrasi video bawaan:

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

5. Pastikan titik potong kendaraan dengan START dan FINISH berada dalam bidang kalibrasi dan uji kembali. Mulai ulang server dan putar ulang video; event lama tidak dihitung ulang.

`quality: measured` menunjukkan konfigurasi menggunakan ukuran yang dimasukkan pengguna. Pilihan ini sendiri tidak membuktikan bahwa ukuran atau hasil kecepatannya akurat.

## Memvalidasi hasil

Kalibrasi mengatur skala; validasi menguji hasilnya terhadap referensi. Untuk kendaraan yang sama, catat waktu atau frame, jenis/lajur, kecepatan aplikasi, dan kecepatan referensi dari alat yang sesuai. Usahakan referensi mengukur rata-rata pada ruas dan waktu START–FINISH yang sama; kecepatan radar pada satu titik dapat berbeda jika kendaraan berubah kecepatan.

Sebagai uji awal, bandingkan sejumlah kendaraan berbeda dari beberapa lajur dan kondisi. Pisahkan data untuk menyetel kalibrasi dari data untuk mengevaluasi hasil. Laporkan rata-rata selisih absolut, kecenderungan terlalu tinggi atau rendah, rentang kesalahan, serta jumlah kendaraan yang berhasil diukur. Jumlah sampel harus disesuaikan dengan tujuan; tidak ada klaim akurasi tanpa pembandingan tersebut.

Video highway bawaan belum memiliki pengukuran jalan atau kecepatan referensi yang terverifikasi. Dataset seperti [BrnoCompSpeed](https://github.com/JakubSochor/BrnoCompSpeed) dapat digunakan untuk menguji metode dengan data referensi, tetapi tidak otomatis memvalidasi video bawaan.

## API

| Metode | Endpoint | Fungsi |
|---|---|---|
| GET | `/` | Halaman aplikasi. |
| GET | `/api/stream` | Video MJPEG dengan anotasi. |
| GET | `/api/status` | Status sumber, model, timestamp, kalibrasi, dan database. |
| GET | `/api/dashboard` | Ringkasan periode. |
| GET | `/api/events` | Aktivitas kendaraan terbaru. |
| POST | `/api/replay` | Memutar ulang video lokal setelah selesai. |

`/api/dashboard` dan `/api/events` menerima `start_date` dan `end_date` berformat `YYYY-MM-DD`. `/api/events` juga menerima `limit` dari 1 sampai 100.

## Pengujian

```sh
python -m pytest -q
```

Pengujian menggunakan data sintetis untuk geometri, timestamp/kecepatan, penyimpanan, API, dan pemutaran ulang. Hasilnya tidak menggantikan validasi akurasi pada kendaraan nyata.

## Keterbatasan

- Kendaraan yang tertutup atau berganti ID dapat terlewat atau terhitung lebih dari sekali.
- Video lokal dapat berjalan lambat jika inferensi lebih lambat daripada sumber. HLS dapat menambah latensi dan akses otomatis dapat ditolak penyedia.
- Performa, akurasi, dan kestabilan pada Raspberry Pi/Hailo belum divalidasi.
- Database lokal dan bobot model tidak dimasukkan ke Git; bobot model diunduh saat diperlukan.
