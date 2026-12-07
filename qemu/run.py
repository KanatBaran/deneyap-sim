"""
Tam simülatör (GUI'siz): ROM bootloader (yükleme) + QEMU (çalıştırma) + UART köprüsü.

    sudo python3 -m qemu.run
    sudo python3 -m qemu.run --qemu-bin ~/esp-qemu/bin/qemu-system-xtensa
"""

# ----- IMPORTS ----- #
import argparse
import os
import signal

from bootloader.rom import RomBootloader
from port.usbip_port import UsbipPort
from qemu.process import QemuProcess
from qemu.sim import Simulator
# ----- ./IMPORTS ----- #


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qemu-bin", help="qemu-system-xtensa yolu (varsayılan: otomatik)")
    ap.add_argument("--flash", default="flash.bin", help="flash dosyası (açılışta okunur, çıkışta yazılır)")
    args = ap.parse_args()

    def _stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    bl = RomBootloader()
    if os.path.exists(args.flash):
        bl.load(args.flash)
        print(f"[sim] flash yüklendi: {args.flash}")

    port = UsbipPort()
    qemu = QemuProcess(on_output=port.write, binary=args.qemu_bin)
    sim = Simulator(bl, qemu, port)

    port.open()
    print(f"[sim] hazır: {port.name}")
    try:
        sim.start()
        while True:
            sim.poll()
    except KeyboardInterrupt:
        print("\n[sim] kapatılıyor")
    finally:
        sim.shutdown()
        port.close()
        bl.save(args.flash)
        print(f"[sim] flash içeriği kaydedildi: {args.flash}")


if __name__ == "__main__":
    main()
