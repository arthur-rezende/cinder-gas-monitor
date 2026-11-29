#pragma once
#include <Arduino.h>

// ======== Pinos de Saída (Atuadores) =========
const int PIN_RED    = 21;
const int PIN_GREEN  = 19;
const int PIN_BLUE   = 18;
const int PIN_BUZZER = 15;
const int PIN_RELE   = 25;

// ======== Pinos de Entrada =========
const int PIN_BTN_1  = 16; // Aciona o Modo de Teste
const int PIN_BTN_2  = 17; // Silencia a música

// ======== Pinos de Sensores =========
const int PIN_ONE_WIRE = 4;  // DS18B20
const int PIN_MQ4      = 34; // Gases Combustíveis
const int PIN_MQ135    = 35; // Qualidade do Ar

// ======== Parâmetros de Hardware ADC =========
#define BOARD_NAME "ESP-32"
#define VOLTAGE_RESOLUTION 3.3
#define ADC_BIT_RESOLUTION 12

// Fatores de ar limpo
#define RATIO_MQ135_CLEAN_AIR 3.6
#define RATIO_MQ4_CLEAN_AIR   4.4

// ======== Limiares de Alerta e Perigo =========
const float TEMP_WARNING = 35.0;
const float TEMP_DANGER = 45.0;

const float CO2_WARNING = 800.0;
const float CO2_DANGER = 1500.0;

const float CH4_WARNING = 200.0;
const float CH4_DANGER = 800.0;

const float SMOKE_WARNING = 100.0;
const float SMOKE_DANGER = 500.0;
// A curva de fumaça do MQ-4 (expoente -8.308) é muito instável e gera falsos positivos.
// Mantenha false para usar apenas CH4, CO2 e Temperatura no cálculo de risco.
const bool USE_SMOKE_FOR_RISK = false;

// ======== Taxa de Variação (ppm/s) =========
// Detecta subida rápida de gás antes mesmo de atingir o teto fixo.
const float CH4_RATE_WARNING = 15.0;   // +15 ppm/s (~+75 ppm em 5s)
const float CH4_RATE_DANGER  = 40.0;   // +40 ppm/s (~+200 ppm em 5s)
const float CH4_RATE_MIN_PPM = 50.0;   // Piso mínimo para ignorar ruído em ar limpo

const float CO2_RATE_WARNING = 40.0;   // +40 ppm/s (~+200 ppm em 5s)
const float CO2_RATE_DANGER  = 100.0;  // +100 ppm/s (~+500 ppm em 5s)
const float CO2_RATE_MIN_PPM = 550.0;  // Piso mínimo acima do baseline (400 ppm)

// ======== Estabilidade de Leitura e Risco =========
const int MQ_READ_SAMPLES = 15;              // Amostras por leitura (média aparada)
const unsigned long MQ_SAMPLE_DELAY_MS = 2;  // Intervalo entre amostras ADC (ms)
const int MQ_CALIBRATION_SAMPLES = 20;       // Amostras na calibração de R0
const unsigned long MQ_CALIBRATION_DELAY_MS = 25;
const float MQ_MAX_PPM = 10000.0;            // Teto para evitar valores absurdos/JSON inválido
const int RISK_CONFIRMATION_COUNT = 2;       // Leituras seguidas de PERIGO para confirmar alarme

const unsigned long ALARM_MUTE_MS = 60000;
const unsigned long SENSOR_INTERVAL_MS = 5000;
const unsigned long BUTTON_DEBOUNCE_MS = 50;
const unsigned long MQTT_ACTUATOR_INTERVAL_MS = 5000;