"""
ROM bootloader taklidini çalıştırır.

    sudo python3 -m bootloader.run            # sanal USB port (/dev/ttyACM*)
    python3 -m bootloader.run --tcp 5555      # sudo'suz test: esptool --port socket://localhost:5555
"""

# ----- IMPORTS ----- #
import argparse
import signal
import socket

from bootloader.rom import RomBootloader
# ----- ./IMPORTS ----- #


def run_usbip(bl, dump):
    from port.usbip_port import UsbipPort

    port = UsbipPort()
    port.open()
    print(f"[sim] bootloader hazır: {port.name}")
    lines = (port.dtr, port.rts)

    try:
        while True:
            # DTR/RTS değişti = IDE kartı resetliyor -> ROM moduna dön
            if (port.dtr, port.rts) != lines:
                lines = (port.dtr, port.rts)
                print(f"[sim] reset (DTR={int(lines[0])} RTS={int(lines[1])})")
                bl.reset()
            data = port.read()
            if data:
                reply = bl.feed(data)
                if reply:
                    port.write(reply)

    except KeyboardInterrupt:
        print("\n[sim] kapatılıyor")

    finally:
        port.close()
        save(bl, dump)


def run_tcp(bl, tcp_port, dump):
    srv = socket.create_server(("127.0.0.1", tcp_port))
    print(f"[sim] bootloader hazır: socket://localhost:{tcp_port}")
    try:
        while True:
            conn, _ = srv.accept()
            print("[sim] bağlantı geldi (reset)")
            bl.reset()
            with conn:
                while data := conn.recv(4096):
                    reply = bl.feed(data)
                    if reply:
                        conn.sendall(reply)
    except KeyboardInterrupt:
        print("\n[sim] kapatılıyor")
    finally:
        srv.close()
        save(bl, dump)


def save(bl, path):
    if path:
        with open(path, "wb") as f:
            f.write(bl.flash)
        print(f"[sim] flash içeriği kaydedildi: {path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tcp", type=int, help="USB yerine TCP portu kullan (test için)")
    ap.add_argument("--dump", default="flash.bin", help="çıkışta flash'ı bu dosyaya yaz ('' = yazma)")
    args = ap.parse_args()

    # SIGTERM / SIGINT -> düzgün kapan (flash dökümü yazılsın)
    def _stop(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    bl = RomBootloader()
    if args.tcp:
        run_tcp(bl, args.tcp, args.dump)
    else:
        run_usbip(bl, args.dump)
