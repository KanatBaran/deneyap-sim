"""
ESP32-S3 ROM bootloader taklidi (esptool'un konuştuğu "download mode").

Taşıma katmanından bağımsızdır:
    bl = RomBootloader()
    cevap = bl.feed(gelen_baytlar)   # IDE'ye geri gönderilecek baytlar
    bl.reset()                       # DTR/RTS ile kart resetlendiğinde
"""

# ----- IMPORTS ----- #
import hashlib
import struct
import zlib

from bootloader.slip import SlipDecoder, slip_encode
# ----- ./IMPORTS ----- #


# ----- VARIABLES ----- #
# Komut kodları (esptool/loader.py -> ESP_CMDS)
FLASH_BEGIN, FLASH_DATA, FLASH_END = 0x02, 0x03, 0x04
MEM_BEGIN, MEM_END, MEM_DATA = 0x05, 0x06, 0x07
SYNC, WRITE_REG, READ_REG = 0x08, 0x09, 0x0A
SPI_SET_PARAMS, SPI_ATTACH, CHANGE_BAUDRATE = 0x0B, 0x0D, 0x0F
FLASH_DEFL_BEGIN, FLASH_DEFL_DATA, FLASH_DEFL_END = 0x10, 0x11, 0x12
SPI_FLASH_MD5, GET_SECURITY_INFO = 0x13, 0x14
ERASE_FLASH, ERASE_REGION = 0xD0, 0xD1  # yalnızca stub

CMD_NAMES = {v: k for k, v in globals().items() if k.isupper() and isinstance(v, int)}

# Hata kodları (ROM)
ERR_INVALID_MSG = 0x05

# Çip kimliği
CHIP_ID_ESP32S3 = 9
FLASH_SIZE = 8 * 1024 * 1024
FLASH_JEDEC_ID = 0x1740EF  # Winbond, 8MB (bayt sırası: üretici, tip, boyut)

# SPI1 (flash denetleyicisi) yazmaçları
SPI_BASE = 0x60002000
SPI_CMD_REG = SPI_BASE + 0x00
SPI_USR2_REG = SPI_BASE + 0x20
SPI_W0_REG = SPI_BASE + 0x58
SPI_CMD_USR = 1 << 18

# Okunduğunda anlamlı değer dönmesi gereken yazmaçlar (gerisi 0)
DEFAULT_REGS = {
    0x60007044: 0x5678ABCD,  # MAC (alt 32 bit)
    0x60007048: 0x00001234,  # MAC (üst 16 bit) -> 12:34:56:78:ab:cd
}
# ----- ./VARIABLES ----- #


class RomBootloader:
    def __init__(self, log=print):
        self.log = log
        self.flash = bytearray(b"\xFF" * FLASH_SIZE)
        self.reset()

    # ----- Dış arayüz ----- #
    def reset(self):
        """Kart yeniden başladı: ROM moduna dön (stub RAM'den silinir)."""
        self.slip = SlipDecoder()
        self.stub = False
        self.regs = dict(DEFAULT_REGS)
        self.flash_offset = 0
        self.flash_block_size = 0
        self.write_ptr = 0
        self.inflater = None

    def load(self, path):
        """Flash içeriğini dosyadan yükler; kısa dosyalar 0xFF ile tamamlanır."""
        with open(path, "rb") as f:
            data = f.read(FLASH_SIZE + 1)
        if len(data) > FLASH_SIZE:
            raise ValueError(f"flash dosyası çok büyük (> {FLASH_SIZE} bayt): {path}")
        self.flash[:] = data + b"\xFF" * (FLASH_SIZE - len(data))

    def save(self, path):
        with open(path, "wb") as f:
            f.write(self.flash)

    def feed(self, data):
        out = bytearray()
        for packet in self.slip.feed(data):
            out += self._handle(packet)
        return bytes(out)

    # ----- Paket işleme ----- #
    def _handle(self, packet):
        if len(packet) < 8 or packet[0] != 0x00:
            return b""
        _, op, size, _chk = struct.unpack_from("<BBHI", packet)
        body = packet[8:8 + size]
        handler = getattr(self, f"_cmd_{CMD_NAMES.get(op, '').lower()}", None)

        if handler is None:
            self.log(f"[bl] desteklenmeyen komut 0x{op:02X}")
            return self._reply(op, error=ERR_INVALID_MSG)

        result = handler(body)
        if isinstance(result, bytes):  # handler kendi çerçevesini üretti
            return result
        val, extra = result if result else (0, b"")
        return self._reply(op, val, extra)

    def _reply(self, op, val=0, extra=b"", error=0):
        # ROM 4 durum baytı, stub 2 durum baytı gönderir
        status = bytes([1, error]) if error else b"\x00\x00"
        if not self.stub:
            status += b"\x00\x00"
        data = extra + status
        return slip_encode(struct.pack("<BBHI", 0x01, op, len(data), val) + data)

    # ----- Komutlar ----- #
    def _cmd_sync(self, body):
        # ROM, SYNC'e 8 kez cevap verir. Sıfır olmayan val = "ben ROM'um"
        val = 0 if self.stub else 0x20120707
        self.log(f"[bl] SYNC ({'stub' if self.stub else 'ROM'})")
        return self._reply(SYNC, val) * 8

    def _cmd_read_reg(self, body):
        (addr,) = struct.unpack_from("<I", body)
        return self._read_reg(addr), b""

    def _cmd_write_reg(self, body):
        for i in range(0, len(body) - 15, 16):
            addr, value, mask, _delay = struct.unpack_from("<IIII", body, i)
            old = self.regs.get(addr, 0)
            self._write_reg(addr, (old & ~mask) | (value & mask))

    def _cmd_get_security_info(self, body):
        # flags(4) + flash_crypt_cnt(1) + key_purposes(7) + chip_id(4) + api_version(4)
        info = struct.pack("<IB7BII", 0, 0, *([0] * 7), CHIP_ID_ESP32S3, 0)
        return 0, info

    def _cmd_spi_attach(self, body):
        pass

    def _cmd_spi_set_params(self, body):
        pass

    def _cmd_change_baudrate(self, body):
        baud = struct.unpack_from("<I", body)[0]
        self.log(f"[bl] baud -> {baud} (sanal portta etkisiz)")

    # RAM'e yükleme (esptool burada "stub flasher" programını gönderir)
    def _cmd_mem_begin(self, body):
        size, _blocks, _bsize, addr = struct.unpack_from("<IIII", body)
        self.log(f"[bl] MEM_BEGIN 0x{addr:08X} ({size} bayt)")

    def _cmd_mem_data(self, body):
        pass  # RAM içeriğini saklamıyoruz

    def _cmd_mem_end(self, body):
        no_exec, entry = struct.unpack_from("<II", body)
        resp = self._reply(MEM_END)
        if no_exec:
            return resp
        # Stub'ı "çalıştırıyoruz": artık stub gibi davran, selamını gönder
        self.log(f"[bl] stub başlatıldı (giriş 0x{entry:08X})")
        self.stub = True
        return resp + slip_encode(b"OHAI")

    # Flash yazma (ham)
    def _cmd_flash_begin(self, body):
        erase, _blocks, bsize, offset = struct.unpack_from("<IIII", body)
        self._begin_write(offset, erase, bsize, "FLASH_BEGIN")

    def _cmd_flash_data(self, body):
        size, seq = struct.unpack_from("<II", body)
        self._write_flash(self.flash_offset + seq * self.flash_block_size, body[16:16 + size])

    def _cmd_flash_end(self, body):
        self.log("[bl] FLASH_END")

    # Flash yazma (zlib sıkıştırılmış, IDE'nin varsayılanı: -z)
    def _cmd_flash_defl_begin(self, body):
        size, _blocks, bsize, offset = struct.unpack_from("<IIII", body)
        self._begin_write(offset, size, bsize, "FLASH_DEFL_BEGIN")
        self.inflater = zlib.decompressobj()

    def _cmd_flash_defl_data(self, body):
        size, seq = struct.unpack_from("<II", body)
        chunk = self.inflater.decompress(body[16:16 + size])
        self._write_flash(self.write_ptr, chunk)
        self.write_ptr += len(chunk)

    def _cmd_flash_defl_end(self, body):
        self.log(f"[bl] FLASH_DEFL_END ({self.write_ptr - self.flash_offset} bayt yazıldı)")

    def _cmd_spi_flash_md5(self, body):
        addr, size = struct.unpack_from("<II", body)
        digest = hashlib.md5(self.flash[addr:addr + size])
        self.log(f"[bl] MD5 0x{addr:X}+{size} = {digest.hexdigest()}")
        # ROM onaltılık metin, stub ham 16 bayt döner
        return 0, digest.digest() if self.stub else digest.hexdigest().encode()

    def _cmd_erase_flash(self, body):
        self.flash[:] = b"\xFF" * FLASH_SIZE
        self.log("[bl] tüm flash silindi")

    def _cmd_erase_region(self, body):
        offset, size = struct.unpack_from("<II", body)
        self._erase(offset, size)

    # ----- Yardımcılar ----- #
    def _read_reg(self, addr):
        if addr == SPI_CMD_REG:
            return 0  # SPI işlemi anında "bitti"
        return self.regs.get(addr, 0)

    def _write_reg(self, addr, value):
        self.regs[addr] = value
        # esptool flash kimliğini SPI yazmaçlarıyla sorar (RDID = 0x9F)
        if addr == SPI_CMD_REG and value & SPI_CMD_USR:
            if self.regs.get(SPI_USR2_REG, 0) & 0xFF == 0x9F:
                self.regs[SPI_W0_REG] = FLASH_JEDEC_ID

    def _begin_write(self, offset, size, bsize, name):
        self.log(f"[bl] {name} 0x{offset:X} ({size} bayt)")
        self.flash_offset = self.write_ptr = offset
        self.flash_block_size = bsize
        self._erase(offset, size)

    def _erase(self, offset, size):
        end = min(FLASH_SIZE, (offset + size + 0xFFF) & ~0xFFF)  # 4KB sektörler
        self.flash[offset:end] = b"\xFF" * (end - offset)

    def _write_flash(self, addr, data):
        end = min(FLASH_SIZE, addr + len(data))
        self.flash[addr:end] = data[:end - addr]
