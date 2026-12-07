// Deneyap Kart V2 Type-C'nin özelliklerini (örneğin RGBLED sabitini) programa tanıtan kütüphaneyi ekler.
#include "deneyap.h"

// Bekleme süresi (milisaniye cinsinden: 1000 ms = 1 saniye)
constexpr unsigned long BEKLEME_SURESI_MS = 1000;

// LED parlaklık değeri (0: kapalı, 255: tam parlaklık)
constexpr uint8_t PARLAKLIK = 100;

void setup() {
  // Kart açıldığında bir kez çalışır.
  // Parametre sırası: neopixelWrite(pin, Kırmızı, Yeşil, Mavi)
  neopixelWrite(RGBLED, 0, 0, 0); // RGB LED'i başlangıçta tamamen söndürüyoruz. 
}

void loop() {
  // 1. Adım: Dahili LED'i kırmızı yak ve 1 saniye bekle
  neopixelWrite(RGBLED, PARLAKLIK, 0, 0);
  delay(BEKLEME_SURESI_MS);

  // 2. Adım: Dahili LED'i söndür ve 1 saniye bekle
  neopixelWrite(RGBLED, 0, 0, 0);
  delay(BEKLEME_SURESI_MS);
}