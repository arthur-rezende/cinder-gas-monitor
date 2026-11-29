#include "mqtt.h"
#include "config.h"
#include "device_network.h"
#include "actuators.h"
#include <WiFi.h>
#include <PubSubClient.h>

static WiFiClient wifiClient;
static PubSubClient mqtt(wifiClient);

static bool fanManualMode = false;
static bool panicMode = false;
static bool fanState = false;
static unsigned long lastMQTTAttempt = 0;
static String configuredMQTTHost;
static String configuredMQTTUser;
static String configuredMQTTPass;
static String configuredDeviceId;
static String clientId;
static String topicTelemetry;
static String topicActuators;
static String topicAlerts;
static String topicButtons;
static String topicCommandsPrefix;
static String topicCommandsSub;

static void refreshTopics() {
  configuredDeviceId = getDeviceId();
  String base = "cinder/" + configuredDeviceId;
  topicTelemetry = base + "/telemetry";
  topicActuators = base + "/actuators";
  topicAlerts = base + "/alerts";
  topicButtons = base + "/buttons";
  topicCommandsPrefix = base + "/commands/";
  topicCommandsSub = base + "/commands/#";

  uint64_t mac = ESP.getEfuseMac();
  char suffix[6];
  snprintf(suffix, sizeof(suffix), "%04X", static_cast<uint16_t>(mac & 0xFFFF));
  clientId = "cinder-" + configuredDeviceId + "-" + String(suffix);
}

static String readPayload(byte* payload, unsigned int length) {
  String value;
  value.reserve(length);

  for (unsigned int i = 0; i < length; i++) {
    value += (char)payload[i];
  }

  value.trim();
  return value;
}

static void mqttCallback(char* topic, byte* payload, unsigned int length) {
  String topicText(topic);
  String command = readPayload(payload, length);

  if (topicText == topicCommandsPrefix + "mute") {
    if (command == "SILENCIAR") {
      setAlarmMuted(true);
    } else if (command == "REATIVAR") {
      setAlarmMuted(false);
    }
  } else if (topicText == topicCommandsPrefix + "fan") {
    if (command == "LIGAR") {
      fanManualMode = true;
      fanState = true;
      controlFan(true);
    } else if (command == "DESLIGAR") {
      fanManualMode = true;
      fanState = false;
      controlFan(false);
    } else if (command == "AUTO") {
      fanManualMode = false;
    }
  } else if (topicText == topicCommandsPrefix + "panic") {
    if (command == "ATIVAR") {
      panicMode = true;
      fanManualMode = true;
      fanState = true;
      turnOnLight(PIN_RED);
      controlFan(true);
      startAlarm();
      publishAlert("PANICO_ACIONADO");
    } else if (command == "DESATIVAR") {
      panicMode = false;
      fanManualMode = false;
      fanState = false;
      stopAlarm();
      controlFan(false);
      publishAlert("RISCO_NORMALIZADO");
    }
  } else if (topicText == topicCommandsPrefix + "calibrate") {
    if (command == "CALIBRAR") {
      calibrateMQSensors();
    }
  }

  mqtt.publish(topicActuators.c_str(), "{\"updated\":true}", true);
}

static bool connectMQTT() {
  if (!networkConnected()) {
    return false;
  }

  refreshTopics();
  configuredMQTTHost = getMQTTHost();
  configuredMQTTUser = getMQTTUser();
  configuredMQTTPass = getMQTTPassword();

  mqtt.setServer(configuredMQTTHost.c_str(), getMQTTPort());
  mqtt.setCallback(mqttCallback);
  mqtt.setBufferSize(512);

  bool connected = false;
  if (configuredMQTTUser.length() > 0) {
    connected = mqtt.connect(
      clientId.c_str(),
      configuredMQTTUser.c_str(),
      configuredMQTTPass.c_str(),
      topicActuators.c_str(),
      1,
      true,
      "{\"connection\":\"OFFLINE\"}"
    );
  } else {
    connected = mqtt.connect(
      clientId.c_str(),
      topicActuators.c_str(),
      1,
      true,
      "{\"connection\":\"OFFLINE\"}"
    );
  }

  if (!connected) {
    return false;
  }

  mqtt.subscribe(topicCommandsSub.c_str(), 1);
  mqtt.publish(topicActuators.c_str(), "{\"connection\":\"ONLINE\"}", true);
  return true;
}

void initializeMQTT() {
  lastMQTTAttempt = 0;
  connectMQTT();
}

void maintainMQTT() {
  if (mqtt.connected()) {
    mqtt.loop();
    return;
  }

  unsigned long now = millis();
  if (now - lastMQTTAttempt >= 5000) {
    lastMQTTAttempt = now;
    connectMQTT();
  }
}

bool mqttConnected() {
  return mqtt.connected();
}

bool panicModeActive() {
  return panicMode;
}

void setPanicMode(bool active) {
  panicMode = active;
  if (!active) {
    fanManualMode = false;
    fanState = false;
  }
}

bool fanManualModeActive() {
  return fanManualMode;
}

void publishTelemetry(const EnvironmentReadings& readings) {
  if (!mqttConnected()) {
    return;
  }

  char payload[512];
  snprintf(
    payload, sizeof(payload),
    "{\"temperature\":%.2f,\"temperature_valid\":%s,"
    "\"voltage_mq135\":%.2f,\"co2\":%.2f,\"co_mq135\":%.2f,"
    "\"alcohol\":%.2f,\"nh4\":%.2f,\"toluene\":%.2f,"
    "\"acetone\":%.2f,\"voltage_mq4\":%.2f,\"ch4\":%.2f,"
    "\"lpg\":%.2f,\"propane\":%.2f,\"h2\":%.2f,\"smoke\":%.2f}",
    readings.temperature,
    readings.temperature_valid ? "true" : "false",
    readings.voltage_mq135, readings.co2, readings.co_mq135,
    readings.alcohol, readings.nh4, readings.toluene, readings.acetone,
    readings.voltage_mq4, readings.ch4, readings.lpg, readings.propane,
    readings.h2, readings.smoke
  );

  mqtt.publish(topicTelemetry.c_str(), payload, false);
}

void publishButtons(bool panicPressed, bool mutePressed) {
  if (!mqttConnected()) {
    return;
  }

  char payload[128];
  snprintf(payload, sizeof(payload),
    "{\"panic\":\"%s\",\"mute\":\"%s\"}",
    panicPressed ? "PRESSED" : "RELEASED",
    mutePressed ? "PRESSED" : "RELEASED"
  );

  mqtt.publish(topicButtons.c_str(), payload, false);
}

void publishActuatorStates(const char* risk) {
  if (!mqttConnected()) {
    return;
  }

  char payload[256];
  snprintf(payload, sizeof(payload),
    "{\"risk\":\"%s\",\"green_led\":\"%s\","
    "\"yellow_led\":\"%s\",\"red_led\":\"%s\","
    "\"buzzer\":\"%s\",\"fan\":\"%s\","
    "\"fan_mode\":\"%s\",\"panic\":%s,\"connection\":\"ONLINE\"}",
    risk,
    strcmp(risk, "NORMAL") == 0 ? "ON" : "OFF",
    strcmp(risk, "ATENCAO") == 0 ? "ON" : "OFF",
    strcmp(risk, "PERIGO") == 0 ? "ON" : "OFF",
    alarmIsMuted() ? "OFF" : "ON",
    fanIsOn() ? "ON" : "OFF",
    fanManualMode ? "MANUAL" : "AUTO",
    panicMode ? "true" : "false"
  );

  mqtt.publish(topicActuators.c_str(), payload, true);
}

void publishAlert(const char* alertType) {
  if (!mqttConnected()) {
    return;
  }

  char payload[128];
  snprintf(payload, sizeof(payload), "{\"type\":\"%s\"}", alertType);
  mqtt.publish(topicAlerts.c_str(), payload, false);
}
