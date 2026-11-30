"""
Espressif QEMU (qemu-system-xtensa) otomatik kurucu ve bulucu.

    python3 -m qemu.install            # tools/qemu/ altına en güncel sürümü indirir
    python3 -m qemu.install --force    # varsa üzerine yeniden kurar
"""

# ----- IMPORTS ----- #
import argparse
import json
import os
import platform
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path
# ----- ./IMPORTS ----- #

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTALL_DIR = REPO_ROOT / "tools" / "qemu"
# third_party/qemu (submodule) kaynağından derlenen özel sürüm; varsa öncelikli kullanılır.
CUSTOM_BUILD_DIR = REPO_ROOT / "tools" / "qemu-deneyap"
RELEASES_API = "https://api.github.com/repos/espressif/qemu/releases/latest"
ASSET_PREFIX = "qemu-xtensa-softmmu-"


def _is_exec(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def find_qemu_bin(install_dir: Path = INSTALL_DIR) -> str:
    """Kurulu qemu-system-xtensa ikilisini arar; bulamazsa 'qemu-system-xtensa' döner."""
    # 0. Kaynaktan derlenen özel sürüm (tools/qemu-deneyap/)
    custom = CUSTOM_BUILD_DIR / "bin" / "qemu-system-xtensa"
    if _is_exec(custom):
        return str(custom)

    # 1. Proje içi tools/qemu/
    if install_dir.exists():
        for candidate in sorted(install_dir.rglob("qemu-system-xtensa")):
            if _is_exec(candidate):
                return str(candidate)

    # 2. Sistem PATH
    system_bin = shutil.which("qemu-system-xtensa")
    if system_bin:
        return system_bin

    # 3. ESP-IDF araç dizini (~/.espressif/tools/qemu-xtensa)
    idf_root = Path.home() / ".espressif" / "tools" / "qemu-xtensa"
    if idf_root.exists():
        for candidate in sorted(idf_root.rglob("qemu-system-xtensa"), reverse=True):
            if _is_exec(candidate):
                return str(candidate)

    return "qemu-system-xtensa"


def _platform_suffix() -> str:
    sys_name = platform.system().lower()
    arch = platform.machine().lower()
    if arch in ("amd64", "x86_64"):
        arch = "x86_64"
    elif arch in ("arm64", "aarch64"):
        arch = "aarch64"

    if sys_name == "linux" and arch in ("x86_64", "aarch64"):
        return f"-{arch}-linux-gnu.tar.xz"
    if sys_name == "darwin" and arch in ("x86_64", "aarch64"):
        return f"-{arch}-apple-darwin.tar.xz"
    raise RuntimeError(f"Desteklenmeyen platform: {sys_name}/{arch}")


def fetch_latest_asset() -> tuple[str, str, str]:
    """GitHub Releases API'den en güncel Espressif QEMU paket bilgisini alır."""
    suffix = _platform_suffix()
    req = urllib.request.Request(
        RELEASES_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "deneyap-sim",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        release = json.loads(resp.read().decode("utf-8"))

    tag = release.get("tag_name", "unknown")
    for asset in release.get("assets", []):
        name = asset.get("name", "")
        if name.startswith(ASSET_PREFIX) and name.endswith(suffix):
            return tag, name, asset["browser_download_url"]

    raise RuntimeError(
        f"{tag} sürümünde '{ASSET_PREFIX}*{suffix}' paketi bulunamadı."
    )


def _download(url: str, dest_file: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "deneyap-sim"})
    with urllib.request.urlopen(req, timeout=60) as resp, open(dest_file, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while chunk := resp.read(256 * 1024):
            out.write(chunk)
            done += len(chunk)
            size = f"{done / 1e6:.1f} / {total / 1e6:.1f} MB ({done * 100 / total:.0f}%)" if total else f"{done / 1e6:.1f} MB"
            print(f"\r[install] indiriliyor: {size}", end="", flush=True)
    print()


def install(dest: Path = INSTALL_DIR, force: bool = False) -> Path:
    """Espressif QEMU paketini tools/qemu/ altına indirir ve açar."""
    if not force and dest.exists():
        existing = [p for p in dest.rglob("qemu-system-xtensa") if _is_exec(p)]
        if existing:
            print(f"[install] QEMU zaten kurulu: {existing[0]}")
            return existing[0]

    print("[install] Espressif QEMU son sürümü sorgulanıyor...")
    tag, name, url = fetch_latest_asset()
    print(f"[install] sürüm: {tag} ({name})")

    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="qemu-dl-", dir=dest.parent) as tmp_dir:
        tmp_path = Path(tmp_dir)
        archive = tmp_path / name
        _download(url, archive)

        print("[install] arşiv açılıyor...")
        extract_dir = tmp_path / "extracted"
        extract_dir.mkdir()
        with tarfile.open(archive, "r:xz") as tf:
            tf.extractall(extract_dir)

        # Arşiv tek bir kök klasör içeriyorsa onun içeriğini al
        entries = list(extract_dir.iterdir())
        src_root = entries[0] if len(entries) == 1 and entries[0].is_dir() else extract_dir

        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(src_root), str(dest))

    bins = [p for p in dest.rglob("qemu-system-xtensa") if _is_exec(p)]
    if not bins:
        raise RuntimeError(f"Kurulum tamamlandı ancak {dest} içinde qemu-system-xtensa bulunamadı.")

    print(f"[install] kurulum tamamlandı: {bins[0]}")
    return bins[0]


def main() -> None:
    ap = argparse.ArgumentParser(description="Espressif QEMU kurulum aracı")
    ap.add_argument("--force", action="store_true", help="Mevcut kurulumun üzerine yeniden kur")
    args = ap.parse_args()
    try:
        install(force=args.force)
    except Exception as exc:
        print(f"[install] hata: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
