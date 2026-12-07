#!/usr/bin/env bash
# Deneyap Simülatörü tek komutluk başlatıcı & ilk kurulum kontrol betiği.
#
# Kullanım:
#   ./run.sh                  # Tam mod (Sanal USB + QEMU + GUI)
#   ./run.sh --no-usb         # Yerel mod (sudo gerekmez)
#   ./run.sh --check          # Tüm bağımlılıkları yeniden kontrol et ve başlat
#   ./run.sh --flash foo.bin  # Özel flash dosyasıyla başlat

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$ROOT/.venv"
VENV_PY="$VENV/bin/python3"
SETUP_STAMP="$VENV/.deneyap_sim_ready"
REQUIREMENTS="$ROOT/requirements.txt"

FORCE_CHECK=0
NO_USB=0
APP_ARGS=()

for arg in "$@"; do
    case "$arg" in
        --check)
            FORCE_CHECK=1
            ;;
        --no-usb)
            NO_USB=1
            APP_ARGS+=("$arg")
            ;;
        *)
            APP_ARGS+=("$arg")
            ;;
    esac
done

info() { echo "[run] $*"; }
err()  { echo "[run] HATA: $*" >&2; }

check_and_setup() {
    info "İlk kurulum / bağımlılık kontrolü başlıyor..."

    # 1. Python 3
    info "[1/5] Python 3 kontrol ediliyor..."
    if ! command -v python3 >/dev/null 2>&1; then
        err "python3 bulunamadı. Kurmak için: sudo apt install python3 python3-venv"
        exit 1
    fi

    # 2. Sanal ortam (.venv)
    if [ ! -x "$VENV_PY" ]; then
        info "[2/5] Python sanal ortamı (.venv) oluşturuluyor..."
        if ! python3 -m venv "$VENV"; then
            err "python3 -m venv başarısız. Kurmak için: sudo apt install python3-venv"
            exit 1
        fi
    else
        info "[2/5] Sanal ortam hazır: $VENV"
    fi

    # 3. Python bağımlılıkları (requirements.txt)
    if [ "$FORCE_CHECK" -eq 1 ] || [ ! -f "$SETUP_STAMP" ] || [ "$REQUIREMENTS" -nt "$SETUP_STAMP" ] || ! "$VENV_PY" -c "import PySide6" 2>/dev/null; then
        info "[3/5] Python paketleri kuruluyor (requirements.txt — ilk seferde PySide6 ~200 MB indirilir)..."
        "$VENV_PY" -m pip install -r "$REQUIREMENTS"
    else
        info "[3/5] Python paketleri hazır."
    fi

    # 4. QEMU (qemu-system-xtensa) kontrolü
    local qemu_bin
    qemu_bin="$(cd "$ROOT" && "$VENV_PY" -c "from qemu.install import find_qemu_bin; print(find_qemu_bin())")"
    if [ ! -x "$qemu_bin" ] && ! command -v "$qemu_bin" >/dev/null 2>&1; then
        info "[4/5] qemu-system-xtensa bulunamadı, Deneyap QEMU indiriliyor..."
        (cd "$ROOT" && "$VENV_PY" -m qemu.install)
    else
        info "[4/5] QEMU hazır: $qemu_bin"
    fi

    # 5. Linux vhci-hcd çekirdek modülü kontrolü (USB modu için)
    if [ "$NO_USB" -eq 0 ]; then
        info "[5/5] Linux vhci-hcd (sanal USB) çekirdek modülü kontrol ediliyor..."
        if [ ! -d /sys/devices/platform/vhci_hcd.0 ] && ! modinfo vhci-hcd >/dev/null 2>&1; then
            err "'vhci-hcd' çekirdek modülü bulunamadı."
            err "Kurmak için: sudo apt install linux-modules-extra-$(uname -r)"
            err "Veya USB olmadan denemek için: ./run.sh --no-usb"
            exit 1
        fi
    else
        info "[5/5] USB kontrolü atlandı (--no-usb)."
    fi

    touch "$SETUP_STAMP"
    info "Kurulum tamamlandı, arayüz başlatılıyor..."
}

# İlk çalıştırmada, requirements.txt güncellendiyse veya --check verildiyse kontrol et
if [ "$FORCE_CHECK" -eq 1 ] || [ ! -f "$SETUP_STAMP" ] || [ "$REQUIREMENTS" -nt "$SETUP_STAMP" ]; then
    check_and_setup
fi

cd "$ROOT"

# Yerel mod veya zaten root: doğrudan başlat
if [ "$NO_USB" -eq 1 ] || [ "$(id -u)" -eq 0 ]; then
    exec "$VENV_PY" -m gui.app "${APP_ARGS[@]}"
fi

# Tam mod (Sanal USB) sudo ister: sadece ekran değişkenlerini geçirerek dconf/XDG uyarılarını önle
ENV_ARGS=("QT_QPA_PLATFORMTHEME=")
[ -n "${DISPLAY:-}" ]         && ENV_ARGS+=("DISPLAY=$DISPLAY")
[ -n "${XAUTHORITY:-}" ]      && ENV_ARGS+=("XAUTHORITY=$XAUTHORITY")
[ -n "${WAYLAND_DISPLAY:-}" ] && ENV_ARGS+=("WAYLAND_DISPLAY=$WAYLAND_DISPLAY")
[ -n "${QT_QPA_PLATFORM:-}" ] && ENV_ARGS+=("QT_QPA_PLATFORM=$QT_QPA_PLATFORM")

exec sudo "${ENV_ARGS[@]}" "$VENV_PY" -m gui.app "${APP_ARGS[@]}"
