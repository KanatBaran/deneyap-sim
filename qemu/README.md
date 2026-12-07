# QEMU

Yüklenen programı (`flash.bin`) sanal ESP32-S3 üzerinde **gerçekten çalıştırır** ve UART çıktısını (`Serial.println`) IDE'nin Seri Monitörüne aktarır.

<br>

## Dosyalar

| Dosya | Görev |
| --- | --- |
| `install.py` | Espressif QEMU hazır paketini `tools/qemu/` altına indirir ve kurulu ikiliyi otomatik bulur |
| `bridge.py` | QEMU `esp32s3.gpio` ve `esp32s3.rmt` (WS2812 RGB) Unix soket köprüleri |
| `reset.py` | DTR/RTS dizisinden download / normal boot kararı |
| `process.py` | QEMU sürecini başlatır/durdurur, UART'ı borularla köprüler, değişen flash'ı geri okur |
| `sim.py` | Mod makinesi: download ⇄ run |
| `run.py` | Giriş noktası (sanal USB port + simülatör) |

<br>

## Kurulum

Tek komutla Espressif'in resmi hazır derlenmiş `qemu-system-xtensa` paketini proje içi `tools/qemu/` klasörüne kurabilirsiniz (`tools/` `.gitignore` ile Git dışında tutulur):

```bash
python3 -m qemu.install
```

Alternatif olarak kendiniz de kurabilirsiniz (<https://github.com/espressif/qemu/releases> veya `idf_tools.py install qemu-xtensa`).

<br>

## Çalıştırma

```bash
sudo python3 -m qemu.run
```

`run.py` sırasıyla `tools/qemu-deneyap/`, `tools/qemu/`, sistem `PATH` ve `~/.espressif/tools/qemu-xtensa/` içinde `qemu-system-xtensa` arar. Farklı bir yol vermek isterseniz `--qemu-bin /yol/qemu-system-xtensa` kullanabilirsiniz.

Ardından IDE'de portu seçip **Yükle** → **Seri Port Ekranı** açın. QEMU bulunamazsa simülatör çökmez; yükleme yine çalışır, sadece program çalıştırılmaz.

<br>

## DTR / RTS ve Otomatik Reset Mantığı
Fiziksel bir ESP32-S3 (Deneyap Kart v2 Type-C) üzerinde iki adet buton bulunur: **RESET (EN)** ve **BOOT (IO0)**. 
Geliştirme ortamı (IDE / `esptool`), karta kod yüklerken fiziksel butonlara basamaz. Bunun yerine USB kablosundaki iki seri port kontrol hattını sanal buton gibi sürer:
* **RTS** ➔ RESET butonuna basılı tutma / bırakma
* **DTR** ➔ BOOT butonuna basılı tutma / bırakma

Simülatör (`reset.py`), IDE'nin bu pinleri değiştirme sırasını takip ederek amaca karar verir:

| Amaç | Sinyal Dizisi (DTR, RTS) | Simülatör Tepkisi |
| --- | --- | --- |
| **Kod Yükleme** (Download Modu) | `(1,0) → (1,1) → (0,1) → (0,0)` *(USB-JTAG)* | QEMU durdurulur, Python `RomBootloader` devreye girip kodu `flash.bin`'e yazar. |
| **Programı Çalıştırma** (Run Modu) | `(0,1) → (0,0)` *(Hard Reset)* | Güncel `flash.bin` ile QEMU süreci başlatılır; `Serial.print` çıktıları Seri Monitöre akar. |

*Not: Seri Monitör açıldığında veya IDE yüklemeyi bitirdiğinde otomatik olarak `Hard Reset` tetiklenir; böylece kart gerçek hayattaki gibi hemen çalışmaya başlar.*

<br>

## Neden QEMU Kullandık?

`bootloader` modülü yüklenen kodu `flash.bin`'e yazabiliyordu ama bu dosya yalnızca ESP32-S3'e özgü makine kodu (Xtensa LX7 komut seti) içerir. Bilgisayarımızın işlemcisi (x86_64 / ARM) bu kodu doğrudan çalıştıramaz. Programın gerçekten çalışması ve `Serial.println` çıktısının görünmesi için bir ESP32-S3 işlemcisini yazılımla taklit eden bir araca ihtiyaç vardı. QEMU (Quick EMUlator), farklı işlemci mimarilerini ve donanımları yazılımla taklit eden açık kaynaklı bir emülatördür. Projede Espressif'in ESP32 / ESP32-S3 desteği eklediği QEMU sürümünü kullanıyoruz.

### Referans

* QEMU resmi sitesi: <https://www.qemu.org>
* QEMU kaynak kodu: <https://gitlab.com/qemu-project/qemu> (GitHub: <https://github.com/qemu/qemu>)
* Espressif QEMU (ESP32 / ESP32-S3 destekli sürüm): <https://github.com/espressif/qemu>
* Hazır derlenmiş Espressif QEMU paketleri: <https://github.com/espressif/qemu/releases>
* ESP-IDF QEMU kullanım kılavuzu (ESP32-S3): <https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/api-guides/tools/qemu.html>