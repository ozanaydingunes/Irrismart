#!/data/data/com.termux/files/usr/bin/bash
# ANTAKYA — 04:17 | Termux kurulum ve çalıştırma betiği
# Kullanım (Termux içinde):
#   curl -fsSLo kur.sh https://raw.githubusercontent.com/ozanaydingunes/Irrismart/ccr-79ebfe25-q42i0a/antakya_0417/kur.sh && bash kur.sh
set -e
KAYNAK="https://raw.githubusercontent.com/ozanaydingunes/Irrismart/ccr-79ebfe25-q42i0a/antakya_0417"

echo "== ANTAKYA — 04:17 kurulumu başlıyor =="
termux-wake-lock 2>/dev/null || true   # ekran kapansa da işlem devam etsin

# 1) Depolama izni (İndirilenler klasörüne yazmak için)
if [ ! -d "$HOME/storage/downloads" ]; then
  echo ">> Açılan pencerede depolama iznine 'İzin ver' deyin."
  termux-setup-storage || true
  for i in $(seq 1 60); do [ -d "$HOME/storage/downloads" ] && break; sleep 1; done
fi

# 2) Paketler (yalnızca gerekenler)
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get -y -o Dpkg::Options::=--force-confnew upgrade
apt-get -y install python ffmpeg
pip install --quiet openpyxl || echo "(openpyxl kurulamadı; xlsx yerine csv kullanılacak)"

ffmpeg -hide_banner -encoders 2>/dev/null | grep -q libx264 || echo "UYARI: ffmpeg libx264 içermiyor!"

# 3) Ana betik
curl -fsSL "$KAYNAK/antakya.py" -o "$HOME/antakya.py"

# 4) Çalıştır
python "$HOME/antakya.py" "$@"
termux-wake-unlock 2>/dev/null || true
echo "== Bitti. Dosyalar: İndirilenler/ANTAKYA_0417 =="
