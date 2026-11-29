from datetime import datetime

from backend.models import EstadoAtuadores, EstadoBotoes, Evento, Leitura


def test_leitura_campos_padrao_e_extras():
    leitura = Leitura(
        device_id="esp32",
        temperature=26.5,
        temperature_valid=True,
        ch4=12.4,
        co2=415.0,
        campo_futuro=99.9,
    )
    assert leitura.device_id == "esp32"
    assert leitura.temperature == 26.5
    assert leitura.ch4 == 12.4
    assert leitura.co2 == 415.0
    assert leitura.smoke is None
    assert leitura.campo_futuro == 99.9
    assert isinstance(leitura.recebido_em, datetime)


def test_estado_atuadores_ignora_updated_e_aceita_parcial():
    parcial = EstadoAtuadores(connection="OFFLINE", updated=True)
    dumped = parcial.model_dump(exclude_none=True)
    assert dumped == {"connection": "OFFLINE"}


def test_estado_atuadores_preserva_panic_false():
    estado = EstadoAtuadores(risk="NORMAL", panic=False, fan="OFF")
    dumped = estado.model_dump(exclude_none=True)
    assert dumped["panic"] is False
    assert dumped["risk"] == "NORMAL"


def test_evento_criacao():
    evento = Evento(device_id="esp32", tipo="GAS_CRITICO")
    assert evento.device_id == "esp32"
    assert evento.tipo == "GAS_CRITICO"
    assert isinstance(evento.recebido_em, datetime)


def test_estado_botoes_ignora_extras():
    botoes = EstadoBotoes(panic="PRESSED", mute="RELEASED", ignorado="x")
    dumped = botoes.model_dump(exclude_none=True)
    assert dumped["panic"] == "PRESSED"
    assert dumped["mute"] == "RELEASED"
    assert "ignorado" not in dumped
