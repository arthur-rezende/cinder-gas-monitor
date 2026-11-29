from backend.data.repository import MemoryRepository
from backend.ingestor.handlers import make_handlers


def test_handlers_telemetry_actuators_alerts_buttons():
    repo = MemoryRepository()
    handlers = make_handlers(repo)

    assert set(handlers.keys()) == {"telemetry", "actuators", "alerts", "buttons"}

    handlers["telemetry"]("esp32", {"ch4": 210.5, "co2": 850.0, "temperature": 28.4, "temperature_valid": True})
    ultima = repo.ultima_leitura("esp32")
    assert ultima is not None
    assert ultima.ch4 == 210.5
    assert ultima.co2 == 850.0
    assert ultima.temperature == 28.4

    handlers["actuators"]("esp32", {"risk": "ATENCAO", "fan": "OFF", "fan_mode": "AUTO", "connection": "ONLINE"})
    estado = repo.estado_atual("esp32")
    assert estado["risk"] == "ATENCAO"
    assert estado["connection"] == "ONLINE"

    handlers["alerts"]("esp32", {"type": "GAS_ELEVADO"})
    handlers["alerts"]("esp32", {})
    eventos = repo.ultimos_eventos("esp32")
    assert [e.tipo for e in eventos] == ["DESCONHECIDO", "GAS_ELEVADO"]

    handlers["buttons"]("esp32", {"panic": "RELEASED", "mute": "PRESSED"})
    botoes = repo.botoes_atuais("esp32")
    assert botoes["panic"] == "RELEASED"
    assert botoes["mute"] == "PRESSED"
