# Bootloader Modülü

Bu modül, ESP32-S3 çipinin fabrikasyon **ROM Bootloader (Download Mode)** davranışını taklit eder. Deneyap IDE veya Arduino IDE üzerinden *"Yükle"* (Upload) butonuna basıldığında arka planda çalışan `esptool` yükleme aracı ile el sıkışır, kart kimliğini tanıtır ve derlenen kodu sanal flash hafızaya (`flash.bin`) kaydeder.

<br>

## Temel Analoji (Nasıl Düşünmeliyiz?)

Sistemin çalışma mantığını kavramak için 3 ana dosya şu şekilde düşünülebilir:

* **`run.py` (Postacı):** Kapıya gider, mektubu alır, cevabı geri götürür. Portu dinler, işletim sisteminden gelen ham baytları yakalar ve yanıtları geri basar.
* **`slip.py` (Zarf):** Mektubun nereden başlayıp nerede bittiğini belirleyen zarfı açar, içindeki yazıyı çıkarır. Kesintisiz bayt akışından paketleri ayıklar (`0xC0` sınırları ve kaçış karakterleri).
* **`rom.py` (Mektubu Okuyan Kişi / Çipin Beyni):** Mektuptaki emri okur: *"Hafızaya şu kodu yaz"*, kodu açıp flash belleğe yazar ve *"Yazdım, tamamdır"* diyerek cevabı hazırlar.

<br>

## Dosya Yapısı ve Görevleri

| Dosya | Görev |
| --- | --- |
| **`slip.py`** | **SLIP Çerçeveleme (Framing):** Paket başlangıç/bitiş sınırlarını (`0xC0`) belirler. Veri içindeki yer başlang/bitiş karakteri ile aynı karakter olan değerlere kaçış karakteri ekler. (`0xDB 0xDC` vb.). |
| **`rom.py`** | **ESP32-S3 Protokol Taklidi:** SYNC komutlarına yanıt verir, MAC ve JEDEC Flash ID bilgilerini döner, Stub flasher'ı (`OHAI`) kabul eder, zlib ile sıkıştırılmış kod bloklarını sanal 8MB flash (Deneyap Kart 1A v2)'a yazar ve MD5 doğrulaması yapar. |
| **`run.py`** | **Çalıştırıcı & Orkestrasyon:** Sanal USB portunu veya TCP soketini açar, DTR/RTS pin değişimleriyle kart resetini yakalar ve çıkışta flash içeriğini diske kaydeder. |

<br>

## Hızlı Başlangıç ve Test

### 1. Sanal USB Portu ile Çalıştırma (IDE Yüklemesi İçin)
Gerçek bir USB cihazı (`/dev/ttyACM*`) oluşturmak için root yetkisiyle çalıştırın:

```bash
sudo python3 -m bootloader.run
```
*Bu mod devredeyken Deneyap IDE üzerinden portu seçip doğrudan "Yükle" butonuna basabilirsiniz.*


### 2. Flash Çıktısı (`flash.bin`)
Yükleme işlemi tamamlanıp bootloader kapatıldığında (`Ctrl+C` veya SIGINT), yazılan tüm kodlar proje ana dizininde **`flash.bin`** dosyasına kaydedilir. Bu dosya daha sonraki aşamalarda QEMU simülatörüne firmware olarak verilebilir.


<br>

## Neden esptool?

Deneyap Kart'ların üzerinde Espressif üretimi ESP32 (veya ESP32-S3) mikrodenetleyicisi bulunur. Deneyap IDE veya Arduino IDE'de *"Yükle"* (Upload) butonuna basıldığında IDE kodu doğrudan porta yazmaz; arka planda Espressif'in resmi yükleme aracı olan **`esptool`**'u çalıştırır. 

Simülatörümüzün IDE ile kusursuz anlaşabilmesi için karşı tarafta `esptool`'un beklediği el sıkışma, komut-cevap ve SLIP protokolünü taklit etmesi gerekir.

Resmi kaynaklar ve protokol dökümantasyonu:
* [esptool GitHub Deposu](https://github.com/espressif/esptool)
* [Espressif Seri Protokolü ve ROM Bootloader Dökümantasyonu](https://docs.espressif.com/projects/esptool/en/latest/esp32s3/advanced-topics/serial-protocol.html)
