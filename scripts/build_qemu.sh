#!/usr/bin/env bash
# third_party/qemu (submodule) kaynağından ESP32-S3 QEMU'yu derler ve
# tools/qemu-deneyap/ altına kurar. qemu/install.py bu sürümü öncelikli kullanır.
#
#   ./scripts/build_qemu.sh          # yapılandır (gerekirse) + derle + kur
#   ./scripts/build_qemu.sh --clean  # build/ klasörünü silip baştan derle
#
# Gerekli paketler (Ubuntu/Debian):
#   sudo apt install build-essential git ninja-build python3-venv libglib2.0-dev \
#       libpixman-1-dev libgcrypt20-dev libslirp-dev libfdt-dev libsdl2-dev \
#       python3-tomli flex bison

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/third_party/qemu"
PREFIX="$ROOT/tools/qemu-deneyap"

if [ ! -f "$SRC/configure" ]; then
    echo "[build_qemu] submodule boş, indiriliyor..."
    git -C "$ROOT" submodule update --init third_party/qemu
fi

cd "$SRC"

if [ "${1:-}" = "--clean" ]; then
    rm -rf build
fi

if [ ! -f build/build.ninja ]; then
    # Espressif'in .github/workflows/scripts/configure-native.sh ayarlarıyla aynı
    ./configure \
        --bindir=bin \
        --datadir=share/qemu \
        --enable-gcrypt \
        --enable-sdl \
        --enable-pixman \
        --enable-slirp \
        --enable-stack-protector \
        --prefix="$PREFIX" \
        --target-list=xtensa-softmmu \
        --with-pkgversion=deneyap \
        --with-suffix="" \
        --without-default-features
fi

ninja -C build -j"$(nproc)"
ninja -C build install

echo "[build_qemu] kuruldu: $PREFIX/bin/qemu-system-xtensa"
"$PREFIX/bin/qemu-system-xtensa" --version | head -1
