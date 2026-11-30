"""QEMU esp32s3.rmt chardev soketi üzerinden RGB LED (WS2812 / NeoPixel) köprüsü."""

# ----- IMPORTS ----- #
import socket
import threading
import time
# ----- ./IMPORTS ----- #


class RmtBridge:
    """
    QEMU'daki esp32s3.rmt cihazıyla Unix soketi üzerinden konuşur.

    Protokol (satır tabanlı):
        QEMU -> Python : RGB <ch> <pin> <r> <g> <b>
        Python -> QEMU : DUMP
    """

    def __init__(self, on_rgb=None, log=print):
        self.on_rgb = on_rgb  # callback(pin: int, r: int, g: int, b: int, ch: int)
        self.log = log

        self.rgb = (0, 0, 0)       # Son bilinen dahili RGB LED rengi
        self.channels = {}         # ch -> (pin, r, g, b)

        self._sock = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._connected = threading.Event()

    @property
    def connected(self):
        return self._connected.is_set()

    def connect(self, sock_path, timeout=5.0):
        """Arka planda QEMU RMT soketine bağlanır ve RGB olaylarını dinler."""
        self.close()
        self._stop.clear()
        self._connected.clear()
        self._thread = threading.Thread(
            target=self._run, args=(sock_path, timeout), daemon=True
        )
        self._thread.start()

    def wait_connected(self, timeout=5.0):
        return self._connected.wait(timeout=timeout)

    def close(self):
        self._stop.set()
        self._connected.clear()
        with self._lock:
            sock, self._sock = self._sock, None
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None

    def dump(self):
        """QEMU'dan son bilinen RGB LED durumunu ister."""
        with self._lock:
            sock = self._sock
            if not sock:
                return False
            try:
                sock.sendall(b"DUMP\n")
                return True
            except OSError:
                return False

    # ----- İç ----- #
    def _run(self, sock_path, timeout):
        deadline = time.monotonic() + timeout
        sock = None
        while not self._stop.is_set():
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                s.connect(sock_path)
                sock = s
                break
            except OSError:
                s.close()
                if time.monotonic() >= deadline:
                    self.log(f"[rmt] sokete bağlanılamadı: {sock_path}")
                    return
                time.sleep(0.05)

        if not sock or self._stop.is_set():
            if sock:
                sock.close()
            return

        with self._lock:
            self._sock = sock
        self._connected.set()

        buf = b""
        try:
            while not self._stop.is_set():
                chunk = sock.recv(1024)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    raw, buf = buf.split(b"\n", 1)
                    self._handle_line(raw.decode("ascii", errors="replace").strip())
        except OSError:
            pass
        finally:
            self._connected.clear()
            with self._lock:
                if self._sock is sock:
                    self._sock = None
            try:
                sock.close()
            except OSError:
                pass

    def _handle_line(self, line):
        if not line:
            return
        parts = line.split()
        if parts[0] == "RGB" and len(parts) == 6:
            try:
                ch = int(parts[1])
                pin = int(parts[2])
                r = int(parts[3])
                g = int(parts[4])
                b = int(parts[5])
            except ValueError:
                return
            self.rgb = (r, g, b)
            self.channels[ch] = (pin, r, g, b)
            if self.on_rgb:
                self.on_rgb(pin, r, g, b, ch)
