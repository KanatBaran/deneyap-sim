# Örnek Projeler

Gerçek **Deneyap Kart V2 Type-C** üzerinde ve bu simülatörde test edilip doğrulanmış örnekler.
Dosyalar, Deneyap IDE'nin kaydettiği biçimde `.cpp` uzantılıdır; IDE ile doğrudan açılabilir.

| Dosya | Konu | Ekstra Donanım | Simülatör |
| --- | --- | --- | --- |
| [001_RGB.cpp](001_RGB.cpp) | `setup()` / `loop()`, dahili RGB LED, `delay()` | Yok | Kırmızı yanıp sönme, 1 s aralık |
| [002_RGB.cpp](002_RGB.cpp) | RGB renk karışımı, sıralı zamanlama | Yok | Kırmızı → Sarı → Yeşil (1.5 s), 4× kırmızı/mavi çakar (120 ms) |
| [003_RGB.cpp](003_RGB.cpp) | Nefes efekti, `for` döngüsü ile parlaklık geçişi, renk karışımları | Yok | Kırmızı → Yeşil → Mavi → Sarı → Camgöbeği → Mor nefes (0→150→0, ~4 s/renk) |
| [004_GPKEY.cpp](004_GPKEY.cpp) | Dijital giriş okuma (`digitalRead`), `GPKEY` ile ters mantıklı kontrol | Yok | `BUTON (GPKEY)` serbestken yeşil yanar, basılı tutulduğunda söner |

## Simülatörde çalıştırma

1. `./run.sh` ile simülatörü başlatın.
2. `.cpp` dosyasını Deneyap IDE'de açın, kart: **Deneyap Kart v2 Type-C**, port: **`/dev/ttyACM0`**.
3. **Yükle** butonuna basın; RGB LED arayüzde canlı olarak görünür.
