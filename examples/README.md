# Örnek Projeler

Gerçek **Deneyap Kart V2 Type-C** üzerinde ve bu simülatörde test edilip doğrulanmış örnekler.
Dosyalar, Deneyap IDE'nin kaydettiği biçimde `.cpp` uzantılıdır; IDE ile doğrudan açılabilir.

| Dosya | Konu | Ekstra Donanım | Simülatör |
| --- | --- | --- | --- |
| [001_RGB.cpp](001_RGB.cpp) | `setup()` / `loop()`, dahili RGB LED, `delay()` | Yok | ✅ Kırmızı yanıp sönme, 1 s aralık |
| [002_RGB.cpp](002_RGB.cpp) | RGB renk karışımı, sıralı zamanlama | Yok | ✅ Kırmızı → Sarı → Yeşil (1.5 s), 4× kırmızı/mavi çakar (120 ms) |

## Simülatörde çalıştırma

1. `./run.sh` ile simülatörü başlatın.
2. `.cpp` dosyasını Deneyap IDE'de açın, kart: **Deneyap Kart v2 Type-C**, port: **`/dev/ttyACM0`**.
3. **Yükle** butonuna basın; RGB LED arayüzde canlı olarak görünür.
