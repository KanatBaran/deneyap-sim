/*
 * Deneyap 101 - Proje 004: Sihirli Düğme (GPKEY Kontrolü)
 * Donanım : Deneyap Kart v2 Type-C (Ekstra donanım gerekmez)
 * Konu    : Dijital giriş okuma (digitalRead) ve if-else ile ters mantıklı açma/kapama
 */

#include "deneyap.h"

constexpr uint8_t PARLAKLIK = 150;      // 0-255 arası güvenli LED parlaklık değeri
constexpr int DONGU_GECIKME_MS = 20;    // Okuma döngüsü için kısa bekleme süresi

void rgbAc() {
  // GPKEY basılı değilken (HIGH) dahili RGB LED'i açar
  neopixelWrite(RGBLED, 0, PARLAKLIK, 0);
}

void tumRenkleriKapat() {
  // GPKEY basılıyken (LOW) dahili RGB LED'i kapatır
  neopixelWrite(RGBLED, 0, 0, 0);
}

void setup() {
  // Kart üzerindeki dahili GPKEY butonunu giriş (INPUT) olarak ayarlıyoruz
  pinMode(GPKEY, INPUT);

  // Başlangıçta dahili RGB LED'i açık duruma getiriyoruz
  rgbAc();
}

void loop() {
  // GPKEY butonunun anlık durumunu okuyoruz
  // (Dahili buton pull-up yapısında olduğu için basıldığında LOW, bırakıldığında HIGH okunur)
  int butonDurumu = digitalRead(GPKEY);

  if (butonDurumu == LOW) {
    // Buton basılıyken (LOW) LED'i kapat
    tumRenkleriKapat();
  } else {
    // Buton basılı değilken (HIGH) LED'i aç
    rgbAc();
  }

  delay(DONGU_GECIKME_MS);
}
