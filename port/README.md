# Port Modülü

Bu modül, harici bir donanım veya karmaşık C çekirdek sürücüsü derlemeye gerek kalmadan Linux çekirdeğinin yerel yeteneklerini kullanarak **gerçek bir sanal USB seri port (`/dev/ttyACM*`)** oluşturur. Böylece IDE, sisteme fiziksel bir Kart takılmış gibi algılar.

<br>

## Nasıl Çalışır?
Sanal donanım emülasyonu, Linux çekirdeğinde yerleşik olarak bulunan **USB/IP** ve **vhci-hcd** (*Virtual Host Controller Interface - Host Controller Driver*) mimarisine dayanır.

1. Python kodu yerel bir TCP soketi açar ve kendisini bir USB CDC-ACM seri aygıtı olarak tanıtır.
2. `vhci-hcd` sürücüsüne haber verilerek bu soket sanal USB denetleyicisine bağlanır.
3. Linux çekirdeği standart `cdc-acm` sürücüsünü devreye sokar ve `/dev/ttyACM0` aygıt dosyasını üretir.

Detaylı teknik bilgi ve resmi dökümantasyon için:
* [Linux Kernel USB/IP Dökümantasyonu](https://docs.kernel.org/usb/usbip_protocol.html)
* [Linux vhci-hcd Sürücü Kaynak Kodu](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/drivers/usb/usbip/vhci_hcd.c)

<br>

## Hızlı Test

Portu başlatmak ve IDE'den gelen ham baytları izlemek için proje ana dizininden şu komutu çalıştırın:

```bash
sudo python3 -m port.port_logger
```
<br>

## Kart Modelini Değiştirme

IDE, porta takılan kartın modelini **USB VID (Üretici Kodu)** ve **PID (Ürün Kodu)** ikilisine bakarak tespit eder. Farklı bir modeli taklit etmek için `port/usbip_port.py` dosyasındaki `DEVICE_DESC` tanımı güncellenebilir:

```python
DEVICE_DESC = struct.pack(
    "<BBHBBBBHHHBBBB",
    18, 1,
    0x0200,
    0x02, 0, 0,
    64,
    0x303A,      # VID (Vendor ID)
    0x1001,      # PID (Product ID)
    0x0100,
    1, 2, 3,
    1,
)
```