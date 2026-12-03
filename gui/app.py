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
from qemu.install import find_qemu_bin
from qemu.process import DEFAULT_MACHINE
# ----- ./IMPORTS ----- #


def main():
    ap = argparse.ArgumentParser(description="Deneyap Kart v2 Type-C (ESP32-S3) Masaüstü Simülatörü")
    ap.add_argument("--qemu-bin", default=find_qemu_bin(), help="qemu-system-xtensa yolu")
    ap.add_argument("--machine", default=DEFAULT_MACHINE, help="QEMU makinesi (esp32s3 / esp32)")
    ap.add_argument("--flash", default="flash.bin", help="flash dosyası yolu")
    ap.add_argument("--no-usb", action="store_true", help="sanal USB portu olmadan yerel modda çalıştır (root gerekmez)")
    args = ap.parse_args()

    app = QApplication(sys.argv)
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    worker = SimulatorWorker(
        flash_path=args.flash,
        qemu_bin=args.qemu_bin,
        machine=args.machine,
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
