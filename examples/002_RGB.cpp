#include "deneyap.h"

constexpr uint8_t PARLAKLIK = 120; // 0-255 arası güvenli parlaklık değeri

void rgbAyarla(uint8_t kirmizi, uint8_t yesil, uint8_t mavi) {
  neopixelWrite(RGBLED, kirmizi, yesil, mavi);
}

void tumRenkleriKapat() {
  neopixelWrite(RGBLED, 0, 0, 0);
}

void setup() {
  tumRenkleriKapat();
}

void loop() {
  // --- BÖLÜM 1: Trafik Lambası Senaryosu ---
  rgbAyarla(PARLAKLIK, 0, 0);          // Kırmızı ışık
  delay(1500);

  rgbAyarla(PARLAKLIK, PARLAKLIK, 0);  // Kırmızı + Yeşil = Sarı ışık
  delay(1500);

  rgbAyarla(0, PARLAKLIK, 0);          // Yeşil ışık
  delay(1500);

  // --- BÖLÜM 2: Polis Çakarı Senaryosu ---
  for (int i = 0; i < 4; i++) {
    rgbAyarla(PARLAKLIK, 0, 0);        // Hızlı kırmızı çakar
    delay(120);

    rgbAyarla(0, 0, PARLAKLIK);        // Hızlı mavi çakar
    delay(120);
  }

  // Bir sonraki loop() turu öncesinde kısa bir mola
  tumRenkleriKapat();
  delay(800);
}