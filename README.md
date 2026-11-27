# Deneyap Simülatörü (deneyap-sim)

Deneyap Kart 1A v2 (ESP32-S3) için geliştirilmiş yazılımsal donanım simülatörüdür. 

Fiziksel bir karta ihtiyaç duymadan, Deneyap IDE üzerinden kod derleyip doğrudan sanal USB portuna yükleme yapmanızı, yüklenen kodu QEMU üzerinde çalıştırmanızı ve seri monitör çıktılarını izlemenizi sağlar.

<br>

## Özellikler

* **Sanal USB Portu (CDC-ACM):** Linux çekirdeğinin `vhci-hcd` ve USB/IP altyapısını kullanarak gerçek bir USB donanımı gibi `/dev/ttyACM0` portu oluşturur.
* **ROM Bootloader Taklidi:** `esptool` protokolünü (SLIP paketleri) taklit ederek IDE'nin karta doğrudan flash yazmasını sağlar.
* **QEMU ESP32-S3 Entegrasyonu:** Yüklenen firmware'i (`flash.bin`) arka planda sanal ESP32-S3 üzerinde çalıştırır.

<br>

## TODO
- [ ] PyQt masaüstü arayüzü
- [ ] Kart üzerindeki dahili RGB LED simülasyonu
- [ ] Dahili buton (BOOT / GPKEY) simülasyonu
- [ ] Dahili 6 eksenli IMU (LSM6DSM ivmeölçer ve jiroskop) simülasyonu
- [ ] Dahili MEMS mikrofon simülasyonu

<br>

## Hızlı Başlangıç

### 1. QEMU Kurulumu
Espressif'in hazır derlenmiş QEMU paketini projeye indirmek için:
```bash
python3 -m qemu.install
```

### 2. Simülatörü Başlatma
Sanal USB portunu oluşturmak ve simülatörü çalıştırmak için (root yetkisi gerektirir):
```bash
sudo python3 -m qemu.run
```

### 3. Kullanım
1. Deneyap IDE'yi açın.
2. Kart olarak **Deneyap Kart 1A v2** seçin.
3. Port listesinden sanal portu (`/dev/ttyACM0`) seçin.
4. **Yükle** butonuna basın ve ardından **Seri Port Ekranı**'nı açın.

<br>

## Yasal Uyarı

* **Bağımsız Proje:** Bu proje tamamen bağımsız ve resmi olmayan bir açık kaynak yazılımdır. **Türkiye Teknoloji Takımı Vakfı (T3 Vakfı)**, **Deneyap**, **Espressif Systems** veya **Arduino** ile herhangi bir resmi bağı, iş birliği, ortaklığı, onayı ya da sponsorluğu bulunmamaktadır.
* **Ticari Markalar:** Bu depoda geçen "Deneyap", "Deneyap Kart", "Deneyap Kart 1A v2", "T3 Vakfı", "ESP32-S3", "Espressif" ve "Arduino" gibi marka, ürün ve donanım adları ilgili hak sahiplerinin tescilli ticari markalarıdır. Bu ifadeler yalnızca yazılımın hedeflediği donanım uyumluluğunu tanımlamak amacıyla bilgilendirme niteliğinde kullanılmıştır.
* **Telif Hakkı ve İçerik:** Bu depo; resmi Deneyap/T3 Vakfı logolarını, tescilli görsellerini, kapalı kaynak yazılımlarını veya ESP32-S3'ün telifli dahili ROM/firmware ikililerini **içermez ve dağıtmaz**. Simülatör yalnızca kamuya açık protokolleri (USB CDC-ACM, SLIP/`esptool`) uygular ve açık kaynak QEMU paketini kullanıcının kendi talebiyle harici kaynaktan indirir.
* **Sorumluluk Reddi:** Yazılım yalnızca eğitim, araştırma ve geliştirme amaçlı olarak, açık veya zımni hiçbir garanti verilmeksizin **"olduğu gibi" (as-is)** sunulmaktadır. Uygulama Linux çekirdek modülleri (`vhci-hcd`, USB/IP) ve yönetici (`sudo`) yetkisi kullandığından; çalıştırılmasından doğabilecek her türlü sistem, veri veya donanım sorumluluğu tamamen kullanıcıya aittir.
* **Hak Sahiplerine Not:** Bu depodaki herhangi bir ifade, adlandırma veya içeriğin telif ya da marka haklarınızı ihlal ettiğini düşünüyorsanız, lütfen bir GitHub Issue açarak veya doğrudan depo sahibiyle iletişime geçerek bildiriniz; ilgili içerik en kısa sürede incelenip düzeltilecek veya kaldırılacaktır.

