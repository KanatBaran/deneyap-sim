# Deneyap Simülatörü

![Ubuntu](https://img.shields.io/badge/Tested%20on-Ubuntu%2022.04%20LTS-E95420?logo=ubuntu&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![ESP32-S3](https://img.shields.io/badge/Target-ESP32--S3-E7352C?logo=espressif&logoColor=white)
![PySide6](https://img.shields.io/badge/GUI-PySide6%20(Qt6)-41CD52?logo=qt&logoColor=white)
[![Örnek Proje Testleri](https://github.com/KanatBaran/deneyap-sim/actions/workflows/examples.yml/badge.svg)](https://github.com/KanatBaran/deneyap-sim/actions/workflows/examples.yml)

Deneyap Kart v2 Type-C (ESP32-S3) için geliştirilmiş yazılımsal donanım simülatörüdür.

Fiziksel bir karta ihtiyaç duymadan; **Deneyap IDE** üzerinden kod derleyip doğrudan sanal USB portuna (`/dev/ttyACM0`) yükleme yapmanızı, yüklenen kodu QEMU ESP32-S3 üzerinde çalıştırmanızı ve kart üzerindeki RGB LED, GPIO pinleri ve butonları canlı olarak izlemenizi sağlar.

<p align="center">
  <img src="images/1.png" alt="Deneyap Simülatörü Masaüstü Arayüzü" width="380" />
</p>

## Özellikler

* **Sanal USB Portu (CDC-ACM):** Linux çekirdeğinin `vhci-hcd` ve USB/IP altyapısını kullanarak gerçek bir USB donanımı gibi `/dev/ttyACM0` portu oluşturur.
* **ROM Bootloader Taklidi:** `esptool` protokolünü (SLIP paketleri ve DTR/RTS otomatik reset) taklit ederek doğrudan flash yazılmasını sağlar.
* **QEMU ESP32-S3 Entegrasyonu:** Yüklenen firmware'i (`flash.bin`) arka planda sanal ESP32-S3 üzerinde çalıştırır; GPIO ve RMT (WS2812) köprüleriyle donanım durumunu anlık olarak arayüze aktarır.
* **PySide6 Masaüstü Arayüzü:** Özgün vektörel kart görünümü, canlı `HIGH/LOW` pin göstergeleri, dahili RGB LED (`RGBLED / GPIO46`), tıklanabilir `BOOT (GPKEY)` ve `RESET` butonları ile doğrudan `.bin` yükleme desteği sunar.
* **Fiziksel Kart Modu:** Tek tıkla simülatör arayüzünü tamamen gizleyip masaüstünde şeffaf arka plan üzerinde yalnızca kartı göstererek gerçek bir kart duruyormuş hissi verir.

<br>

## Hızlı Başlangıç

### 1. Tek Komutla Başlatma (Önerilen)

`./run.sh` betiği ilk çalıştırmada Python sanal ortamını (`.venv`), `PySide6`'yı, `qemu-system-xtensa` ikilisini ve `vhci-hcd` çekirdek modülünü otomatik olarak kontrol edip kurar, ardından arayüzü başlatır:

```bash
./run.sh
```

Diğer çalıştırma seçenekleri:

```bash
./run.sh --no-usb           # Sanal USB olmadan yerel modda çalıştır (sudo gerekmez)
./run.sh --flash dosya.bin  # Belirli bir .bin dosyasıyla başlat
./run.sh --check            # Tüm bağımlılıkları yeniden kontrol et ve başlat
```

### 2. Komut Satırından (GUI Olmadan) Çalıştırma

Sadece terminal üzerinden sanal USB portu + QEMU kullanmak isterseniz:

```bash
sudo python3 -m qemu.run
```

### 3. QEMU Kurulumu (İsteğe Bağlı / Manuel)

* GPIO ve RMT destekli hazır **Deneyap QEMU** paketini indirmek için:
  ```bash
  python3 -m qemu.install
  ```
* Aynı sürümü yerelde kaynaktan (`third_party/qemu`) derlemek için:
  ```bash
  ./scripts/build_qemu.sh
  ```

<br>

## Kullanım

1. `./run.sh` ile simülatörü başlatın; üst çubukta `/dev/ttyACM0` portu görünecektir.
2. Deneyap IDE'de kart olarak **Deneyap Kart v2 Type-C** tanımını, port olarak **`/dev/ttyACM0`** seçin.
3. **Yükle** butonuna basın — kart otomatik olarak indirme (`DOWNLOAD`) moduna geçip yazılımı yazar ve ardından çalışma (`RUN`) modunda başlatır.
4. Alternatif olarak üst çubuktaki **Flash Yükle (.bin)** butonuyla hazır bir firmware dosyasını doğrudan yükleyebilirsiniz.
5. Kart üzerindeki **BOOT** butonu çalışma sırasında `GPKEY (GPIO0)` olarak, **RESET** butonu ise kartı yeniden başlatmak için kullanılabilir.

### Fiziksel Kart Modu

Üst çubukta **Flash Yükle** butonunun solundaki **göz ikonuna** tıklandığında simülatör penceresi; pencere çerçevesi, `RUN` / `DOWNLOAD` rozeti, port yazısı ve **Flash Yükle** butonu dahil tamamen gizlenir. Masaüstünde şeffaf arka plan üzerinde yalnızca kart ve gölgesi kalır. RESET / BUTON tuşları, RGB LED, güç LED'i ve pin göstergeleri bu modda da çalışmaya devam eder.

| İşlem | Kontrol |
| --- | --- |
| Kartı taşımak | Kartın boş bir yerinden tutup sürükleyin |
| Boyutlandırmak | `Ctrl` + fare tekerleği |
| Simülatör arayüzüne dönmek | `Esc` tuşu veya sağ tık → **Simülatör arayüzüne dön** |
| Her zaman üstte tutmak | Sağ tık → **Her zaman üstte** |
| Uygulamayı kapatmak | Sağ tık → **Kapat** veya `Alt` + `F4` |

> **Not:** Linux'ta arka planın şeffaf görünebilmesi için masaüstünde pencere efektlerini sağlayan bileşenin (compositor) açık olması gerekir. GNOME ve KDE'de varsayılan olarak açıktır; kapalıysa kartın arkası siyah görünür.


<br>

## Proje Yapısı

```text
deneyap-sim/
├── run.sh              # Tek komutluk kurulum kontrol ve GUI başlatıcı
├── requirements.txt    # Python bağımlılıkları (PySide6)
├── gui/                # PySide6 masaüstü arayüzü, vektörel kart ve arka plan işçisi
├── qemu/               # QEMU süreç yönetimi, GPIO/RMT köprüleri ve otomatik kurucu
├── bootloader/         # ESP32-S3 ROM bootloader (SLIP / esptool) taklidi
├── port/               # Linux vhci-hcd tabanlı sanal USB CDC-ACM portu (/dev/ttyACM0)
├── examples/           # Gerçek kartta ve simülatörde doğrulanmış örnek projeler
├── tests/              # Otomatik test çalıştırıcısı ve örnek beklenti dosyaları (expectations/)
├── .github/workflows/  # GitHub Actions CI iş akışı (examples.yml)
├── scripts/            # Özel QEMU derleme betiği (build_qemu.sh)
└── images/             # Dokümantasyon görselleri
```

<br>

## Yasal Uyarı

* **Bağımsız Proje:** Bu proje tamamen bağımsız ve resmi olmayan bir açık kaynak yazılımdır. **Türkiye Teknoloji Takımı Vakfı (T3 Vakfı)**, **Deneyap**, **Espressif Systems** veya **Arduino** ile herhangi bir resmi bağı, iş birliği, ortaklığı, onayı ya da sponsorluğu bulunmamaktadır.
* **Ticari Markalar:** Bu depoda geçen "Deneyap", "Deneyap Kart", "Deneyap Kart v2", "T3 Vakfı", "ESP32-S3", "Espressif" ve "Arduino" gibi marka, ürün ve donanım adları ilgili hak sahiplerinin tescilli ticari markalarıdır. Bu ifadeler yalnızca yazılımın hedeflediği donanım uyumluluğunu tanımlamak amacıyla bilgilendirme niteliğinde kullanılmıştır.
* **Telif Hakkı ve İçerik:** Bu depo; resmi Deneyap/T3 Vakfı logolarını, tescilli görsellerini, kapalı kaynak yazılımlarını veya ESP32-S3'ün telifli dahili ROM/firmware **içermez ve dağıtmaz**. Simülatör yalnızca kamuya açık protokolleri (USB CDC-ACM, SLIP/`esptool`) uygular ve açık kaynak QEMU paketini kullanıcının kendi talebiyle harici kaynaktan indirir.
* **Sorumluluk Reddi:** Yazılım yalnızca eğitim, araştırma ve geliştirme amaçlı olarak hiçbir garanti verilmeksizin **"olduğu gibi" (as-is)** sunulmaktadır. Uygulama Linux çekirdek modülleri (`vhci-hcd`, USB/IP) ve yönetici (`sudo`) yetkisi kullandığından; çalıştırılmasından doğabilecek her türlü sistem, veri veya donanım sorumluluğu tamamen kullanıcıya aittir.
* **Hak Sahiplerine Not:** Bu depodaki herhangi bir ifade, adlandırma veya içeriğin telif ya da marka haklarınızı ihlal ettiğini düşünüyorsanız, lütfen bir GitHub Issue açarak veya doğrudan depo sahibiyle iletişime geçerek bildiriniz; ilgili içerik en kısa sürede incelenip düzeltilecek veya kaldırılacaktır.
