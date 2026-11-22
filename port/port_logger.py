# sudo python3 -m port.port_logger

# ----- IMPORTS ----- #
from port.usbip_port import UsbipPort
# ----- ./IMPORTS ----- #

# Variables
port = UsbipPort()
port.open()

# main
print(f"[sim] IDE portu: {port.name} (IDE'den seç, bekleniyor...)")

try:
    while True:
        data = port.read()
        if data:
            print(f"[rx] {len(data)} bayt: {data.hex(' ')}")

except KeyboardInterrupt:
    print("\n[sim] kapatılıyor")

finally:
    port.close()