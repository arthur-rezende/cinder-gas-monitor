"""Repositórios de memória (testes) e PostgreSQL (execução real)."""
import threading
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone

from psycopg2.extras import RealDictCursor

from backend.data.db import criar_pool, obter_conexao
from backend.models import EstadoAtuadores, EstadoBotoes, Evento, Leitura


class MemoryRepository:
    """Implementação em memória mantida para os testes unitários."""

    def __init__(self, max_leituras: int = 720, max_alertas: int = 100):
        self._lock = threading.Lock()
        self._max_leituras = max_leituras
        self._leituras: dict[str, deque[Leitura]] = {}
        self._eventos: deque[Evento] = deque(maxlen=max_alertas)
        self._estados: dict[str, dict] = {}
        self._botoes: dict[str, dict] = {}

    def salvar_leitura(self, leitura: Leitura) -> None:
        with self._lock:
            fila = self._leituras.setdefault(
                leitura.device_id, deque(maxlen=self._max_leituras)
            )
            fila.append(leitura)

    def salvar_estado(self, device_id: str, estado: EstadoAtuadores) -> None:
        with self._lock:
            atual = self._estados.setdefault(device_id, {})
            atual.update(estado.model_dump(exclude_none=True))

    def salvar_evento(self, evento: Evento) -> None:
        with self._lock:
            self._eventos.append(evento)

    def salvar_botoes(self, device_id: str, botoes: EstadoBotoes) -> None:
        with self._lock:
            atual = self._botoes.setdefault(device_id, {})
            atual.update(botoes.model_dump(exclude_none=True))

    def ultimas_leituras(self, device_id: str) -> list[Leitura]:
        with self._lock:
            return list(self._leituras.get(device_id, ()))

    def ultima_leitura(self, device_id: str) -> Leitura | None:
        with self._lock:
            fila = self._leituras.get(device_id)
            return fila[-1] if fila else None

    def estado_atual(self, device_id: str) -> dict:
        with self._lock:
            return dict(self._estados.get(device_id, {}))

    def ultimos_eventos(self, device_id: str, limite: int = 20) -> list[Evento]:
        with self._lock:
            eventos = [e for e in self._eventos if e.device_id == device_id]
        return list(reversed(eventos[-limite:]))

    def botoes_atuais(self, device_id: str) -> dict:
        with self._lock:
            return dict(self._botoes.get(device_id, {}))


class PostgresRepository:
    """
    Persiste telemetria e eventos no PostgreSQL.

    A telemetria é gravada em formato longo: uma linha por variável medida.
    O dashboard recebe os registros pivotados novamente para o modelo Leitura.
    """

    CAMPOS = {
        "temperature": ("DS18B20", "TEMPERATURA", "°C"),
        "voltage_mq135": ("MQ-135", "GASES_DIVERSOS", "V"),
        "co2": ("MQ-135", "GASES_DIVERSOS", "ppm"),
        "co_mq135": ("MQ-135", "GASES_DIVERSOS", "ppm"),
        "alcohol": ("MQ-135", "GASES_DIVERSOS", "ppm"),
        "nh4": ("MQ-135", "GASES_DIVERSOS", "ppm"),
        "toluene": ("MQ-135", "GASES_DIVERSOS", "ppm"),
        "acetone": ("MQ-135", "GASES_DIVERSOS", "ppm"),
        "voltage_mq4": ("MQ-4", "METANO_GAS_NATURAL", "V"),
        "ch4": ("MQ-4", "METANO_GAS_NATURAL", "ppm"),
        "lpg": ("MQ-4", "METANO_GAS_NATURAL", "ppm"),
        "propane": ("MQ-4", "METANO_GAS_NATURAL", "ppm"),
        "h2": ("MQ-4", "METANO_GAS_NATURAL", "ppm"),
        "smoke": ("MQ-4", "METANO_GAS_NATURAL", "ppm"),
    }

    ATUADORES = {
        "green_led": ("LED verde", "LED"),
        "yellow_led": ("LED de atenção", "LED"),
        "red_led": ("LED vermelho", "LED"),
        "buzzer": ("Buzzer", "BUZZER"),
        "fan": ("Cooler", "COOLER"),
    }

    CAMPOS_HISTORICO = tuple(CAMPOS.keys())

    def __init__(
        self,
        database_url: str,
        intervalo_persistencia_s: int = 0,
        retencao_medicoes_dias: int = 90,
        max_pontos_dashboard: int = 20000,
    ):
        self._pool = criar_pool(database_url)
        self.intervalo_persistencia_s = max(0, intervalo_persistencia_s)
        self.retencao_medicoes_dias = max(1, retencao_medicoes_dias)
        self.max_pontos_dashboard = max(100, max_pontos_dashboard)
        self._lock = threading.RLock()
        self._ultimo_salvamento: dict[str, float] = {}
        self._estados: dict[str, dict] = {}
        self._botoes: dict[str, dict] = {}
        self._riscos: dict[str, str] = {}

    @contextmanager
    def _db(self):
        with obter_conexao(self._pool) as conn:
            yield conn

    def fechar(self):
        if self._pool:
            self._pool.closeall()
            self._pool = None

    def _dispositivo_id(self, cur, device_id: str, status: str = "online") -> int:
        cur.execute(
            """
            INSERT INTO dispositivos (nome, identificador, status, ultimo_contato)
            VALUES (%s, %s, %s, NOW())
            ON CONFLICT (identificador)
            DO UPDATE SET
                status = EXCLUDED.status,
                ultimo_contato = NOW()
            RETURNING id_dispositivo
            """,
            (f"ESP32 {device_id}", device_id, status),
        )
        return cur.fetchone()[0]

    def _sensor_id(self, cur, id_dispositivo: int, modelo: str, tipo: str, unidade: str) -> int:
        cur.execute(
            """
            SELECT id_sensor FROM sensores
            WHERE id_dispositivo = %s AND modelo = %s
            ORDER BY id_sensor LIMIT 1
            """,
            (id_dispositivo, modelo),
        )
        row = cur.fetchone()
        if row:
            return row[0]

        nome = {
            "MQ-135": "Sensor MQ-135",
            "MQ-4": "Sensor MQ-4",
            "DS18B20": "Sensor de temperatura DS18B20",
        }[modelo]
        cur.execute(
            """
            INSERT INTO sensores
                (id_dispositivo, nome, modelo, tipo_gas, unidade, ativo)
            VALUES (%s, %s, %s, %s, %s, TRUE)
            RETURNING id_sensor
            """,
            (id_dispositivo, nome, modelo, tipo, unidade),
        )
        return cur.fetchone()[0]

    def _registrar_avaliacao(self, cur, id_dispositivo: int, risco: str,
                             justificativa: str, data_hora: datetime) -> int:
        cur.execute(
            """
            INSERT INTO avaliacoes_risco
                (id_dispositivo, nivel_risco, justificativa, data_hora)
            VALUES (%s, %s, %s, %s)
            RETURNING id_avaliacao
            """,
            (id_dispositivo, risco, justificativa, data_hora),
        )
        return cur.fetchone()[0]

    def salvar_leitura(self, leitura: Leitura) -> None:
        # Com intervalo 0 (padrão), cada mensagem MQTT é persistida.
        # Um intervalo positivo é opcional para cenários de produção com alto volume.
        if self.intervalo_persistencia_s > 0:
            import time
            agora_mono = time.monotonic()
            with self._lock:
                anterior = self._ultimo_salvamento.get(leitura.device_id, 0.0)
                if agora_mono - anterior < self.intervalo_persistencia_s:
                    return
                self._ultimo_salvamento[leitura.device_id] = agora_mono

        campos = leitura.model_dump()
        data_hora = leitura.recebido_em
        with self._db() as conn, conn.cursor() as cur:
            id_dispositivo = self._dispositivo_id(cur, leitura.device_id, "online")
            sensores_cache = {}
            registros = []

            for variavel, (modelo, tipo, unidade) in self.CAMPOS.items():
                valor = campos.get(variavel)
                if valor is None:
                    continue
                if variavel == "temperature" and campos.get("temperature_valid") is False:
                    continue
                if modelo not in sensores_cache:
                    sensores_cache[modelo] = self._sensor_id(
                        cur, id_dispositivo, modelo, tipo, unidade
                    )
                registros.append((
                    id_dispositivo,
                    sensores_cache[modelo],
                    float(valor),
                    data_hora,
                    variavel,
                    unidade,
                ))

            if registros:
                cur.executemany(
                    """
                    INSERT INTO medicoes
                        (id_dispositivo, id_sensor, valor, data_hora, variavel, unidade)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    registros,
                )

    def salvar_estado(self, device_id: str, estado: EstadoAtuadores) -> None:
        novos = estado.model_dump(exclude_none=True)
        with self._lock:
            atual = self._estados.setdefault(device_id, {})
            anterior = dict(atual)
            atual.update(novos)

        with self._db() as conn, conn.cursor() as cur:
            status = "offline" if novos.get("connection") == "OFFLINE" else "online"
            id_dispositivo = self._dispositivo_id(cur, device_id, status)
            cur.execute(
                """
                UPDATE dispositivos
                SET ultimo_contato = NOW(),
                    nivel_risco_atual = COALESCE(%s, nivel_risco_atual),
                    modo_panico = COALESCE(%s, modo_panico),
                    status = %s
                WHERE id_dispositivo = %s
                """,
                (novos.get("risk"), novos.get("panic"), status, id_dispositivo),
            )

            risco = novos.get("risk")
            if risco in ("NORMAL", "ATENCAO", "PERIGO"):
                risco_anterior = anterior.get("risk", self._riscos.get(device_id))
                if risco != risco_anterior:
                    self._registrar_avaliacao(
                        cur, id_dispositivo, risco,
                        "Classificação de risco reportada pelo firmware via MQTT.",
                        datetime.now().astimezone(),
                    )
                    with self._lock:
                        self._riscos[device_id] = risco

            origem = "MANUAL" if (
                novos.get("panic") is True or novos.get("fan_mode") == "MANUAL"
            ) else "AUTOMATICA"

            for campo, (nome, tipo) in self.ATUADORES.items():
                valor = novos.get(campo)
                if valor not in ("ON", "OFF"):
                    continue
                cur.execute(
                    """
                    SELECT id_atuador, estado_atual
                    FROM atuadores
                    WHERE id_dispositivo = %s AND nome = %s
                    ORDER BY id_atuador LIMIT 1
                    """,
                    (id_dispositivo, nome),
                )
                row = cur.fetchone()
                if row is None:
                    cur.execute(
                        """
                        INSERT INTO atuadores
                            (id_dispositivo, nome, tipo, ativo, estado_atual)
                        VALUES (%s, %s, %s, TRUE, %s)
                        RETURNING id_atuador
                        """,
                        (id_dispositivo, nome, tipo, valor),
                    )
                    id_atuador, estado_anterior = cur.fetchone()[0], None
                else:
                    id_atuador, estado_anterior = row

                if estado_anterior != valor:
                    cur.execute(
                        "UPDATE atuadores SET estado_atual = %s WHERE id_atuador = %s",
                        (valor, id_atuador),
                    )
                    cur.execute(
                        """
                        INSERT INTO acionamentos
                            (id_atuador, origem, acao, data_hora)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (
                            id_atuador,
                            origem,
                            "LIGAR" if valor == "ON" else "DESLIGAR",
                            datetime.now().astimezone(),
                        ),
                    )

    def salvar_evento(self, evento: Evento) -> None:
        tipo = evento.tipo.upper()
        with self._db() as conn, conn.cursor() as cur:
            id_dispositivo = self._dispositivo_id(cur, evento.device_id, "online")

            if tipo in ("GAS_ELEVADO", "GAS_CRITICO"):
                risco = "ATENCAO" if tipo == "GAS_ELEVADO" else "PERIGO"
                id_avaliacao = self._registrar_avaliacao(
                    cur, id_dispositivo, risco,
                    f"Evento {tipo} recebido do firmware via MQTT.",
                    evento.recebido_em,
                )
                cur.execute(
                    """
                    INSERT INTO alertas
                        (id_dispositivo, id_avaliacao, nivel_risco, descricao, data_hora)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        id_dispositivo, id_avaliacao, risco,
                        "Condição de risco identificada pelo firmware: " + tipo,
                        evento.recebido_em,
                    ),
                )
                with self._lock:
                    self._riscos[evento.device_id] = risco

            elif tipo == "RISCO_NORMALIZADO":
                self._registrar_avaliacao(
                    cur, id_dispositivo, "NORMAL",
                    "Firmware informou que o ambiente voltou ao nível normal.",
                    evento.recebido_em,
                )
                cur.execute(
                    """
                    UPDATE alertas
                    SET status = 'encerrado'
                    WHERE id_dispositivo = %s AND status = 'ativo'
                    """,
                    (id_dispositivo,),
                )
                with self._lock:
                    self._riscos[evento.device_id] = "NORMAL"

            elif tipo in ("PANICO_ACIONADO", "ALARM_MUTED"):
                tipo_evento = (
                    "BOTAO_PANICO" if tipo == "PANICO_ACIONADO"
                    else "SILENCIAR_BUZZER"
                )
                descricao = (
                    "Modo de pânico acionado. A origem física ou remota não é "
                    "diferenciada pelo payload MQTT atual."
                    if tipo == "PANICO_ACIONADO"
                    else "Alarme sonoro silenciado."
                )
                cur.execute(
                    """
                    INSERT INTO eventos_manuais
                        (id_dispositivo, tipo_evento, descricao, data_hora)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (id_dispositivo, tipo_evento, descricao, evento.recebido_em),
                )

    def salvar_botoes(self, device_id: str, botoes: EstadoBotoes) -> None:
        # O tópico buttons publica estado periódico. Os eventos de ação são
        # persistidos pelo tópico alerts para não transformar cada heartbeat
        # em um evento manual duplicado.
        with self._lock:
            atual = self._botoes.setdefault(device_id, {})
            atual.update(botoes.model_dump(exclude_none=True))

    def _consultar_leituras(self, device_id: str, limite: int) -> list[Leitura]:
        colunas = ",\n".join(
            f"MAX(valor) FILTER (WHERE variavel = '{campo}') AS {campo}"
            for campo in self.CAMPOS_HISTORICO
        )
        sql = f"""
            SELECT data_hora AS recebido_em, {colunas}
            FROM medicoes
            WHERE id_dispositivo = (
                SELECT id_dispositivo FROM dispositivos
                WHERE identificador = %s
            )
              AND data_hora >= NOW() - (%s * INTERVAL '1 day')
              AND variavel IS NOT NULL
            GROUP BY data_hora
            ORDER BY data_hora DESC
            LIMIT %s
        """
        with self._db() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, (device_id, self.retencao_medicoes_dias, limite))
            rows = cur.fetchall()

        leituras = []
        for row in reversed(rows):
            dados = dict(row)
            temperatura = dados.get("temperature")
            dados.update({
                "device_id": device_id,
                "temperature_valid": temperatura is not None,
            })
            leituras.append(Leitura.model_validate(dados))
        return leituras

    def ultimas_leituras(self, device_id: str) -> list[Leitura]:
        return self._consultar_leituras(device_id, self.max_pontos_dashboard)

    def ultima_leitura(self, device_id: str) -> Leitura | None:
        leituras = self._consultar_leituras(device_id, 1)
        return leituras[-1] if leituras else None

    def estado_atual(self, device_id: str) -> dict:
        with self._lock:
            return dict(self._estados.get(device_id, {}))

    def botoes_atuais(self, device_id: str) -> dict:
        with self._lock:
            return dict(self._botoes.get(device_id, {}))

    def ultimos_eventos(self, device_id: str, limite: int = 20) -> list[Evento]:
        sql = """
            SELECT data_hora, tipo FROM (
                SELECT a.data_hora,
                    CASE a.nivel_risco
                        WHEN 'PERIGO' THEN 'GAS_CRITICO'
                        ELSE 'GAS_ELEVADO'
                    END AS tipo
                FROM alertas a
                JOIN dispositivos d ON d.id_dispositivo = a.id_dispositivo
                WHERE d.identificador = %s

                UNION ALL

                SELECT e.data_hora,
                    CASE e.tipo_evento
                        WHEN 'BOTAO_PANICO' THEN 'PANICO_ACIONADO'
                        WHEN 'SILENCIAR_BUZZER' THEN 'ALARM_MUTED'
                        WHEN 'REATIVAR_BUZZER' THEN 'ALARM_REACTIVATED'
                        ELSE e.tipo_evento
                    END AS tipo
                FROM eventos_manuais e
                JOIN dispositivos d ON d.id_dispositivo = e.id_dispositivo
                WHERE d.identificador = %s
            ) eventos
            ORDER BY data_hora DESC
            LIMIT %s
        """
        with self._db() as conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, (device_id, device_id, limite))
            rows = cur.fetchall()
        return [
            Evento(device_id=device_id, tipo=row["tipo"], recebido_em=row["data_hora"])
            for row in rows
        ]

    def limpar_medicoes_expiradas(self) -> int:
        """Remove somente telemetria vencida; alertas e ações são preservados."""
        with self._db() as conn, conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM medicoes
                WHERE data_hora < NOW() - (%s * INTERVAL '1 day')
                """,
                (self.retencao_medicoes_dias,),
            )
            return cur.rowcount
