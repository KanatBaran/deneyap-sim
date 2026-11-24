"""
SLIP çerçeveleme: esptool her paketi 0xC0 ... 0xC0 arasına koyar.
Paket içindeki 0xC0 -> DB DC, 0xDB -> DB DD olarak kaçışlanır.

Protokol Referansları:
- RFC 1055 Standardı: https://datatracker.ietf.org/doc/html/rfc1055
- Espressif SLIP Framing: https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/serial-protocol.html#slip-framing
"""

# Paket başlangıcı END iledir.

END, ESC, ESC_END, ESC_ESC = 0xC0, 0xDB, 0xDC, 0xDD


def slip_encode(payload):
    
    out = bytearray([END])

    for b in payload:
        if b == END:
            out += bytes([ESC, ESC_END])
        elif b == ESC:
            out += bytes([ESC, ESC_ESC])
        else:
            out.append(b)
    out.append(END)
    return bytes(out)


class SlipDecoder:
    """Bayt akışını besle, tamamlanan paketleri liste olarak al."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.buf = bytearray()
        self.in_packet = False
        self.escaped = False

    def feed(self, data):
        
        packets = []

        for b in data:
            if b == END:
                if self.in_packet and self.buf:
                    packets.append(bytes(self.buf))
                # 0xC0 hem bitiş hem yeni başlangıç olabilir
                self.buf.clear()
                self.in_packet = True
                self.escaped = False

            elif not self.in_packet:
                continue  # çerçeve dışındaki çöp baytlar

            elif self.escaped:
                self.buf.append({ESC_END: END, ESC_ESC: ESC}.get(b, b))
                self.escaped = False
            elif b == ESC:
                self.escaped = True
            else:
                self.buf.append(b)
        return packets
