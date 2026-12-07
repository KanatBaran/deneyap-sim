"""
Kartın üst düzey davranışı: ROM download modu <-> flash'tan çalıştırma (QEMU).

    IDE (port) ──► Simulator ──► download modu : RomBootloader (flash yazar)
                             └─► run modu      : QEMU UART'ı (Serial Monitor)
"""

# ----- IMPORTS ----- #
from qemu.reset import DOWNLOAD, RUN, ResetDecoder
# ----- ./IMPORTS ----- #

IDLE = "idle"  # çalıştırılacak kod yok


class Simulator:
    def __init__(self, bootloader, qemu, port=None, on_mode=None, log=print):
        self.bl = bootloader
        self.qemu = qemu        # QemuProcess
        self.port = port        # UsbipPort (None -> USB'siz yerel mod)
        self.on_mode = on_mode  # opsiyonel: callback(mode) mod değiştiğinde
        self.log = log
        self.decoder = ResetDecoder()
        self.mode = None

    def start(self):
        """Kart ilk güç verildiğinde flash'ta kod varsa onu çalıştırır."""
        self.reset()

    def reset(self):
        """RESET butonu: flash'taki programı baştan çalıştırır."""
        self._enter(RUN)

    def load_flash(self, path):
        """Flash'ı dosyadan yükler ve programı baştan çalıştırır."""
        self.qemu.stop()  # çalışan QEMU'nun flash'ı yeni içeriği ezmesin
        try:
            self.bl.load(path)
        finally:
            self.reset()

    def poll(self):
        """Porttan gelen DTR/RTS değişimlerini ve veriyi işler (en fazla ~50 ms bekler)."""
        while not self.port.line_events.empty():
            mode = self.decoder.feed(*self.port.line_events.get_nowait())
            if mode:
                self.log(f"[sim] reset -> {'ROM download' if mode == DOWNLOAD else 'normal boot'}")
                self._enter(mode)

        data = self.port.read(timeout=0.05)
        if not data:
            return
        if self.mode == DOWNLOAD:
            reply = self.bl.feed(data)
            if reply:
                self.port.write(reply)
        elif self.mode == RUN:
            self.qemu.write(data)

    def shutdown(self):
        self._sync_flash(self.qemu.stop())
        self._set_mode(IDLE)

    # ----- İç ----- #
    def _enter(self, mode):
        self._sync_flash(self.qemu.stop())
        if self.port:
            self.port.clear_tx()  # önceki moddan kalan çıktıları at
        if mode == DOWNLOAD:
            self.bl.reset()
        elif self.bl.flash.count(0xFF) == len(self.bl.flash):
            self.log("[sim] flash boş: çalıştırılacak program yok (önce IDE'den yükleyin)")
            mode = IDLE
        else:
            try:
                self.qemu.start(bytes(self.bl.flash))
            except FileNotFoundError as exc:
                self.log(f"[sim] {exc}")
                mode = IDLE
        self._set_mode(mode)

    def _set_mode(self, mode):
        if mode != self.mode:
            self.mode = mode
            if self.on_mode:
                self.on_mode(mode)

    def _sync_flash(self, flash):
        if flash and len(flash) == len(self.bl.flash):
            self.bl.flash[:] = flash
