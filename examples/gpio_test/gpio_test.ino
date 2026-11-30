/*
 * deneyap-sim GPIO referans testi
 *
 * Bu sketch hem FİZİKSEL kartta hem de simülatörde çalıştırılır.
 * Fiziksel karttaki seri çıktı "doğru cevap" (referans) kabul edilir;
 * simülatör aynı çıktıyı ve LED/buton davranışını üretmelidir.
 *
 * Seri Port Ekranı: 115200 baud
 */

#ifndef RGBLED
#define RGBLED 46   // varsayım: kart çekirdeği tanımlamıyorsa
#define RGBLED_GUESS 1
#endif

#ifndef GPKEY
#define GPKEY 0     // varsayım: kart çekirdeği tanımlamıyorsa
#define GPKEY_GUESS 1
#endif

static void setRgb(uint8_t r, uint8_t g, uint8_t b) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 3
  rgbLedWrite(RGBLED, r, g, b);
#else
  neopixelWrite(RGBLED, r, g, b);
#endif
}

void setup() {
  Serial.begin(115200);
  delay(1500);

  Serial.println();
  Serial.println("=== deneyap-sim GPIO testi ===");
#ifdef ARDUINO_BOARD
  Serial.printf("Kart (ARDUINO_BOARD): %s\n", ARDUINO_BOARD);
#endif
#ifdef ARDUINO_VARIANT
  Serial.printf("Varyant: %s\n", ARDUINO_VARIANT);
#endif
#ifdef ESP_ARDUINO_VERSION_MAJOR
  Serial.printf("arduino-esp32: %d.%d.%d\n", ESP_ARDUINO_VERSION_MAJOR,
                ESP_ARDUINO_VERSION_MINOR, ESP_ARDUINO_VERSION_PATCH);
#endif
  Serial.printf("Chip: %s rev%d, flash %u MB, PSRAM %u B\n", ESP.getChipModel(),
                ESP.getChipRevision(), ESP.getFlashChipSize() / (1024 * 1024),
                ESP.getPsramSize());

#ifdef RGBLED_GUESS
  Serial.printf("RGBLED = %d (TAHMIN - cekirdek tanimlamiyor)\n", RGBLED);
#else
  Serial.printf("RGBLED = %d (cekirdekten)\n", RGBLED);
#endif
#ifdef GPKEY_GUESS
  Serial.printf("GPKEY  = %d (TAHMIN - cekirdek tanimlamiyor)\n", GPKEY);
#else
  Serial.printf("GPKEY  = %d (cekirdekten)\n", GPKEY);
#endif
#ifdef LED_BUILTIN
  Serial.printf("LED_BUILTIN = %d\n", LED_BUILTIN);
#endif

  pinMode(GPKEY, INPUT_PULLUP);
  Serial.println("Hazir. Butona basip birakin; LED renk degistirecek.");
}

void loop() {
  static const uint8_t colors[][3] = {
      {32, 0, 0}, {0, 32, 0}, {0, 0, 32}, {32, 32, 32}, {0, 0, 0}};
  static int idx = 0;
  static int last = HIGH;

  int now = digitalRead(GPKEY);
  if (now != last) {
    Serial.printf("[%lu ms] GPKEY: %s\n", millis(), now == LOW ? "BASILDI" : "BIRAKILDI");
    if (now == LOW) {
      idx = (idx + 1) % 5;
      setRgb(colors[idx][0], colors[idx][1], colors[idx][2]);
      Serial.printf("RGB -> (%d,%d,%d)\n", colors[idx][0], colors[idx][1], colors[idx][2]);
    }
    last = now;
  }
  delay(20);
}
