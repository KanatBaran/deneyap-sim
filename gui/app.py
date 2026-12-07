"""
Deneyap Simülatörü PySide6 Masaüstü Uygulaması.

Kullanım:
    sudo python3 -m gui.app                # Tam mod: Sanal USB (/dev/ttyACM0) + QEMU + GUI
    python3 -m gui.app --no-usb            # Yerel mod (root gerekmez): flash.bin + QEMU + GUI
"""

# ----- IMPORTS ----- #
import argparse
import signal
import sys

from PySide6.QtWidgets import QApplication

from gui.window import MainWindow
from gui.worker import SimulatorWorker
# ----- ./IMPORTS ----- #


def main():
    ap = argparse.ArgumentParser(description="Deneyap Kart v2 Type-C (ESP32-S3) Masaüstü Simülatörü")
    ap.add_argument("--qemu-bin", help="qemu-system-xtensa yolu (varsayılan: otomatik)")
    ap.add_argument("--flash", default="flash.bin", help="flash dosyası yolu")
    ap.add_argument("--no-usb", action="store_true", help="sanal USB portu olmadan yerel modda çalıştır (root gerekmez)")
    args = ap.parse_args()

    app = QApplication(sys.argv)
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    worker = SimulatorWorker(
        flash_path=args.flash,
        qemu_bin=args.qemu_bin,
        use_usb=not args.no_usb,
    )
    win = MainWindow(worker)
    win.show()
    rc = app.exec()
    win.deleteLater()
    app.processEvents()
    app.shutdown()
    sys.exit(rc)


if __name__ == "__main__":
    main()
