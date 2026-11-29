#include "config.h"
#include "actuators.h"
#include "sensors.h"
#include "music.h"
#include "device_network.h"
#include "mqtt.h"

void debugMode();

enum RiskLevel {
  RISK_NORMAL,
  RISK_ATTENTION,
  RISK_DANGER
};

static unsigned long lastSensorRead = 0;
static unsigned long lastActuatorPublish = 0;
static unsigned long lastButtonPublish = 0;

static unsigned long panicStableAt = 0;
static unsigned long muteStableAt = 0;
static bool panicReading = false;
static bool panicPressed = false;
static bool muteReading = false;
static bool mutePressed = false;
static const unsigned long PORTAL_COMBO_HOLD_MS = 2000;
static bool comboPressedActive = false;
static bool comboTriggered = false;
static unsigned long comboStartedAt = 0;

static RiskLevel currentRisk = RISK_NORMAL;
static int consecutiveDangerCount = 0;
static EnvironmentReadings latestReadings;
static EnvironmentReadings previousReadings;
static bool hasPreviousReadings = false;
static unsigned long lastReadingsAt = 0;
static RiskLevel lastPublishedRisk = RISK_NORMAL;

static const char* riskName(RiskLevel risk) {
  if (risk == RISK_DANGER) return "PERIGO";
  if (risk == RISK_ATTENTION) return "ATENCAO";
  return "NORMAL";
}

static void updateButtonStates() {
  bool panicNow = button1Pressed();
  bool muteNow = button2Pressed();

  if (panicNow != panicReading) {
    panicReading = panicNow;
    panicStableAt = millis();
  }

  if (muteNow != muteReading) {
    muteReading = muteNow;
    muteStableAt = millis();
  }

  unsigned long now = millis();

  if (panicNow == panicReading &&
      now - panicStableAt >= BUTTON_DEBOUNCE_MS &&
      panicPressed != panicReading) {
    panicPressed = panicReading;

    if (!panicPressed && !comboPressedActive) {
      bool nextPanic = !panicModeActive();
      setPanicMode(nextPanic);

      if (nextPanic) {
        turnOnLight(PIN_RED);
        startAlarm();
        controlFan(true);
        publishAlert("PANICO_ACIONADO");
      } else {
        stopAlarm();
        controlFan(false);
        publishAlert("RISCO_NORMALIZADO");
      }

      publishButtons(true, mutePressed);
      publishActuatorStates(nextPanic ? "PERIGO" : riskName(currentRisk));
    }
  }

  if (muteNow == muteReading &&
      now - muteStableAt >= BUTTON_DEBOUNCE_MS &&
      mutePressed != muteReading) {
    mutePressed = muteReading;

    if (!mutePressed && !comboPressedActive) {
      muteAlarmTemporarily(ALARM_MUTE_MS);
      publishAlert("ALARM_MUTED");
      publishButtons(panicPressed, true);
      publishActuatorStates(panicModeActive() ? "PERIGO" : riskName(currentRisk));
    }
  }

  if (panicPressed && mutePressed) {
    if (!comboPressedActive) {
      comboPressedActive = true;
      comboTriggered = false;
      comboStartedAt = now;
    } else if (!comboTriggered && now - comboStartedAt >= PORTAL_COMBO_HOLD_MS) {
      comboTriggered = true;
      turnOnLight(PIN_BLUE);
      resetAndStartNetworkConfigurationPortal();
    }
  } else if (!panicPressed && !mutePressed) {
    comboPressedActive = false;
    comboTriggered = false;
  }
}

static RiskLevel calculateRisk(
  const EnvironmentReadings& readings,
  const EnvironmentReadings& previous,
  bool hasPrevious,
  float dtSeconds
) {
  float ch4Rate = 0.0f;
  float co2Rate = 0.0f;

  if (hasPrevious && dtSeconds > 0.5f) {
    ch4Rate = (readings.ch4 - previous.ch4) / dtSeconds;
    co2Rate = (readings.co2 - previous.co2) / dtSeconds;
  }

  bool rapidCh4Danger = (readings.ch4 >= CH4_RATE_MIN_PPM && ch4Rate >= CH4_RATE_DANGER);
  bool rapidCo2Danger = (readings.co2 >= CO2_RATE_MIN_PPM && co2Rate >= CO2_RATE_DANGER);
  if ((readings.temperature_valid && readings.temperature >= TEMP_DANGER) ||
      readings.co2 >= CO2_DANGER ||
      readings.ch4 >= CH4_DANGER ||
      rapidCh4Danger ||
      rapidCo2Danger ||
      (USE_SMOKE_FOR_RISK && readings.smoke >= SMOKE_DANGER)) {
    return RISK_DANGER;
  }

  bool rapidCh4Warning = (readings.ch4 >= CH4_RATE_MIN_PPM && ch4Rate >= CH4_RATE_WARNING);
  bool rapidCo2Warning = (readings.co2 >= CO2_RATE_MIN_PPM && co2Rate >= CO2_RATE_WARNING);
  if ((readings.temperature_valid && readings.temperature >= TEMP_WARNING) ||
      readings.co2 >= CO2_WARNING ||
      readings.ch4 >= CH4_WARNING ||
      rapidCh4Warning ||
      rapidCo2Warning ||
      (USE_SMOKE_FOR_RISK && readings.smoke >= SMOKE_WARNING)) {
    return RISK_ATTENTION;
  }

  return RISK_NORMAL;
}

static void updateRiskOutputs(RiskLevel risk) {
  if (panicModeActive()) {
    turnOnLight(PIN_RED);
    startAlarm();
    controlFan(true);
    return;
  }

  if (risk == RISK_DANGER) {
    turnOnLight(PIN_RED);
    startAlarm();
    controlFan(true);
  } else if (risk == RISK_ATTENTION) {
    turnOnLight(PIN_BLUE);
    stopAlarm();

    if (!fanManualModeActive()) {
      controlFan(false);
    }
  } else {
    turnOnLight(PIN_GREEN);
    stopAlarm();

    if (!fanManualModeActive()) {
      controlFan(false);
    }
  }
}

void setup() {
  Serial.begin(115200);

  initializeActuators();

  bool forceCalibration = button2Pressed();
  if (forceCalibration) {
    turnOnLight(PIN_BLUE);
  }
  initializeSensors(forceCalibration);

  latestReadings = readAllSensors(false);
  previousReadings = latestReadings;
  hasPreviousReadings = true;
  lastReadingsAt = millis();

  if (initializeNetwork()) {
    initializeMQTT();
  }

  updateRiskOutputs(RISK_NORMAL);
  panicReading = button1Pressed();
  panicPressed = panicReading;
  muteReading = button2Pressed();
  mutePressed = muteReading;
  panicStableAt = millis();
  muteStableAt = millis();
}

void loop() {
  maintainNetwork();
  maintainMusic();

  if (networkConnected()) {
    maintainMQTT();
  }

  updateButtonStates();
  maintainAlarm();

  unsigned long now = millis();

  if (now - lastSensorRead >= SENSOR_INTERVAL_MS) {
    lastSensorRead = now;

    float dtSeconds = hasPreviousReadings ? (now - lastReadingsAt) / 1000.0f : 0.0f;
    latestReadings = readAllSensors(false);
    RiskLevel rawRisk = calculateRisk(latestReadings, previousReadings, hasPreviousReadings, dtSeconds);
    previousReadings = latestReadings;
    hasPreviousReadings = true;
    lastReadingsAt = now;
    RiskLevel nextRisk = rawRisk;

    if (rawRisk == RISK_DANGER) {
      consecutiveDangerCount++;
      if (consecutiveDangerCount < RISK_CONFIRMATION_COUNT && currentRisk != RISK_DANGER) {
        nextRisk = RISK_ATTENTION;
      }
    } else {
      consecutiveDangerCount = 0;
    }

    if (nextRisk != currentRisk) {
      if (nextRisk == RISK_DANGER) {
        publishAlert("GAS_CRITICO");
      } else if (nextRisk == RISK_ATTENTION) {
        publishAlert("GAS_ELEVADO");
      } else {
        publishAlert("RISCO_NORMALIZADO");
      }

      currentRisk = nextRisk;
    }

    updateRiskOutputs(currentRisk);
    publishTelemetry(latestReadings);
  }

  if (mqttConnected() && now - lastActuatorPublish >= MQTT_ACTUATOR_INTERVAL_MS) {
    lastActuatorPublish = now;

    if (panicModeActive()) {
      publishActuatorStates("PERIGO");
    } else {
      publishActuatorStates(riskName(currentRisk));
    }

    lastPublishedRisk = panicModeActive() ? RISK_DANGER : currentRisk;
  }

  if (now - lastButtonPublish >= 30000) {
    lastButtonPublish = now;
    publishButtons(panicPressed, mutePressed);
  }
}

void debugMode() {
  readAllSensors(true);
}