#!/usr/bin/env bash
# Install or update Traffic Inspector on a Raspberry Pi 5: sudo ./deploy/install.sh [YOLO_VENV]
# YOLO must already be installed; it is used where it is, never copied or changed.
# Safe to run again: the account, camera settings, database, and calibration are kept.
set -Eeuo pipefail
umask 022

APP=/opt/traffic-inspector
DATA=/var/lib/traffic-inspector
ENV_DIR=/etc/traffic-inspector
UNIT_DIR=/etc/systemd/system
ENV_FILE=$ENV_DIR/traffic-inspector.env
AUTH_FILE=$DATA/auth.json
ACCOUNT=traffic-inspector
UNITS=(traffic-inspector-worker.service traffic-inspector-web.service)
VENV=$APP/.venv
PY=$VENV/bin/python
YOLO_ENV=${1:-}
export PYTHONDONTWRITEBYTECODE=1

step() { printf '\n==> %s\n' "$*"; }
die() { printf '\nGAGAL: %s\n' "$*" >&2; exit 1; }
trap 'printf "\nGAGAL pada baris %s. Perbaiki penyebab di atas, lalu jalankan lagi perintah yang sama.\n" "$LINENO" >&2' ERR

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
[[ $EUID -eq 0 ]] || die "Jalankan dengan sudo: sudo ./deploy/install.sh"
[[ $(uname -sm) == "Linux aarch64" ]] || die "Skrip ini untuk Raspberry Pi OS 64-bit."
[[ $REPO != "$APP" ]] || die "Jalankan dari folder proyek, bukan dari $APP."
if [[ -n $YOLO_ENV ]]; then YOLO_ENV=$(cd "$YOLO_ENV" && pwd) || die "Folder venv $1 tidak ditemukan."; fi
cd "$REPO"

step "Memeriksa Python dan model"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' ||
  die "Perlu Python 3.11 atau lebih baru (Raspberry Pi OS Bookworm atau Trixie)."
check_model() {
  PYTHONPATH=$REPO python3 -c '
import sys
from traffic_inspector.vision import ModelError, find_model
try:
    print("Model:", find_model(sys.argv[1]).name)
except ModelError as error:
    sys.exit(str(error))' "$1"
}
# An empty models/ in the project keeps the model that is already installed.
new_model=1
if [[ -z $(ls "$REPO/models" 2>/dev/null) && -n $(ls "$APP/models" 2>/dev/null) ]]; then
  new_model=0
  check_model "$APP/models" || die "Model terpasang tidak dapat dipakai."
else
  check_model "$REPO/models" || die "Periksa folder $REPO/models."
fi

step "Memeriksa paket sistem"
packages=(acl python3-venv libgl1 libglib2.0-0 sqlite3)
apt-get install -y "${packages[@]}" || { apt-get update && apt-get install -y "${packages[@]}"; }

step "Menyiapkan akun layanan dan folder"
id "$ACCOUNT" >/dev/null 2>&1 ||
  useradd --system --user-group --home-dir "$DATA" --shell /usr/sbin/nologin "$ACCOUNT"
install -d "$APP" "$ENV_DIR"
install -d -o "$ACCOUNT" -g "$ACCOUNT" -m 0750 "$DATA"

# Ask everything first; the rest runs unattended.
if [[ ! -f $ENV_FILE ]]; then
  camera="" lan=""
  if [[ -t 0 ]]; then
    step "Pengaturan awal"
    echo "Kamera: /dev/video0 untuk webcam USB, atau URL rtsp://... Kosongkan untuk video contoh saja."
    while read -r -p "Kamera: " camera && [[ -n $camera ]]; do
      if [[ $camera != *\'* ]] && CAMERA=$camera PYTHONPATH=$REPO python3 -c '
import os, sys
from traffic_inspector.settings import classify_camera
sys.exit(classify_camera(os.environ["CAMERA"]) is None)'; then break; fi
      echo "Alamat kamera tidak dikenali."
    done
    echo "Akses dari HP/laptop memakai HTTP tanpa enkripsi. Pilih y hanya di jaringan yang dipercaya."
    read -r -p "Buka akses dari jaringan lokal? [y/N] " lan
  fi
  # Written aside and moved, so an interrupted run never leaves a partial file.
  install -m 0600 deploy/traffic-inspector.env.example "$ENV_FILE.new"
  if [[ -n $camera ]]; then printf "\nTRAFFIC_SOURCE='%s'\n" "$camera" >>"$ENV_FILE.new"; fi
  if [[ $lan == [yY]* ]]; then sed -i 's/^UVICORN_HOST=.*/UVICORN_HOST=0.0.0.0/' "$ENV_FILE.new"; fi
  mv "$ENV_FILE.new" "$ENV_FILE"
fi
if [[ ! -f $AUTH_FILE ]]; then
  step "Membuat akun operator (kata sandi minimal 12 karakter)"
  for attempt in 1 2 3; do
    if PYTHONPATH=$REPO python3 -m traffic_inspector.auth --file "$AUTH_FILE" --username operator; then break; fi
    [[ $attempt -lt 3 ]] || die "Akun belum dibuat. Jalankan lagi perintah yang sama."
  done
fi
chown "$ACCOUNT:$ACCOUNT" "$AUTH_FILE"

stop_services() {
  local unit
  for unit in "${UNITS[@]}"; do
    if systemctl is-active --quiet "$unit"; then systemctl stop "$unit"; fi
  done
}

step "Memeriksa YOLO"
version=$(python3 -c 'import sys; print("python%d.%d" % sys.version_info[:2])')
# This file adds the YOLO folder to the app's own Python path.
link=$VENV/lib/$version/site-packages/traffic-inspector-yolo.pth
has_yolo() { [[ -d $1/torch && -d $1/torchvision && -d $1/ultralytics ]]; }
site=""
if [[ -n $YOLO_ENV ]]; then
  site=$YOLO_ENV/lib/$version/site-packages
  has_yolo "$site" || die "YOLO untuk $version tidak ada di $YOLO_ENV."
elif [[ -f $link ]] && has_yolo "$(cat "$link")"; then
  site=$(cat "$link")
elif ! (cd / && python3 -c 'import torch, torchvision, ultralytics') >/dev/null 2>&1; then
  user_home=$(getent passwd "${SUDO_USER:-root}" | cut -d: -f6)
  while IFS= read -r found; do
    if has_yolo "$(dirname "$found")"; then site=$(dirname "$found"); break; fi
  done < <(find "$user_home" -maxdepth 8 -type d -path "*/$version/site-packages/ultralytics" 2>/dev/null)
  [[ -n $site ]] || die "YOLO untuk $version tidak ditemukan di $user_home. Sebutkan venv-nya: sudo ./deploy/install.sh /lokasi/venv"
fi
echo "YOLO dipakai dari: ${site:-Python sistem}"

step "Menyiapkan paket aplikasi"
if [[ ! -f $link ]]; then
  # Also clears copies of YOLO left by earlier versions of this script.
  stop_services
  python3 -m venv --clear --system-site-packages "$VENV"
fi
printf '%s\n' "$site" >"$link"
# Let the service account pass through private folders on the way to YOLO, without listing them.
if [[ -n $site ]]; then
  folder=""
  IFS=/ read -ra parts <<<"${site#/}"
  for part in "${parts[@]}"; do
    folder+=/$part
    runuser -u "$ACCOUNT" -- test -x "$folder" || setfacl -m "u:$ACCOUNT:x" "$folder"
  done
fi
# Installs only what is missing, into the app's own environment.
"$PY" -m pip install -r requirements.txt
chmod -R a+rX "$VENV"
(cd / && runuser -u "$ACCOUNT" -- env YOLO_CONFIG_DIR="$DATA/ultralytics" YOLO_OFFLINE=1 YOLO_AUTOINSTALL=0 \
  "$PY" -c 'import av, cv2, lap, ncnn, torch, torchvision, ultralytics, uvicorn; print("YOLO", ultralytics.__version__, "siap")') ||
  die "Layanan tidak dapat memakai YOLO dari ${site:-Python sistem}."

step "Memasang aplikasi"
stop_services
rm -rf "$APP/traffic_inspector" "$APP/data"
cp -R app.py requirements.txt traffic_inspector data "$APP/"
if [[ ! -f $APP/config.json ]]; then
  cp config.json "$APP/"
elif ! cmp -s config.json "$APP/config.json"; then
  echo "config.json di $APP berbeda dari proyek dan dipertahankan."
fi
if [[ $new_model -eq 1 ]]; then
  rm -rf "$APP/models"
  cp -R models "$APP/"
fi
chmod -R a+rX "$APP/app.py" "$APP/requirements.txt" "$APP/config.json" "$APP/traffic_inspector" "$APP/data" "$APP/models"
for unit in "${UNITS[@]}"; do install -m 0644 "deploy/$unit" "$UNIT_DIR/"; done

step "Menjalankan layanan"
systemctl daemon-reload
systemctl enable "${UNITS[@]}"
systemctl restart "${UNITS[@]}"

setting() { sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1 | tr -d "\"'"; }
host=$(setting UVICORN_HOST)
port=$(setting UVICORN_PORT)
port=${port:-8000}
status_file=$(setting TRAFFIC_RUNTIME_DIR)/status.json
check_host=${host:-127.0.0.1}
if [[ $check_host == 0.0.0.0 ]]; then check_host=127.0.0.1; fi
ready=0
for _ in {1..30}; do
  if python3 - "http://$check_host:$port/masuk" "$status_file" <<'PY' 2>/dev/null; then ready=1; break; fi
import json, sys, urllib.request
urllib.request.urlopen(sys.argv[1], timeout=3).close()
sys.exit(not json.load(open(sys.argv[2]))["worker_online"])
PY
  sleep 1
done
if [[ $ready -ne 1 ]]; then
  journalctl --no-pager -n 40 -u "${UNITS[0]}" -u "${UNITS[1]}" || true
  die "Layanan belum siap. Lihat log di atas."
fi

if [[ $host == 0.0.0.0 ]]; then check_host=$(hostname -I | cut -d' ' -f1); fi
printf '\nSELESAI. Buka http://%s:%s dan masuk dengan akun yang dibuat saat pemasangan.\n' "$check_host" "$port"
echo "Pengaturan: $ENV_FILE"
