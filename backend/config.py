# Configurações MQTT, PostgreSQL, dashboard e retenção.
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _get(nome: str, padrao: str | None = None) -> str | None:
    valor = os.getenv(nome)
    if valor is not None:
        return valor
    try:
        import streamlit as st
        if nome in st.secrets:
            return str(st.secrets[nome])
    except Exception:
        pass
    return padrao


def _float(nome: str, padrao: float) -> float:
    return float(_get(nome, str(padrao)))


# PostgreSQL
DATABASE_URL = _get("DATABASE_URL")
PERSIST_INTERVAL_S = int(_get("PERSIST_INTERVAL_S", "0"))
RETENCAO_MEDICOES_DIAS = int(_get("RETENCAO_MEDICOES_DIAS", "90"))
MAX_PONTOS_DASHBOARD = int(_get("MAX_PONTOS_DASHBOARD", "20000"))

# Broker
MQTT_HOST = _get("MQTT_HOST", "broker.hivemq.com")
MQTT_PORT = int(_get("MQTT_PORT", "1883"))
MQTT_USER = _get("MQTT_USER") or None
MQTT_PASSWORD = _get("MQTT_PASSWORD") or None

# Tópicos
MQTT_BASE_TOPIC = _get("MQTT_BASE_TOPIC", "cinder")
DEVICE_ID = _get("DEVICE_ID", "esp32")

# Compatibilidade com a configuração anterior em memória
MAX_LEITURAS = int(_get("MAX_LEITURAS", "720"))
MAX_ALERTAS = int(_get("MAX_ALERTAS", "100"))

# Dashboard
DASHBOARD_REFRESH_S = int(_get("DASHBOARD_REFRESH_S", "5"))
TELEMETRIA_TIMEOUT_S = int(_get("TELEMETRIA_TIMEOUT_S", "20"))

# Limiares: cópia de firmware/firmware_device/config.h.
# Quem decide o risco é o firmware.
LIMIARES = {
    "temperature": {"atencao": _float("TEMP_WARNING", 35.0), "perigo": _float("TEMP_DANGER", 45.0)},
    "co2": {"atencao": _float("CO2_WARNING", 800.0), "perigo": _float("CO2_DANGER", 1500.0)},
    "ch4": {"atencao": _float("CH4_WARNING", 200.0), "perigo": _float("CH4_DANGER", 800.0)},
    "smoke": {"atencao": _float("SMOKE_WARNING", 100.0), "perigo": _float("SMOKE_DANGER", 500.0)},
}
PONTOS_DASHBOARD = int(
    _get("MAX_PONTOS_DASHBOARD", "20000")
)