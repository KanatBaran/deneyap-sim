# deneyap-sim

Deneyap Kart 1A v2 (ESP32-S3, 8 MB flash) simülatörü. Temel hedefi, gerçek donanım olmadan Deneyap IDE'nin port listesinde sanal seri port olarak görünmek ve geliştirme/yükleme akışını simüle etmektir.

## Yol Haritası

| Aşama | Açıklama |
| --- | --- |
| Aşama 1 | Sanal port |
| Aşama 2 | ROM bootloader taklidi |
| Aşama 3 | Flash yazma |
| Aşama 4 | QEMU + UART köprüsü |
| Aşama 5 | GPIO + RGB LED |
| Aşama 6 | Buton / LSM6DSM / mikrofon |