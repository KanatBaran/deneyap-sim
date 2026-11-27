"""
DTR/RTS çizgilerinden kartın nasıl resetlendiğini çıkarır.

Gerçek kartta (UART köprüsü) RTS -> EN (reset), DTR -> IO0 (boot pini) çizgisini sürer.
ESP32-S3 dahili USB-Serial/JTAG (PID 0x1001) ise farklı bir dizi kullanır.

esptool'un desteklenen reset dizileri (dtr, rts):

    ClassicReset       : (0,0) -> (0,1) -> (1,1) -> (1,0) -> (0,0)   -> DOWNLOAD
    UnixTightReset     : (0,0) -> (1,1) -> (0,1) -> (1,0) -> (0,0)   -> DOWNLOAD
    USBJTAGSerialReset : (0,0) -> (1,0) -> (1,1) -> (0,1) -> (0,0)   -> DOWNLOAD
    HardReset          : (0,0) -> (0,1) -> (0,0)                     -> RUN
    Port aç/kapa       : (0,0) -> (1,1) -> (0,0)                     -> None (reset yok)
"""

DOWNLOAD = "download"
RUN = "run"


class ResetDecoder:
    def __init__(self):
        self.dtr = False
        self.rts = False
        self._jtag_download = False
        self._en_low = False

    def feed(self, dtr, rts):
        """Yeni (dtr, rts) durumunu işler. Reset bittiyse DOWNLOAD / RUN, yoksa None döner."""
        dtr, rts = bool(dtr), bool(rts)
        prev_dtr, prev_rts = self.dtr, self.rts
        self.dtr, self.rts = dtr, rts

        # USB-Serial/JTAG (PID 0x1001) download mandalı: (1, 0) -> (1, 1)
        if prev_dtr and not prev_rts and dtr and rts:
            self._jtag_download = True

        # EN gerçekten LOW çekildi (DTR=0, RTS=1)
        if rts and not dtr:
            self._en_low = True

        # Karar anı: RTS 1 -> 0 (EN bırakıldı)
        if prev_rts and not rts:
            jtag_dl = self._jtag_download
            en_low = self._en_low
            self._jtag_download = False
            self._en_low = False

            if dtr or jtag_dl:
                return DOWNLOAD
            if en_low:
                return RUN
            return None

        return None
