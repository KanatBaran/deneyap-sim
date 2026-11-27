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
    def __init__(self, bootloader, qemu, port_write, port_clear=None, log=print):
        self.bl = bootloader
        self.qemu = qemu              # QemuProcess (start/stop/write)
        self.port_write = port_write  # kart -> IDE
        self.port_clear = port_clear  # opsiyonel: mod geçişinde TX tamponunu temizle
        self.log = log
        self.decoder = ResetDecoder()
        self.mode = IDLE

    def start(self):
        """Kart ilk güç verildiğinde flash'ta kod varsa onu çalıştırır."""
        self._enter(RUN)

    def on_line_event(self, dtr, rts):
        mode = self.decoder.feed(dtr, rts)
        if mode:
            self.log(f"[sim] reset -> {'ROM download' if mode == DOWNLOAD else 'normal boot'}")
            self._enter(mode)

    def on_host_data(self, data):
        """IDE'den gelen baytlar."""
        if self.mode == DOWNLOAD:
            reply = self.bl.feed(data)
            if reply:
                self.port_write(reply)
        elif self.mode == RUN:
            self.qemu.write(data)

    def shutdown(self):
        self._sync_flash(self.qemu.stop())
        self.mode = IDLE

    # ----- İç ----- #
    def _enter(self, mode):
        self._sync_flash(self.qemu.stop())
        if self.port_clear:
            self.port_clear()
        if mode == DOWNLOAD:
            self.bl.reset()
            self.mode = DOWNLOAD
        elif self._flash_blank():
            self.log("[sim] flash boş: çalıştırılacak program yok (önce IDE'den yükleyin)")
            self.mode = IDLE
        else:
            try:
                self.qemu.start(bytes(self.bl.flash))
                self.mode = RUN
            except FileNotFoundError as exc:
                self.log(f"[sim] {exc}")
                self.mode = IDLE

    def _flash_blank(self):
        return self.bl.flash.count(0xFF) == len(self.bl.flash)

    def _sync_flash(self, flash):
        if flash and len(flash) == len(self.bl.flash):
            self.bl.flash[:] = flash
