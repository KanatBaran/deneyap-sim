"""
QEMU esp32s3.gpio / esp32s3.rmt chardev soketleri üzerinden donanım köprüleri.

Her iki cihaz da QEMU tarafında `server=on` Unix soketi açar ve satır tabanlı konuşur:

    GPIO  QEMU -> Python : GPIO <pin> <0|1> <OUT|IN>
                           STATE <out_hex> <enable_hex> <in_hex>   (bağlanınca / DUMP ile)
          Python -> QEMU : IN <pin> <0|1|Z>
                           DUMP
    RMT   QEMU -> Python : RGB <ch> <pin> <r> <g> <b>              (WS2812 / NeoPixel)
          Python -> QEMU : DUMP
"""

# ----- IMPORTS ----- #
import socket
import threading
import time
# ----- ./IMPORTS ----- #

GPIO_COUNT = 49


class LineSocketClient:
    """QEMU chardev soketine arka planda bağlanır; gelen her satırı `handle_line()` ile işler."""

    name = "chardev"

    def __init__(self, log=print):
        self.log = log
        self._sock = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None

    def connect(self, sock_path, timeout=5.0):
        self.close()
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, args=(sock_path, timeout), daemon=True)
        self._thread.start()

    def close(self):
        self._stop.set()
        with self._lock:
            sock, self._sock = self._sock, None
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None

    def send(self, line):
        with self._lock:
            if self._sock:
                try:
                    self._sock.sendall(f"{line}\n".encode("ascii"))
                except OSError:
                    pass

    def handle_line(self, parts):
        raise NotImplementedError

    def on_connected(self):
        pass

    # ----- İç ----- #
    def _open(self, sock_path, timeout):
        """QEMU soketi oluşturana kadar bağlanmayı dener."""
        deadline = time.monotonic() + timeout
        while not self._stop.is_set():
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                sock.connect(sock_path)
                return sock
            except OSError:
                sock.close()
                if time.monotonic() >= deadline:
                    self.log(f"[{self.name}] sokete bağlanılamadı: {sock_path}")
                    return None
                time.sleep(0.05)
        return None

    def _run(self, sock_path, timeout):
        sock = self._open(sock_path, timeout)
        if sock is None:
            return
        with self._lock:
            if self._stop.is_set():  # bağlanırken close() çağrıldı
                sock.close()
                return
            self._sock = sock
        self.on_connected()
        try:
            with sock.makefile("rb") as lines:
                for raw in lines:
                    parts = raw.decode("ascii", errors="replace").split()
                    try:
                        if parts:
                            self.handle_line(parts)
                    except (ValueError, IndexError):
                        pass  # bozuk satırı yut
        except OSError:
            pass
        finally:
            with self._lock:
                if self._sock is sock:
                    self._sock = None
            sock.close()


class GpioBridge(LineSocketClient):
    name = "gpio"

    def __init__(self, on_pin_change=None, on_state=None, log=print):
        super().__init__(log)
        self.on_pin_change = on_pin_change  # callback(pin, level, is_output)
        self.on_state = on_state            # callback(out_mask, enable_mask, in_mask)
        # Deneyap Kart v2 Type-C PCB'sinde GPKEY (GPIO0) harici pull-up direncine sahiptir;
        # basılı değilken pinMode(GPKEY, INPUT) ile de HIGH okunur.
        self._inputs = {0: 1}

    @staticmethod
    def _fmt_in(pin, level):
        return f"IN {pin} {'Z' if level is None else int(bool(level))}"

    def on_connected(self):
        with self._lock:
            if not self._sock or not self._inputs:
                return
            payload = "".join(f"{self._fmt_in(p, lvl)}\n" for p, lvl in self._inputs.items()) + "DUMP\n"
            try:
                self._sock.sendall(payload.encode("ascii"))
            except OSError:
                pass

    def set_input(self, pin, level):
        """Harici pin seviyesi: 0 = LOW, 1 = HIGH, None = serbest (High-Z, pull-up/down)."""
        if not 0 <= pin < GPIO_COUNT:
            raise ValueError(f"Geçersiz GPIO pini: {pin}")
        line = self._fmt_in(pin, level)
        with self._lock:
            if level is None:
                self._inputs.pop(pin, None)
            else:
                self._inputs[pin] = int(bool(level))
            if self._sock:
                try:
                    self._sock.sendall(f"{line}\n".encode("ascii"))
                except OSError:
                    pass

    def handle_line(self, parts):
        if parts[0] == "GPIO" and len(parts) == 4 and self.on_pin_change:
            self.on_pin_change(int(parts[1]), int(parts[2]), parts[3] == "OUT")
        elif parts[0] == "STATE" and len(parts) == 4 and self.on_state:
            self.on_state(*(int(x, 16) for x in parts[1:]))


class RmtBridge(LineSocketClient):
    name = "rmt"

    def __init__(self, on_rgb=None, log=print):
        super().__init__(log)
        self.on_rgb = on_rgb  # callback(pin, r, g, b)

    def handle_line(self, parts):
        if parts[0] == "RGB" and len(parts) == 6 and self.on_rgb:
            _ch, pin, r, g, b = map(int, parts[1:])
            self.on_rgb(pin, r, g, b)
