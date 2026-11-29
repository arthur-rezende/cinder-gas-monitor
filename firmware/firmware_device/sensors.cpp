#include "sensors.h"
#include "config.h"
#include <OneWire.h>
#include <DallasTemperature.h>
#include <MQUnifiedsensor.h>
#include <Preferences.h>

static Preferences sensorPrefs;
static const char* PREFS_NAMESPACE = "cinder";
static const char* KEY_R0_MQ135 = "r0_mq135";
static const char* KEY_R0_MQ4 = "r0_mq4";

static OneWire oneWire(PIN_ONE_WIRE);
static DallasTemperature sensors(&oneWire);

static MQUnifiedsensor MQ135(
  BOARD_NAME,
  VOLTAGE_RESOLUTION,
  ADC_BIT_RESOLUTION,
  PIN_MQ135,
  "MQ-135"
);

static MQUnifiedsensor MQ4(
  BOARD_NAME,
  VOLTAGE_RESOLUTION,
  ADC_BIT_RESOLUTION,
  PIN_MQ4,
  "MQ-4"
);

static float readFilteredVoltage(int pin) {
  int minVal = 4096;
  int maxVal = -1;
  long sum = 0;

  for (int i = 0; i < MQ_READ_SAMPLES; i++) {
    int raw = analogRead(pin);
    sum += raw;
    if (raw < minVal) minVal = raw;
    if (raw > maxVal) maxVal = raw;
    if (MQ_SAMPLE_DELAY_MS > 0 && i + 1 < MQ_READ_SAMPLES) {
      delay(MQ_SAMPLE_DELAY_MS);
    }
  }

  float avgRaw;
  if (MQ_READ_SAMPLES > 2) {
    avgRaw = static_cast<float>(sum - minVal - maxVal) / (MQ_READ_SAMPLES - 2);
  } else {
    avgRaw = static_cast<float>(sum) / MQ_READ_SAMPLES;
  }

  const float maxAdc = static_cast<float>((1 << ADC_BIT_RESOLUTION) - 1);
  return (avgRaw * VOLTAGE_RESOLUTION) / maxAdc;
}

static float sanitizePPM(float value) {
  if (isnan(value) || value < 0.0f) {
    return 0.0f;
  }
  if (isinf(value) || value > MQ_MAX_PPM) {
    return MQ_MAX_PPM;
  }
  return value;
}

static bool isValidR0(float value) {
  return !isnan(value) && !isinf(value) && value > 0.0f;
}

static bool loadSavedR0(float& r0MQ135, float& r0MQ4) {
  sensorPrefs.begin(PREFS_NAMESPACE, true);
  r0MQ135 = sensorPrefs.getFloat(KEY_R0_MQ135, -1.0f);
  r0MQ4 = sensorPrefs.getFloat(KEY_R0_MQ4, -1.0f);
  sensorPrefs.end();

  return isValidR0(r0MQ135) && isValidR0(r0MQ4);
}

static void saveR0(float r0MQ135, float r0MQ4) {
  sensorPrefs.begin(PREFS_NAMESPACE, false);
  sensorPrefs.putFloat(KEY_R0_MQ135, r0MQ135);
  sensorPrefs.putFloat(KEY_R0_MQ4, r0MQ4);
  sensorPrefs.end();
  Serial.printf("Saved R0 to flash: MQ-135 = %.2f, MQ-4 = %.2f\n", r0MQ135, r0MQ4);
}

static bool calibrateSingleSensor(MQUnifiedsensor& sensor, int pin, float cleanAirRatio, float fallbackR0, const char* name) {
  float r0Sum = 0.0f;
  int validCount = 0;

  for (int i = 0; i < MQ_CALIBRATION_SAMPLES; i++) {
    float voltage = readFilteredVoltage(pin);
    sensor.externalADCUpdate(voltage);
    float r0 = sensor.calibrate(cleanAirRatio);

    if (isValidR0(r0)) {
      r0Sum += r0;
      validCount++;
    }
    delay(MQ_CALIBRATION_DELAY_MS);
  }

  if (validCount > 0) {
    float r0Avg = r0Sum / validCount;
    sensor.setR0(r0Avg);
    Serial.printf("%s calibrated (R0 = %.2f, %d/%d valid samples).\n", name, r0Avg, validCount, MQ_CALIBRATION_SAMPLES);
    return true;
  }

  sensor.setR0(fallbackR0);
  Serial.printf("[WARNING] %s calibration failed. Using fallback R0 = %.2f.\n", name, fallbackR0);
  return false;
}

void initializeSensors(bool forceCalibration) {
  sensors.begin();

  MQ135.setRegressionMethod(1);
  MQ135.setA(110.47);
  MQ135.setB(-2.862);
  MQ135.init();

  MQ4.setRegressionMethod(1);
  MQ4.setA(1012.7);
  MQ4.setB(-2.786);
  MQ4.init();

  float savedMQ135 = -1.0f;
  float savedMQ4 = -1.0f;

  if (!forceCalibration && loadSavedR0(savedMQ135, savedMQ4)) {
    MQ135.setR0(savedMQ135);
    MQ4.setR0(savedMQ4);
    Serial.printf("Loaded saved R0 from flash: MQ-135 = %.2f, MQ-4 = %.2f\n", savedMQ135, savedMQ4);
    return;
  }

  calibrateMQSensors();
}

void calibrateMQSensors() {
  Serial.println("Calibrating MQ sensors in clean air...");

  MQ135.setRegressionMethod(1);
  MQ135.setA(110.47);
  MQ135.setB(-2.862);
  MQ135.init();
  bool okMQ135 = calibrateSingleSensor(MQ135, PIN_MQ135, RATIO_MQ135_CLEAN_AIR, 10.0f, "MQ-135");

  MQ4.setRegressionMethod(1);
  MQ4.setA(1012.7);
  MQ4.setB(-2.786);
  MQ4.init();
  bool okMQ4 = calibrateSingleSensor(MQ4, PIN_MQ4, RATIO_MQ4_CLEAN_AIR, 10.0f, "MQ-4");

  if (okMQ135 && okMQ4) {
    saveR0(MQ135.getR0(), MQ4.getR0());
  } else {
    Serial.println("[WARNING] Skipping flash save because one or more MQ sensors failed calibration.");
  }
}

int countTemperatureDevices() {
  return sensors.getDeviceCount();
}

float readTemperature(bool printSerial) {
  sensors.requestTemperatures();
  float currentTemp = sensors.getTempCByIndex(0);

  if (printSerial) {
    Serial.print("1. 1-Wire Bus (Devices): ");
    Serial.println(sensors.getDeviceCount());
    Serial.print("   Temperature read: ");

    if (currentTemp == DEVICE_DISCONNECTED_C) {
      Serial.println("ERROR (-127 C / Disconnected)");
    } else {
      Serial.printf("%.2f °C\n", currentTemp);
    }
  }

  return currentTemp;
}

EnvironmentReadings readAllSensors(bool printSerial) {
  EnvironmentReadings readings;

  readings.temperature = readTemperature(printSerial);
  readings.temperature_valid = (readings.temperature != DEVICE_DISCONNECTED_C);

  float voltageMQ135 = readFilteredVoltage(PIN_MQ135);
  MQ135.externalADCUpdate(voltageMQ135);
  MQ135.setRegressionMethod(1);
  readings.voltage_mq135 = voltageMQ135;

  MQ135.setA(110.47); MQ135.setB(-2.862);
  readings.co2 = sanitizePPM(400.0f + sanitizePPM(MQ135.readSensor()));

  MQ135.setA(605.18); MQ135.setB(-3.937);
  readings.co_mq135 = sanitizePPM(MQ135.readSensor());

  MQ135.setA(77.255); MQ135.setB(-3.18);
  readings.alcohol = sanitizePPM(MQ135.readSensor());

  MQ135.setA(102.2); MQ135.setB(-2.473);
  readings.nh4 = sanitizePPM(MQ135.readSensor());

  MQ135.setA(44.947); MQ135.setB(-3.445);
  readings.toluene = sanitizePPM(MQ135.readSensor());

  MQ135.setA(34.668); MQ135.setB(-3.369);
  readings.acetone = sanitizePPM(MQ135.readSensor());

  float voltageMQ4 = readFilteredVoltage(PIN_MQ4);
  MQ4.externalADCUpdate(voltageMQ4);
  MQ4.setRegressionMethod(1);
  readings.voltage_mq4 = voltageMQ4;

  MQ4.setA(1012.7); MQ4.setB(-2.786);
  readings.ch4 = sanitizePPM(MQ4.readSensor());

  MQ4.setA(3811.9); MQ4.setB(-3.113);
  readings.lpg = sanitizePPM(MQ4.readSensor());

  MQ4.setA(658.71); MQ4.setB(-2.168);
  readings.propane = sanitizePPM(MQ4.readSensor());

  MQ4.setA(987.99); MQ4.setB(-2.162);
  readings.h2 = sanitizePPM(MQ4.readSensor());

  MQ4.setA(30000000); MQ4.setB(-8.308);
  readings.smoke = sanitizePPM(MQ4.readSensor());

  if (printSerial) {
    Serial.println("\n================ GAS READINGS (PPM) ================");
    Serial.printf("--- [MQ-135 | Pin %d] Voltage: %.2f V ---\n", PIN_MQ135, readings.voltage_mq135);
    Serial.printf("CO2: %.2f ppm | CO: %.2f ppm\n", readings.co2, readings.co_mq135);
    Serial.printf("Alcohol: %.2f ppm | Ammonia: %.2f ppm\n", readings.alcohol, readings.nh4);
    Serial.printf("Toluene: %.2f ppm | Acetone: %.2f ppm\n", readings.toluene, readings.acetone);

    Serial.printf("\n--- [MQ-4 | Pin %d] Voltage: %.2f V ---\n", PIN_MQ4, readings.voltage_mq4);
    Serial.printf("Methane (CH4): %.2f ppm | LPG: %.2f ppm\n", readings.ch4, readings.lpg);
    Serial.printf("Propane: %.2f ppm | Hydrogen: %.2f ppm\n", readings.propane, readings.h2);
    Serial.printf("Smoke: %.2f ppm\n", readings.smoke);
    Serial.println("====================================================\n");
  }

  return readings;
}