# Traffic Inspector

Traffic Inspector menjalankan pemantauan satu kamera, penyimpanan SQLite, dan antarmuka web pada perangkat yang sama. Beranda menampilkan ringkasan, Dashboard menelusuri volume lalu lintas, Monitor menampilkan video, dan Riwayat menyediakan data per kendaraan, sesi, serta ekspor CSV. Akun lokal disiapkan saat pemasangan.

## Menjalankan di komputer pengembangan

Gunakan Python 3.12 atau lebih baru. Dari direktori proyek, buat lingkungan Python, pasang dependensi, dan siapkan akun operator.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m traffic_inspector.auth --username operator
TRAFFIC_LOCAL_WORKER=1 uvicorn app:app --host 127.0.0.1 --port 8000 --workers 1
```

Buka [Traffic Inspector lokal](http://127.0.0.1:8000), masuk dengan kata sandi yang baru dibuat, lalu pilih **Sumber → Aktifkan** pada kartu **Video contoh**. Monitor akan menampilkan video dan hitungan sesi. Model YOLO26n mungkin diunduh saat pertama kali sumber dinyalakan. Jika bobot sudah tersedia, atur `TRAFFIC_MODEL` ke lokasi berkas atau direktori model ekspor yang sesuai.

Akun disimpan sebagai hash di `.runtime/auth.json`. Untuk mengganti kata sandi, hentikan web, jalankan kembali perintah akun dengan `--replace`, lalu hidupkan web kembali. Web memakai satu proses dan menyimpan sesi login sementara dalam memori.

## Memilih sumber

Atur sumber yang tersedia saat memulai worker. Pengaturan di web memilih sumber yang sudah disiapkan dan menyimpan poligon, garis hitung, serta arah penghitungan kamera secara lokal. URL dan kredensial kamera dikelola di perangkat.

| Sumber | Pengaturan worker |
| --- | --- |
| Webcam USB pada Raspberry Pi | `TRAFFIC_SOURCE=/dev/video0` |
| Webcam di macOS untuk pengembangan | `TRAFFIC_SOURCE=webcam:0`, dengan izin akses kamera untuk terminal |
| IP camera | `TRAFFIC_SOURCE` berisi URL RTSP atau HTTP(S) dari kamera |
| Video demo bawaan | Tersedia di halaman Sumber. Pilih **Putar ulang** sesudah sesi selesai. |
| Video demo sendiri | `TRAFFIC_DEMO_VIDEO` menunjuk ke berkas video yang terbaca oleh worker. Sesuaikan geometri tingkat atas `config.json` dengan sudut video tersebut. |

Konfigurasi lain tersedia di [contoh environment](deploy/traffic-inspector.env.example). Gunakan **Sumber** untuk menggeser batas area dan garis hitung di pratinjau kamera aktif. Setiap perubahan geometri memulai sesi baru jika kamera sedang aktif. Pengaturan lanjutan detektor dan pengukuran dijelaskan di [panduan kalibrasi](docs/kalibrasi.md).

Video contoh 720p berasal dari [repositori rust-road-traffic](https://github.com/LdDl/rust-road-traffic/blob/master/data/4K_Video_of_Highway_Traffic.mp4). Verifikasi hak distribusinya sebelum memublikasikan video. Penghitungan demo dan putar ulang tersimpan sebagai sesi demo. Dashboard operasional menampilkan sesi kamera, sedangkan Riwayat dapat menampilkan sesi demo dan data lama.

## Pemasangan Raspberry Pi 5

Jalankan web dan worker sebagai dua layanan `systemd` pada Raspberry Pi OS Lite 64-bit. Worker membaca kamera, menjalankan deteksi dan pelacakan, serta menerbitkan preview. Web membaca status dan SQLite. Restart web mengakhiri sesi login saat itu, sementara pemantauan bisa terus berjalan.

Unit contoh memakai `/opt/traffic-inspector` sebagai direktori aplikasi dan `/var/lib/traffic-inspector` sebagai direktori data. Jalankan dari direktori proyek pada Pi.

```sh
sudo apt install python3-venv libgl1 libglib2.0-0t64 sqlite3
sudo useradd --system --user-group --home-dir /var/lib/traffic-inspector --shell /usr/sbin/nologin traffic-inspector
sudo install -d /opt/traffic-inspector /etc/traffic-inspector
sudo install -d -o traffic-inspector -g traffic-inspector -m 0750 /var/lib/traffic-inspector
sudo cp -r app.py requirements.txt config.json traffic_inspector data /opt/traffic-inspector/
sudo python3 -m venv /opt/traffic-inspector/.venv
sudo /opt/traffic-inspector/.venv/bin/python -m pip install -r /opt/traffic-inspector/requirements.txt
sudo install -m 0600 deploy/traffic-inspector.env.example /etc/traffic-inspector/traffic-inspector.env
sudo install -m 0644 deploy/*.service /etc/systemd/system/
sudo -u traffic-inspector env PYTHONPATH=/opt/traffic-inspector /opt/traffic-inspector/.venv/bin/python \
  -m traffic_inspector.auth --file /var/lib/traffic-inspector/auth.json --username operator
```

Ubah `TRAFFIC_SOURCE` di `/etc/traffic-inspector/traffic-inspector.env` agar menunjuk ke kamera pada Pi. Default web mendengarkan `127.0.0.1:8000`. Untuk penggunaan rutin dari laptop atau ponsel, letakkan reverse proxy HTTPS di jaringan lokal dan setel `TRAFFIC_SECURE_COOKIES=1`. Untuk uji singkat di LAN terisolasi, `UVICORN_HOST` bisa diisi alamat IP LAN Pi dan cookie Secure dibiarkan nonaktif agar akses HTTP bekerja. Batasi akses perangkat ke jaringan yang dikehendaki.

```sh
sudo systemctl daemon-reload
sudo systemctl enable --now traffic-inspector-worker.service traffic-inspector-web.service
sudo systemctl status traffic-inspector-worker.service traffic-inspector-web.service
```

Jalankan `journalctl -u traffic-inspector-worker.service -u traffic-inspector-web.service` untuk melihat log. Setelah mengubah sumber dari environment, mulai ulang worker. Mulai ulang web juga jika daftar sumber atau pengaturan akses berubah. Mode `TRAFFIC_LOCAL_WORKER=1` khusus untuk perintah pengembangan satu proses di atas.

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
