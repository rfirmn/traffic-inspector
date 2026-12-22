# Traffic Inspector

Traffic Inspector menjalankan pemantauan satu kamera, penyimpanan SQLite, dan antarmuka web pada perangkat yang sama. Beranda menampilkan ringkasan, Dashboard menelusuri volume lalu lintas, Monitor menampilkan video, dan Riwayat menyediakan data per kendaraan, sesi, serta ekspor CSV. Akun lokal disiapkan saat pemasangan.

## Menjalankan di komputer pengembangan

Gunakan Python 3.11 atau lebih baru. Dari direktori proyek, buat lingkungan Python, pasang dependensi, dan siapkan akun operator.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m traffic_inspector.auth --username operator
TRAFFIC_LOCAL_WORKER=1 uvicorn app:app --host 127.0.0.1 --port 8000 --workers 1
```

Buka [Traffic Inspector lokal](http://127.0.0.1:8000), masuk dengan kata sandi yang baru dibuat, lalu pilih **Sumber → Aktifkan** pada kartu **Video contoh**. Monitor akan menampilkan video dan hitungan sesi.

Akun disimpan sebagai hash di `.runtime/auth.json`. Untuk mengganti kata sandi, hentikan web, jalankan kembali perintah akun dengan `--replace`, lalu hidupkan web kembali. Web memakai satu proses dan menyimpan sesi login sementara dalam memori.

## Model deteksi

Letakkan **satu** model YOLO di folder `models/`, dengan nama bebas. Aplikasi memakainya tanpa perubahan kode atau `config.json`. Repo sudah menyertakan `yolo26n_ncnn_model` (YOLO26n, NCNN 320×320, lisensi AGPL-3.0 dari Ultralytics), jadi aplikasi bisa langsung dipasang setelah `git clone`. Model lain yang Anda letakkan di folder ini tidak ikut ke Git.

| Bentuk | Contoh | Catatan |
| --- | --- | --- |
| Bobot PyTorch | `models/yolo26n.pt` | Praktis untuk pengembangan |
| Ekspor NCNN | `models/yolo26n_ncnn_model/` | Disarankan untuk CPU Raspberry Pi |

Untuk mengganti model, hapus yang lama dan salin yang baru. Di Pi, jalankan lagi `sudo ./deploy/install.sh`; di komputer pengembangan, mulai ulang aplikasi. Jika folder kosong atau berisi lebih dari satu model, Monitor menampilkan pesan kesalahan. Kelas dicocokkan berdasarkan nama (`car`/`mobil`, `motorcycle`/`motorbike`/`motor`, `bus`, `truck`/`truk`), sehingga model hasil pelatihan sendiri dapat dipakai walaupun nomor kelasnya berbeda.

### Ukuran model dan kecepatan

Deteksi hanya berjalan pada potongan gambar di sekitar area pengamatan, jadi area yang lebih kecil berarti analisis lebih cepat. Buat ekspor NCNN di komputer pengembangan dengan ukuran yang sesuai, lalu salin foldernya ke `models/`:

```sh
# Area pengamatan sekitar setengah gambar 720p atau kurang
yolo export model=yolo26n.pt format=ncnn imgsz=320 half=True

# Area pengamatan hampir seluruh gambar 16:9 (tinggi,lebar)
yolo export model=yolo26n.pt format=ncnn imgsz=384,640 half=True
```

Untuk ukuran lain, lihat **Area deteksi** di Monitor → **Detail teknis**. Pada video 720p, bagi dua lebar dan tingginya, lalu bulatkan ke kelipatan 32. Input yang jauh lebih kecil dari itu lebih cepat, tetapi kendaraan kecil bisa terlewat.

**Kecepatan analisis** di tempat yang sama menunjukkan FPS sebenarnya dibandingkan FPS kamera. Targetkan 25–30 FPS dan minimal 15 FPS yang stabil. Monitor memberi peringatan di bawah 10 FPS.

## Memilih sumber

Atur sumber yang tersedia saat memulai worker. Pengaturan di web memilih sumber yang sudah disiapkan dan menyimpan poligon, garis hitung, serta arah penghitungan kamera secara lokal. URL dan kredensial kamera dikelola di perangkat.

| Sumber | Pengaturan worker |
| --- | --- |
| Webcam USB pada Raspberry Pi | `TRAFFIC_SOURCE=/dev/video0`. Aplikasi meminta MJPEG 1280×720 30 FPS, lalu 640×480, lalu mode bawaan webcam. |
| Webcam di macOS untuk pengembangan | `TRAFFIC_SOURCE=webcam:0`, dengan izin akses kamera untuk terminal |
| IP camera | `TRAFFIC_SOURCE` berisi URL RTSP atau HTTP(S) dari kamera |
| Video demo bawaan | Tersedia di halaman Sumber. Pilih **Putar ulang** sesudah sesi selesai. |
| Video demo sendiri | `TRAFFIC_DEMO_VIDEO` menunjuk ke berkas video yang terbaca oleh worker. Sesuaikan geometri tingkat atas `config.json` dengan sudut video tersebut. |

Konfigurasi lain tersedia di [contoh environment](deploy/traffic-inspector.env.example). Gunakan **Sumber** untuk menggeser batas area dan garis hitung di pratinjau kamera aktif. Setiap perubahan geometri memulai sesi baru jika kamera sedang aktif. Pengaturan lanjutan detektor dan pengukuran dijelaskan di [panduan kalibrasi](docs/kalibrasi.md).

Video contoh 720p berasal dari [repositori rust-road-traffic](https://github.com/LdDl/rust-road-traffic/blob/master/data/4K_Video_of_Highway_Traffic.mp4). Verifikasi hak distribusinya sebelum memublikasikan video. Penghitungan demo dan putar ulang tersimpan sebagai sesi demo. Dashboard operasional menampilkan sesi kamera, sedangkan Riwayat dapat menampilkan sesi demo dan data lama.

## Pemasangan Raspberry Pi 5

Jalankan web dan worker sebagai dua layanan `systemd` pada Raspberry Pi OS Lite 64-bit (Bookworm atau Trixie). Worker membaca kamera, menjalankan deteksi dan pelacakan, serta menerbitkan preview. Web membaca status dan SQLite. Restart web mengakhiri sesi login saat itu, sementara pemantauan bisa terus berjalan.

Jalankan dari direktori proyek pada Pi. Model bawaan di `models/` langsung dipakai:

```sh
sudo ./deploy/install.sh
```

Skrip menanyakan kamera, akses jaringan lokal, dan kata sandi akun `operator`, kemudian memasang dan menjalankan kedua layanan.

YOLO (`torch`, `torchvision`, `ultralytics`) harus sudah terpasang di Pi, di Python sistem atau di venv dalam folder home pengguna yang menjalankan `sudo`, dengan versi Python yang sama dengan sistem. Skrip hanya mencarinya dan memakainya langsung di tempatnya, tanpa menyalin atau mengubah isinya. Paket aplikasi yang belum ada dipasang terpisah di `/opt/traffic-inspector/.venv` dan memerlukan internet. Jika ada beberapa venv, sebutkan yang ingin dipakai:

```sh
sudo ./deploy/install.sh ~/nama-venv
```

Jangan hapus atau pindahkan venv itu selama aplikasi dipakai. Agar layanan dapat membacanya, skrip memberi akun `traffic-inspector` izin melewati folder home, tanpa izin melihat daftar isinya.

Jalankan **perintah yang sama** untuk:

- **Memperbarui aplikasi**, setelah `git pull`.
- **Mengganti model**, setelah menukar isi `models/`. Jika `models/` kosong, model yang sudah terpasang dipertahankan.

Akun, pengaturan kamera, database, dan `config.json` yang sudah terpasang tidak ditimpa. Pemantauan berhenti sebentar dan sesi login berakhir setiap kali skrip dijalankan.

| Lokasi | Isi |
| --- | --- |
| `/opt/traffic-inspector` | Aplikasi, model, dan `config.json` |
| `/var/lib/traffic-inspector` | Database dan akun |
| `/etc/traffic-inspector/traffic-inspector.env` | Kamera, alamat web, dan pengaturan lain |

Default web mendengarkan `127.0.0.1:8000`. Untuk penggunaan rutin dari laptop atau ponsel, letakkan reverse proxy HTTPS di jaringan lokal dan setel `TRAFFIC_SECURE_COOKIES=1`. Untuk uji di LAN tepercaya, `UVICORN_HOST=0.0.0.0` membuka akses HTTP dan cookie Secure dibiarkan nonaktif. Batasi akses perangkat ke jaringan yang dikehendaki.

Setelah mengubah berkas environment, mulai ulang kedua layanan:

```sh
sudo systemctl restart traffic-inspector-worker.service traffic-inspector-web.service
```

Jalankan `journalctl -u traffic-inspector-worker.service -u traffic-inspector-web.service` untuk melihat log. Mode `TRAFFIC_LOCAL_WORKER=1` khusus untuk perintah pengembangan satu proses di atas.

### Database dan cadangan

Default pengembangan adalah `traffic.db` di direktori proyek. Web atau worker memigrasikan database lama saat menggunakannya. Migrasi mempertahankan sesi historis dan menandainya sebagai **Data lama**. Waktu disimpan dalam UTC dan periode pelaporan mengikuti WIB.

Ambil cadangan SQLite konsisten saat aplikasi berjalan dengan perintah berikut, menggunakan nama tujuan baru setiap kali.

```sh
sudo sqlite3 /var/lib/traffic-inspector/traffic.db \
  '.backup /var/lib/traffic-inspector/traffic-backup.db'
```

Simpan cadangan database, berkas akun, dan pengaturan sumber pada penyimpanan yang dibatasi aksesnya. Untuk uji pemulihan, arahkan instalasi terpisah ke salinan cadangan melalui `TRAFFIC_DB`, `TRAFFIC_RUNTIME_DIR`, dan `TRAFFIC_AUTH_FILE`, lalu periksa Riwayat sebelum menjadikan cadangan sebagai sumber data utama.

## Pengujian dan penerimaan perangkat

```sh
python -m pytest -q
```

Uji pada Pi dengan kamera target mencakup hitung manual pembanding, FPS analisis, keterlambatan preview, waktu respons Dashboard, suhu, koneksi ulang, dan pemulihan setelah restart. Pemilihan model CPU atau AI HAT bergantung pada hasil uji konfigurasi aktual. Stabilisasi, kualitas video, dan kendaraan yang tertutup dapat memengaruhi hitungan. Kecepatan pada video contoh masih berupa estimasi dari konfigurasi prototipe.
