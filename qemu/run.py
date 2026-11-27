"""
Tam simülatör: ROM bootloader (yükleme) + QEMU (çalıştırma) + UART köprüsü.

    sudo python3 -m qemu.run
    sudo python3 -m qemu.run --qemu-bin ~/esp-qemu/bin/qemu-system-xtensa --machine esp32s3
"""

# ----- IMPORTS ----- #
import argparse
import os
import signal

from bootloader.rom import FLASH_SIZE, RomBootloader
from port.usbip_port import UsbipPort
from qemu.install import find_qemu_bin
from qemu.process import DEFAULT_MACHINE, QemuProcess
from qemu.sim import Simulator
# ----- ./IMPORTS ----- #


def load_flash(bl, path):
    if path and os.path.exists(path) and os.path.getsize(path) == FLASH_SIZE:
        with open(path, "rb") as f:
            bl.flash[:] = f.read()
        print(f"[sim] flash yüklendi: {path}")


def save_flash(bl, path):
    if path:
        with open(path, "wb") as f:
            f.write(bl.flash)
        print(f"[sim] flash içeriği kaydedildi: {path}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qemu-bin", default=find_qemu_bin(), help="qemu-system-xtensa yolu (varsayılan: otomatik)")
    ap.add_argument("--machine", default=DEFAULT_MACHINE, help="QEMU makinesi (esp32s3 / esp32)")
    ap.add_argument("--flash", default="flash.bin", help="flash dosyası (açılışta okunur, çıkışta yazılır)")
    args = ap.parse_args()

    def _stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    bl = RomBootloader()
    load_flash(bl, args.flash)

    port = UsbipPort()
    qemu = QemuProcess(on_output=port.write, binary=args.qemu_bin, machine=args.machine)
    sim = Simulator(bl, qemu, port.write, port_clear=port.clear_tx)

    port.open()
    print(f"[sim] hazır: {port.name}")
    try:
        sim.start()
        while True:
            while not port.line_events.empty():
                sim.on_line_event(*port.line_events.get_nowait())
            data = port.read()
            if data:
                sim.on_host_data(data)
    except KeyboardInterrupt:
        print("\n[sim] kapatılıyor")
    finally:
        sim.shutdown()
        port.close()
        save_flash(bl, args.flash)


if __name__ == "__main__":
    main()
