# Otomatik Testler

`examples/` klasöründeki her `.cpp` örneğini `arduino-cli` (`deneyap:esp32:deneyapkartv2`) ile derler, QEMU ESP32-S3 üzerinde çalıştırır ve `RGBLED` (`GPIO46`) RMT çıkışlarını `expectations/<isim>.json` dosyasıyla karşılaştırır.

## Çalıştırma

```bash
python3 -m tests.run_examples                        # tüm örnekler
python3 -m tests.run_examples 003_RGB                # tek örnek
python3 -m tests.run_examples --trace 003_RGB        # yakalanan RGB izini özetle
```
