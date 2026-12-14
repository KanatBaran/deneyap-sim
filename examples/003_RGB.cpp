/*
 * Deneyap 101 - Proje 003: Renklerin Dansı (Nefes Efekti)
 * Donanım : Deneyap Kart v2 Type-C (Ekstra donanım gerekmez)
 * Konu    : PWM ile parlaklık ayarı, for döngüsü mantığı ve renk geçişleri
 */

#include "deneyap.h"

constexpr uint8_t MAKS_PARLAKLIK = 150; // 0-255 arası güvenli tepe parlaklık değeri
constexpr int ADIM_GECIKME_MS = 12;     // Nefes geçiş hızını belirleyen bekleme süresi

void rgbAyarla(uint8_t kirmizi, uint8_t yesil, uint8_t mavi) {
  neopixelWrite(RGBLED, kirmizi, yesil, mavi);
}

void tumRenkleriKapat() {
  neopixelWrite(RGBLED, 0, 0, 0);
}

void nefesEfekti(uint8_t kirmiziOran, uint8_t yesilOran, uint8_t maviOran) {
  // Parlaklığı 0'dan tepe değere doğru artır (nefes alma)
  for (int parlaklik = 0; parlaklik <= MAKS_PARLAKLIK; parlaklik++) {
    uint8_t r = (uint8_t)((parlaklik * kirmiziOran) / 255);
    uint8_t g = (uint8_t)((parlaklik * yesilOran) / 255);
    uint8_t b = (uint8_t)((parlaklik * maviOran) / 255);
    rgbAyarla(r, g, b);
    delay(ADIM_GECIKME_MS);
  }

  // Parlaklığı tepe değerden 0'a doğru azalt (nefes verme)
  for (int parlaklik = MAKS_PARLAKLIK; parlaklik >= 0; parlaklik--) {
    uint8_t r = (uint8_t)((parlaklik * kirmiziOran) / 255);
    uint8_t g = (uint8_t)((parlaklik * yesilOran) / 255);
    uint8_t b = (uint8_t)((parlaklik * maviOran) / 255);
    rgbAyarla(r, g, b);
    delay(ADIM_GECIKME_MS);
  }
}

void setup() {
  tumRenkleriKapat();
}

void loop() {
  // --- BÖLÜM 1: Tek Renk Nefes Geçişleri ---
  nefesEfekti(255, 0, 0);   // Kırmızı nefes efekti
  delay(200);

  nefesEfekti(0, 255, 0);   // Yeşil nefes efekti
  delay(200);

  nefesEfekti(0, 0, 255);   // Mavi nefes efekti
  delay(200);

  // --- BÖLÜM 2: Renk Karışımları ile Nefes Döngüsü ---
  nefesEfekti(255, 255, 0); // Sarı (Kırmızı + Yeşil) nefes efekti
  delay(200);

  nefesEfekti(0, 255, 255); // Camgöbeği (Yeşil + Mavi) nefes efekti
  delay(200);

  nefesEfekti(255, 0, 255); // Mor (Kırmızı + Mavi) nefes efekti
  delay(200);

  // Bir sonraki loop() turu öncesinde kısa bir mola
  tumRenkleriKapat();
  delay(800);
}
