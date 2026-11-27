"""
Linux'ta gerçek gibi görünen sanal USB seri port (/dev/ttyACM*).
"""

# ----- IMPORTS ----- #
import errno
import os
import queue
import socket
import struct
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
# ----- ./IMPORTS ----- #


# ----- VARIABLES -----#
VHCI = Path("/sys/devices/platform/vhci_hcd.0")

# USB/IP komutları
CMD_SUBMIT, CMD_UNLINK, RET_SUBMIT, RET_UNLINK = 1, 2, 3, 4
DIR_OUT, DIR_IN = 0, 1

EP_INT  = 1  # kesme (interrupt) IN uç noktası
EP_BULK = 2  # seri veri uç noktası (IN ve OUT)

STALL   = -errno.EPIPE  # "bu isteği desteklemiyorum" yanıtı
# ----- ./VARIABLES ----- #


# ----- USB Identifiers  ----- #
# (aygıt kendini çekirdeğe bunlarla tanıtır)
DEVICE_DESC = struct.pack(
    "<BBHBBBBHHHBBBB",
    18, 1,       # uzunluk, tip: aygıt
    0x0200,      # USB 2.0
    0x02, 0, 0,  # sınıf: CDC
    64,          # kontrol paketi boyutu
    0x303A,      # VID (Espressif)
    0x1001,      # PID
    0x0100,      # aygıt sürümü
    1, 2, 3,     # üretici / ürün / seri no metin indeksleri
    1,           # konfigürasyon sayısı
)

_config_body = (
    bytes([9, 4, 0, 0, 1, 0x02, 0x02, 0x00, 0])    # Arayüz 0: CDC ACM, 1 uç nokta
    + bytes([5, 0x24, 0x00, 0x10, 0x01])           # CDC Header (v1.10)
    + bytes([5, 0x24, 0x01, 0x00, 1])              # CDC Call Management
    + bytes([4, 0x24, 0x02, 0x02])                 # CDC ACM
    + bytes([5, 0x24, 0x06, 0, 1])                 # CDC Union (0: kontrol, 1: veri)
    + bytes([7, 5, 0x80 | EP_INT, 0x03, 8, 0, 16])  # EP1 IN, interrupt, 8 bayt
    + bytes([9, 4, 1, 0, 2, 0x0A, 0x00, 0x00, 0])  # Arayüz 1: CDC Veri, 2 uç nokta
    + bytes([7, 5, EP_BULK, 0x02, 64, 0, 0])       # EP2 OUT, bulk, 64 bayt
    + bytes([7, 5, 0x80 | EP_BULK, 0x02, 64, 0, 0])  # EP2 IN, bulk, 64 bayt
)
CONFIG_DESC = bytes([9, 2, 9 + len(_config_body), 0, 2, 1, 0, 0x80, 50]) + _config_body


def string_desc(text):
    data = text.encode("utf-16-le")
    return bytes([len(data) + 2, 3]) + data
# ----- ./USB Identifiers ----- #


# ----- Utility Functions ----- #
def wait_for(func, timeout, error):
    """`func()` doğru bir değer döndürene kadar bekler ve o değeri döndürür."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = func()
        if result:
            return result
        time.sleep(0.05)
    raise TimeoutError(error)


def load_vhci():
    if not (VHCI / "attach").exists():
        try:
            subprocess.run(["modprobe", "vhci-hcd"], check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise RuntimeError(
                "`vhci-hcd` çekirdek modülü yüklenemedi. `sudo modprobe vhci-hcd` komutunu deneyin."
            ) from exc
    wait_for(lambda: (VHCI / "attach").exists(), 2.0, f"{VHCI} sysfs arayüzü bulunamadı.")


def find_free_rhport():
    # status satırları: "hs  0000 004 ..." -> hız, port no, durum (4 = boş)
    for line in (VHCI / "status").read_text().splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "hs" and parts[2].isdigit() and int(parts[2]) == 4:
            return int(parts[1])
    raise RuntimeError("vhci_hcd üzerinde boş sanal USB portu bulunamadı.")


def recv_exact(sock, size):
    """Soketten tam `size` bayt okur; bağlantı kapanırsa None döndürür."""
    buf = bytearray()
    while len(buf) < size:
        try:
            chunk = sock.recv(size - len(buf))
        except OSError:
            return None
        if not chunk:
            return None
        buf.extend(chunk)
    return bytes(buf)


class UsbipPort:
    def __init__(self):
        self.name = ""  # Genelikle oluşan port: /dev/ttyACM0
        self.serial = f"DENEYAPSIM-{os.getpid()}"
        self.strings = {
            0: bytes([4, 3, 0x09, 0x04]),  # dil: İngilizce
            1: string_desc("Deneyap"),
            2: string_desc("Deneyap Kart Simulator"),
            3: string_desc(self.serial),
        }
        self.configuration = 0
        self.line_coding = struct.pack("<IBBB", 115200, 0, 0, 8)  # 115200 8N1
        self.dtr = self.rts = False
        self.line_events = queue.Queue()  # (dtr, rts) değişimleri, sırasıyla

        self.rhport = None   # bağlandığımız sanal USB portu
        self.sock   = None   # çekirdekle konuştuğumuz soket
        self.thread = None
        self.lock   = threading.RLock()

        self.rx = queue.Queue()     # IDE -> kart verisi
        self.tx = bytearray()       # kart -> IDE verisi (gönderilmeyi bekleyen)
        self.pending_in = deque()   # çekirdeğin veri bekleyen istekleri: (seqnum, maks. uzunluk)
        self.pending_int = []       # bekletilen interrupt istekleri (seqnum)


    # ----- Public Interface ----- #
    def open(self):
        load_vhci()
        rhport = find_free_rhport()

        # Bir TCP soket çifti: bir ucu bizde, diğer ucunu çekirdeğe veriyoruz.
        listener = socket.create_server(("127.0.0.1", 0))
        kernel_sock = socket.create_connection(listener.getsockname())
        self.sock, _ = listener.accept()
        listener.close()
        for s in (kernel_sock, self.sock):
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

        try:
            devid = (1 << 16) | 1
            full_speed = 2
            (VHCI / "attach").write_text(f"{rhport} {kernel_sock.fileno()} {devid} {full_speed}")
        except PermissionError as exc:
            self.close()
            raise PermissionError(
                "vhci_hcd bağlama yetkisi yok. `sudo python3 -m port.port_logger` ile çalıştırın."
            ) from exc
        finally:
            kernel_sock.close()
        self.rhport = rhport

        try:
            self.name = wait_for(
                self._find_tty, 5.0,
                "Sanal USB aygıtı bağlandı ancak `/dev/ttyACM*` oluşmadı (dmesg çıktısını kontrol edin).",
            )
            os.chmod(self.name, 0o666)
        except Exception:
            self.close()
            raise

    def read(self, timeout=0.1):
        """IDE'den gelen veriyi döndürür (yoksa b"")."""
        try:
            buf = bytearray(self.rx.get(timeout=timeout))
        except queue.Empty:
            return b""
        while len(buf) < 4096 and not self.rx.empty():
            buf.extend(self.rx.get_nowait())
        return bytes(buf)

    def write(self, data):
        """IDE'ye veri gönderir."""
        with self.lock:
            self.tx.extend(data)
            self._flush()

    def clear_tx(self):
        """Henüz gönderilmemiş TX tamponunu temizler (mod geçişinde eski çıktıları atar)."""
        with self.lock:
            self.tx.clear()

    def close(self):
        if self.rhport is not None:
            try:
                (VHCI / "detach").write_text(str(self.rhport))
            except OSError:
                pass
            self.rhport = None

        with self.lock:
            sock, self.sock = self.sock, None
        if sock:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()

        if self.thread:
            self.thread.join(timeout=2.0)
            self.thread = None

        with self.lock:
            self.pending_in.clear()
            self.pending_int.clear()
            self.tx.clear()


    # ----- USB/IP Protocol ----- #
    # (arka plan iş parçacığında çalışır) 
    def _find_tty(self):
        for serial_file in VHCI.glob("usb*/*/serial"):
            try:
                if serial_file.read_text().strip() != self.serial:
                    continue
            except OSError:
                continue
            for tty in serial_file.parent.glob("*/tty/ttyACM*"):
                if os.path.exists(f"/dev/{tty.name}"):
                    return f"/dev/{tty.name}"
        return None

    def _loop(self):
        sock = self.sock
        while True:
            header = recv_exact(sock, 48)
            if header is None:
                break
            command, seqnum, _devid, direction, ep = struct.unpack_from("!5I", header)

            if command == CMD_SUBMIT:
                (buf_len,) = struct.unpack_from("!i", header, 24)
                setup = header[40:48]
                data = b""
                if direction == DIR_OUT and buf_len > 0:
                    data = recv_exact(sock, buf_len)
                    if data is None:
                        break
                self._submit(seqnum, direction, ep, buf_len, setup, data)

            elif command == CMD_UNLINK:
                (target,) = struct.unpack_from("!I", header, 20)
                self._unlink(seqnum, target)

    def _submit(self, seqnum, direction, ep, buf_len, setup, data):
        if ep == 0:
            self._control(seqnum, direction, buf_len, setup, data)
        elif ep == EP_BULK and direction == DIR_OUT:  # IDE veri gönderdi
            if data:
                self.rx.put(data)
            self._reply(seqnum, 0, len(data))
        elif ep == EP_BULK and direction == DIR_IN:  # IDE veri bekliyor
            with self.lock:
                self.pending_in.append((seqnum, max(1, buf_len)))
                self._flush()
        elif ep == EP_INT and direction == DIR_IN:
            # Yanıt vermeden bekletilir; port kapanınca çekirdek UNLINK ile iptal eder.
            with self.lock:
                self.pending_int.append(seqnum)
        else:
            self._reply(seqnum, STALL)

    def _control(self, seqnum, direction, buf_len, setup, data):
        req_type, req, value, _index, length = struct.unpack("<BBHHH", setup)
        kind = req_type & 0x60
        reply = b""  # None = desteklenmeyen istek

        if kind == 0x00:  # standart USB istekleri
            if req == 0x06:  # GET_DESCRIPTOR
                reply = self._descriptor(value)
            elif req == 0x00:  # GET_STATUS
                reply = b"\x00\x00"
            elif req == 0x08:  # GET_CONFIGURATION
                reply = bytes([self.configuration])
            elif req == 0x09:  # SET_CONFIGURATION
                self.configuration = value & 0xFF
            elif req == 0x0A:  # GET_INTERFACE
                reply = b"\x00"
            elif req not in (0x01, 0x03, 0x05, 0x0B):  # CLEAR/SET_FEATURE, SET_ADDRESS, SET_INTERFACE
                reply = None
        elif kind == 0x20:  # CDC (seri port) istekleri
            if req == 0x20:  # SET_LINE_CODING (baud hızı vb.)
                if len(data) >= 7:
                    self.line_coding = data[:7]
            elif req == 0x21:  # GET_LINE_CODING
                reply = self.line_coding
            elif req == 0x22:  # SET_CONTROL_LINE_STATE
                self.dtr = bool(value & 0x01)
                self.rts = bool(value & 0x02)
                self.line_events.put((self.dtr, self.rts))
            elif req != 0x23:  # SEND_BREAK dışındakiler desteklenmiyor
                reply = None
        else:
            reply = None

        if reply is None:
            self._reply(seqnum, STALL)
        elif direction == DIR_IN:
            reply = reply[:min(length, buf_len)]
            self._reply(seqnum, 0, len(reply), reply)
        else:
            self._reply(seqnum, 0, len(data))

    def _descriptor(self, value):
        desc_type, index = value >> 8, value & 0xFF
        if desc_type == 1:
            return DEVICE_DESC
        if desc_type == 2:
            return CONFIG_DESC
        if desc_type == 3:
            return self.strings.get(index)
        return None

    def _unlink(self, seqnum, target):
        """Çekirdek bekleyen bir isteği iptal ediyor."""
        with self.lock:
            before = len(self.pending_in) + len(self.pending_int)
            self.pending_in = deque(u for u in self.pending_in if u[0] != target)
            self.pending_int = [s for s in self.pending_int if s != target]
            found = len(self.pending_in) + len(self.pending_int) < before
            status = -errno.ECONNRESET if found else 0
            self._send(struct.pack("!5Ii24x", RET_UNLINK, seqnum, 0, 0, 0, status))

    def _flush(self):
        """Bekleyen veriyi, çekirdeğin bekleyen IN isteklerine yanıt olarak gönderir."""
        with self.lock:
            while self.tx and self.pending_in:
                seqnum, max_len = self.pending_in.popleft()
                chunk = bytes(self.tx[:max_len])
                del self.tx[:len(chunk)]
                self._reply(seqnum, 0, len(chunk), chunk)

    def _reply(self, seqnum, status, length=0, data=b""):
        header = struct.pack("!5I5i8x", RET_SUBMIT, seqnum, 0, 0, 0, status, length, 0, -1, 0)
        self._send(header + data)

    def _send(self, packet):
        with self.lock:
            if self.sock:
                try:
                    self.sock.sendall(packet)
                except OSError:
                    pass
