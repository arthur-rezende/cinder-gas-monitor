from types import SimpleNamespace
from unittest.mock import MagicMock

import paho.mqtt.client as mqtt

from backend.ingestor.mqtt_client import CinderMQTTClient


def _msg(topic: str, payload: bytes) -> SimpleNamespace:
    return SimpleNamespace(topic=topic, payload=payload)


def test_on_message_despacha_json_para_handler():
    cliente = CinderMQTTClient("localhost")
    recebidos: list[tuple[str, dict]] = []
    cliente.register("telemetry", lambda dev, data: recebidos.append((dev, data)))

    cliente._on_message(None, None, _msg("cinder/esp32/telemetry", b'{"ch4": 12.5}'))
    assert recebidos == [("esp32", {"ch4": 12.5})]


def test_on_message_payload_texto_puro_e_escalar():
    cliente = CinderMQTTClient("localhost")
    recebidos: list[tuple[str, dict]] = []
    cliente.register("alerts", lambda dev, data: recebidos.append((dev, data)))

    cliente._on_message(None, None, _msg("cinder/esp32/alerts", b"TEXTO_PURO"))
    cliente._on_message(None, None, _msg("cinder/esp32/alerts", b"123"))

    assert recebidos == [
        ("esp32", {"valor": "TEXTO_PURO"}),
        ("esp32", {"valor": 123}),
    ]


def test_on_message_ignora_topico_invalido_e_tipo_sem_handler():
    cliente = CinderMQTTClient("localhost")
    chamado = MagicMock()
    cliente.register("telemetry", chamado)

    cliente._on_message(None, None, _msg("cinder/esp32/extra/invalido", b"{}"))
    cliente._on_message(None, None, _msg("cinder/esp32/desconhecido", b"{}"))

    chamado.assert_not_called()


def test_on_message_captura_excecao_no_handler():
    cliente = CinderMQTTClient("localhost")

    def boom(dev: str, data: dict) -> None:
        raise RuntimeError("erro simulado")

    cliente.register("telemetry", boom)
    # Não deve propagar exceção
    cliente._on_message(None, None, _msg("cinder/esp32/telemetry", b'{"ch4": 1}'))


def test_on_connect_assina_topicos_registrados():
    cliente = CinderMQTTClient("localhost", base_topic="cinder")
    cliente.register("telemetry", lambda d, p: None)
    cliente.register("buttons", lambda d, p: None)

    mock_client = MagicMock()
    reason_ok = SimpleNamespace(is_failure=False)
    cliente._on_connect(mock_client, None, None, reason_ok, None)

    mock_client.subscribe.assert_any_call("cinder/+/telemetry", qos=1)
    mock_client.subscribe.assert_any_call("cinder/+/buttons", qos=1)
    assert mock_client.subscribe.call_count == 2


def test_on_connect_nao_assina_quando_falha():
    cliente = CinderMQTTClient("localhost")
    cliente.register("telemetry", lambda d, p: None)

    mock_client = MagicMock()
    reason_fail = SimpleNamespace(is_failure=True)
    cliente._on_connect(mock_client, None, None, reason_fail, None)

    mock_client.subscribe.assert_not_called()


def test_publish_command_usa_topico_e_qos_corretos():
    cliente = CinderMQTTClient("localhost", base_topic="cinder")
    cliente.client.publish = MagicMock(return_value=SimpleNamespace(rc=mqtt.MQTT_ERR_SUCCESS))

    ok = cliente.publish_command("esp32", "panic", "ATIVAR")

    assert ok is True
    cliente.client.publish.assert_called_once_with("cinder/esp32/commands/panic", "ATIVAR", qos=1)
