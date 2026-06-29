#include <Wire.h>
#include <Adafruit_AMG88xx.h>

Adafruit_AMG88xx amg;

float pixels[AMG88xx_PIXEL_ARRAY_SIZE];

void setup() {
  Serial.begin(115200);
  while (!Serial);   // Wait for Serial (Mega safe)

  Serial.println("AMG8833 Diagnostic Test Starting...");

  Wire.begin();   // Explicit I2C start (important on Mega)

  // Try default address 0x69
  if (!amg.begin(0x69)) {
    Serial.println("Sensor not found at 0x69.");
    Serial.println("Trying address 0x68...");

    if (!amg.begin(0x68)) {
      Serial.println("ERROR: Could not find AMG8833 at 0x69 or 0x68.");
      Serial.println("Check wiring and power.");
      while (1);
    }
  }

  Serial.println("AMG8833 Found!");
  Serial.println("Initializing...");
  delay(500);
}

void loop() {

  Serial.println("Internal Thermistor:");
  Serial.print(amg.readThermistor());
  Serial.println(" C");

  amg.readPixels(pixels);

  Serial.println("8x8 Pixel Temperature Grid (C):");

  for (int i = 0; i < 64; i++) {
    Serial.print(pixels[i]);
    Serial.print("  ");

    if ((i + 1) % 8 == 0) {
      Serial.println();
    }
  }

  Serial.println("-------------------------------");
  delay(1000);
}