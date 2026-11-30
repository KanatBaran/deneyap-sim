"""QEMU esp32s3.gpio chardev soketi üzerinden çift yönlü GPIO köprüsü."""

# ----- IMPORTS ----- #
import socket
import threading
import time
# ----- ./IMPORTS ----- #

GPIO_COUNT = 49


class GpioBridge:
    """
    QEMU'daki esp32s3.gpio cihazıyla Unix soketi üzerinden konuşur.

    Protokol (satır tabanlı):
        QEMU -> Python : GPIO <pin> <0|1> <OUT|IN>
                         STATE <out_hex> <enable_hex> <in_hex>
        Python -> QEMU : IN <pin> <0|1|Z>
                         DUMP
    """

    def __init__(self, on_pin_change=None, on_state=None, log=print):
        self.on_pin_change = on_pin_change  # callback(pin: int, level: int, is_output: bool)
        self.on_state = on_state            # callback(out_mask: int, enable_mask: int, in_mask: int)
        self.log = log

        self.out_mask = 0
        self.enable_mask = 0
        self.in_mask = 0

        self._sock = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._connected = threading.Event()

    @property
    def connected(self):
        return self._connected.is_set()

    def connect(self, sock_path, timeout=5.0):
        """Arka planda QEMU GPIO soketine bağlanır ve olayları dinlemeye başlar."""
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

    # ----- Pin kontrolü (Python -> QEMU) ----- #
    def set_input(self, pin, level):
        """
        Harici pin seviyesi uygular.
            level = 0    -> pini LOW (GND) çeker (örn. aktif-düşük buton basılı)
            level = 1    -> pini HIGH (3.3V) çeker
            level = None -> pini serbest bırakır (High-Z; dahili pull-up/down devreye girer)
        """
        if not (0 <= pin < GPIO_COUNT):
            raise ValueError(f"Geçersiz GPIO pini: {pin}")
        val = "Z" if level is None else ("1" if level else "0")
        self._send(f"IN {pin} {val}\n")

    def press_button(self, pin=0):
        """Aktif-düşük butona basar (GPKEY varsayılan GPIO0)."""
        self.set_input(pin, 0)

    def release_button(self, pin=0):
        """Butonu bırakır (High-Z; INPUT_PULLUP ile HIGH'a döner)."""
        self.set_input(pin, None)

    def dump(self):
        """QEMU'dan anlık tüm pin maskelerini ister."""
        self._send("DUMP\n")

    def get_pin(self, pin):
        """Son bilinen (level, is_output) durumunu döndürür."""
        bit = 1 << pin
        return (1 if (self.in_mask & bit) else 0, bool(self.enable_mask & bit))

    # ----- İç ----- #
    def _send(self, text):
        with self._lock:
            sock = self._sock
            if not sock:
                return False
            try:
                sock.sendall(text.encode("ascii"))
                return True
            except OSError:
                return False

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
                    self.log(f"[gpio] sokete bağlanılamadı: {sock_path}")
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
        if parts[0] == "GPIO" and len(parts) == 4:
            try:
                pin = int(parts[1])
                level = int(parts[2])
            except ValueError:
                return
            is_out = parts[3] == "OUT"
            bit = 1 << pin
            if level:
                self.in_mask |= bit
                if is_out:
                    self.out_mask |= bit
            else:
                self.in_mask &= ~bit
                if is_out:
                    self.out_mask &= ~bit
            if is_out:
                self.enable_mask |= bit
            else:
                self.enable_mask &= ~bit
            if self.on_pin_change:
                self.on_pin_change(pin, level, is_out)
        elif parts[0] == "STATE" and len(parts) == 4:
            try:
                self.out_mask = int(parts[1], 16)
                self.enable_mask = int(parts[2], 16)
                self.in_mask = int(parts[3], 16)
            except ValueError:
                return
            if self.on_state:
                self.on_state(self.out_mask, self.enable_mask, self.in_mask)
