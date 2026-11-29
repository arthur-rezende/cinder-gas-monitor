import threading

from backend.data.repository import MemoryRepository
from backend.models import EstadoAtuadores, EstadoBotoes, Evento, Leitura


def test_leituras_respeitam_limite_e_isolam_dispositivos():
    repo = MemoryRepository(max_leituras=3)
    for i in range(5):
        repo.salvar_leitura(Leitura(device_id="esp32", ch4=float(i)))
    repo.salvar_leitura(Leitura(device_id="esp32-lab", ch4=99.0))

    leituras = repo.ultimas_leituras("esp32")
    assert [l.ch4 for l in leituras] == [2.0, 3.0, 4.0]
    assert repo.ultima_leitura("esp32").ch4 == 4.0
    assert repo.ultima_leitura("esp32-lab").ch4 == 99.0
    assert repo.ultima_leitura("inexistente") is None


def test_salvar_estado_faz_merge_e_retorna_copia():
    repo = MemoryRepository()
    repo.salvar_estado("esp32", EstadoAtuadores(risk="NORMAL", fan="OFF", panic=False, connection="ONLINE"))
    repo.salvar_estado("esp32", EstadoAtuadores(connection="OFFLINE"))
    repo.salvar_estado("esp32", EstadoAtuadores(updated=True))

    estado = repo.estado_atual("esp32")
    assert estado == {"risk": "NORMAL", "fan": "OFF", "panic": False, "connection": "OFFLINE"}

    # Mutação externa não pode alterar estado interno
    estado["risk"] = "PERIGO"
    assert repo.estado_atual("esp32")["risk"] == "NORMAL"


def test_eventos_ordem_reversa_limite_e_filtro_por_device():
    repo = MemoryRepository(max_alertas=10)
    repo.salvar_evento(Evento(device_id="esp32", tipo="GAS_ELEVADO"))
    repo.salvar_evento(Evento(device_id="outro", tipo="PANICO_ACIONADO"))
    repo.salvar_evento(Evento(device_id="esp32", tipo="GAS_CRITICO"))
    repo.salvar_evento(Evento(device_id="esp32", tipo="RISCO_NORMALIZADO"))

    eventos = repo.ultimos_eventos("esp32", limite=2)
    assert [e.tipo for e in eventos] == ["RISCO_NORMALIZADO", "GAS_CRITICO"]


def test_salvar_e_ler_botoes():
    repo = MemoryRepository()
    repo.salvar_botoes("esp32", EstadoBotoes(panic="PRESSED", mute="RELEASED"))

    botoes = repo.botoes_atuais("esp32")
    assert botoes["panic"] == "PRESSED"
    assert botoes["mute"] == "RELEASED"

    botoes["panic"] = "RELEASED"
    assert repo.botoes_atuais("esp32")["panic"] == "PRESSED"


def test_repositorio_thread_safe():
    repo = MemoryRepository(max_leituras=200)
    erros: list[Exception] = []

    def worker(offset: int) -> None:
        try:
            for i in range(50):
                repo.salvar_leitura(Leitura(device_id="esp32", ch4=float(offset + i)))
                repo.ultimas_leituras("esp32")
        except Exception as exc:
            erros.append(exc)

    threads = [threading.Thread(target=worker, args=(n * 100,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not erros
    assert len(repo.ultimas_leituras("esp32")) == 200
