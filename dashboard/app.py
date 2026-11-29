# Dashboard: streamlit run dashboard/app.py

import sys
from datetime import datetime, timedelta
from pathlib import Path

# O streamlit run não põe a raiz do projeto no sys.path; sem isso, "import backend" falha
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import logging

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from backend import config
from backend.data.repository import MemoryRepository
from backend.ingestor.handlers import make_handlers
from backend.ingestor.mqtt_client import CinderMQTTClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

st.set_page_config(
    page_title="Cinder Gas Monitor",
    page_icon="🔥",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# CSS responsivo para telas pequenas (celular / tablet)
st.markdown(
    """
    <style>
    @media (max-width: 768px) {
        .block-container {
            padding-top: 1rem !important;
            padding-left: 0.75rem !important;
            padding-right: 0.75rem !important;
            padding-bottom: 2rem !important;
        }
        h1 {
            font-size: 1.55rem !important;
        }
        h2, h3 {
            font-size: 1.15rem !important;
        }
        /* Grade 2 colunas para blocos de métricas no mobile */
        [data-testid="stHorizontalBlock"] {
            flex-wrap: wrap !important;
            gap: 0.5rem !important;
        }
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
            flex: 1 1 46% !important;
            min-width: 140px !important;
        }
        /* Métricas compactas sem cortar texto */
        [data-testid="stMetricValue"] {
            font-size: 1.2rem !important;
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.8rem !important;
        }
        /* Botões confortáveis para toque */
        .stButton > button {
            min-height: 44px !important;
            font-size: 0.95rem !important;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

PLOTLY_CONFIG = {
    "displayModeBar": False,
    "scrollZoom": False,
    "responsive": True,
}

DEVICE = config.DEVICE_ID
ICONE_RISCO = {"NORMAL": "🟢", "ATENCAO": "🟡", "PERIGO": "🔴"}

JANELAS_TEMPO: dict[str, timedelta | None] = {
    "Últimos 5 min": timedelta(minutes=5),
    "Últimos 15 min": timedelta(minutes=15),
    "Últimos 30 min": timedelta(minutes=30),
    "Última 1 h": timedelta(hours=1),
    "Tudo": None,
}

GASES_SECUNDARIOS: dict[str, tuple[str, str]] = {
    "co_mq135": ("CO (MQ-135)", "ppm"),
    "alcohol": ("Álcool (MQ-135)", "ppm"),
    "nh4": ("Amônia / NH₄ (MQ-135)", "ppm"),
    "toluene": ("Tolueno (MQ-135)", "ppm"),
    "acetone": ("Acetona (MQ-135)", "ppm"),
    "lpg": ("GLP (MQ-4)", "ppm"),
    "propane": ("Propano (MQ-4)", "ppm"),
    "h2": ("Hidrogênio / H₂ (MQ-4)", "ppm"),
}

DESCRICAO_ALERTAS: dict[str, str] = {
    "GAS_CRITICO": "🔴 Gás crítico (PERIGO)",
    "GAS_ELEVADO": "🟡 Gás elevado (ATENÇÃO)",
    "RISCO_NORMALIZADO": "🟢 Risco normalizado",
    "PANICO_ACIONADO": "🚨 Pânico acionado",
    "ALARM_MUTED": "🔇 Alarme silenciado no dispositivo",
}


@st.cache_resource
def iniciar_backend():
    """Roda UMA vez por servidor Streamlit: cria o repositório e liga o MQTT em segundo plano."""
    repo = MemoryRepository(config.MAX_LEITURAS, config.MAX_ALERTAS)
    cliente = CinderMQTTClient(
        config.MQTT_HOST, config.MQTT_PORT,
        username=config.MQTT_USER, password=config.MQTT_PASSWORD,
        base_topic=config.MQTT_BASE_TOPIC,
    )
    for tipo, handler in make_handlers(repo).items():
        cliente.register(tipo, handler)
    cliente.start_background()
    return repo, cliente


repo, cliente = iniciar_backend()


def enviar(comando: str, valor: str) -> None:
    if cliente.publish_command(DEVICE, comando, valor):
        st.toast(f"Enviado: {comando} → {valor}")
    else:
        st.toast("Sem conexão com o broker", icon="⚠️")


def formatar_buzzer(estado: dict) -> str:
    """Interpreta o campo `buzzer` (!alarmIsMuted) em conjunto com o risco/pânico."""
    buzzer = estado.get("buzzer")
    if buzzer is None:
        return "—"
    if buzzer == "OFF":
        return "🔇 Silenciado"
    if estado.get("risk") == "PERIGO" or estado.get("panic"):
        return "🔊 Tocando"
    return "🔔 Armado"


def status_limiar(campo: str, valor: float | None) -> tuple[str | None, str]:
    """Retorna (texto_delta, cor_delta) comparando a leitura com os limiares do firmware."""
    limiar = config.LIMIARES.get(campo)
    if valor is None or limiar is None:
        return None, "off"
    if valor >= limiar["perigo"]:
        return f"≥ {limiar['perigo']:.0f} (Perigo)", "inverse"
    if valor >= limiar["atencao"]:
        return f"≥ {limiar['atencao']:.0f} (Atenção)", "inverse"
    return "Normal", "normal"


def filtrar_periodo(df: pd.DataFrame, janela: str) -> pd.DataFrame:
    delta = JANELAS_TEMPO.get(janela)
    if delta is None or df.empty:
        return df
    corte = datetime.now() - delta
    filtrado = df[df["recebido_em"] >= corte]
    return filtrado if not filtrado.empty else df.tail(1)


def grafico_individual(df: pd.DataFrame, campo: str, titulo: str, unidade: str) -> go.Figure:
    fig = go.Figure()
    fig.add_scatter(
        x=df["recebido_em"],
        y=df[campo],
        mode="lines",
        name=titulo,
        fill="tozeroy",
        fillcolor="rgba(31, 119, 180, 0.12)",
        line=dict(width=2),
    )
    limiar = config.LIMIARES.get(campo)
    if limiar:
        fig.add_hline(
            y=limiar["atencao"],
            line_dash="dash",
            line_color="orange",
            annotation_text="Atenção",
            annotation_position="top right",
        )
        fig.add_hline(
            y=limiar["perigo"],
            line_dash="dash",
            line_color="red",
            annotation_text="Perigo",
            annotation_position="top right",
        )
    fig.update_layout(
        title=dict(text=f"{titulo} ({unidade})", x=0, y=0.96),
        height=360,
        hovermode="x unified",
        dragmode=False,
        margin=dict(l=56, r=24, t=64, b=44),
        xaxis=dict(title=None, automargin=True, nticks=6),
        yaxis=dict(title=dict(text=unidade, standoff=12), automargin=True),
    )
    return fig


def grafico_combinado(df: pd.DataFrame, campos: list[tuple[str, str]]) -> go.Figure:
    fig = go.Figure()
    for campo, rotulo in campos:
        if campo in df.columns and df[campo].notna().any():
            fig.add_scatter(
                x=df["recebido_em"],
                y=df[campo],
                mode="lines",
                name=rotulo,
                line=dict(width=2),
            )
    fig.update_layout(
        title=dict(text="Comparativo de Gases (ppm)", x=0, y=0.97),
        height=380,
        hovermode="x unified",
        dragmode=False,
        margin=dict(l=56, r=24, t=88, b=44),
        xaxis=dict(title=None, automargin=True, nticks=6),
        yaxis=dict(title=dict(text="ppm", standoff=12), automargin=True),
        legend=dict(orientation="h", yanchor="bottom", y=1.04, xanchor="left", x=0),
    )
    return fig


def formatar_valor(valor: float | None, sufixo: str = "ppm", casas: int = 1) -> str:
    if valor is None:
        return "—"
    return f"{valor:.{casas}f} {sufixo}"


# ---------- Barra lateral: comandos e calibração ----------
with st.sidebar:
    st.header("🎛️ Comandos")
    st.caption(f"Dispositivo: `{DEVICE}` • Broker: `{config.MQTT_HOST}:{config.MQTT_PORT}`")

    st.subheader("Cooler")
    c1, c2, c3 = st.columns(3)
    if c1.button("Ligar", width="stretch"):
        enviar("fan", "LIGAR")
    if c2.button("Desligar", width="stretch"):
        enviar("fan", "DESLIGAR")
    if c3.button("Auto", width="stretch"):
        enviar("fan", "AUTO")

    st.subheader("Alarme")
    a1, a2 = st.columns(2)
    if a1.button("🔇 Silenciar", width="stretch"):
        enviar("mute", "SILENCIAR")
    if a2.button("🔔 Reativar", width="stretch"):
        enviar("mute", "REATIVAR")

    st.subheader("Pânico")
    if st.button("🚨 Ativar pânico", type="primary", width="stretch"):
        enviar("panic", "ATIVAR")
    if st.button("Desativar pânico", width="stretch"):
        enviar("panic", "DESATIVAR")

    st.divider()
    with st.expander("⚙️ Calibração remota (R0)", expanded=False):
        st.caption(
            "Recalibra o R0 dos sensores MQ-135 e MQ-4 na flash da ESP32. "
            "Execute apenas com os sensores aquecidos (1–2 min) em ambiente de ar limpo."
        )
        confirmar_calibracao = st.checkbox(
            "Confirmo que o dispositivo está em ar limpo",
            key="confirmar_calibracao",
        )
        if st.button(
            "Calibrar sensores",
            disabled=not confirmar_calibracao,
            width="stretch",
        ):
            enviar("calibrate", "CALIBRAR")


# ---------- Painel principal: redesenha a cada N segundos ----------
cabecalho_esq, cabecalho_dir = st.columns([3, 1])
with cabecalho_esq:
    st.title("🔥 Cinder Gas Monitor")
with cabecalho_dir:
    janela_selecionada = st.selectbox(
        "Período dos gráficos",
        options=list(JANELAS_TEMPO.keys()),
        index=1,
        key="filtro_periodo",
    )


@st.fragment(run_every=config.DASHBOARD_REFRESH_S)
def painel():
    if not cliente.conectado:
        st.error(f"Sem conexão com o broker {config.MQTT_HOST}:{config.MQTT_PORT}. Tentando reconectar...")

    estado = repo.estado_atual(DEVICE)
    ultima = repo.ultima_leitura(DEVICE)
    risco = estado.get("risk")
    panico_ativo = bool(estado.get("panic"))

    # Banner de destaque conforme criticidade
    if panico_ativo:
        st.error("🚨 **MODO PÂNICO ATIVO** — Ventilação forçada e alarme acionados.")
    elif risco == "PERIGO":
        st.error("🔴 **NÍVEL DE PERIGO** — Concentração crítica detectada. Exaustão ativa.")
    elif risco == "ATENCAO":
        st.warning("🟡 **NÍVEL DE ATENÇÃO** — Concentração elevada. Monitore o ambiente.")

    # Estado dos atuadores
    conexao = estado.get("connection")
    rotulo_conexao = "🟢 ONLINE" if conexao == "ONLINE" else ("🔴 OFFLINE" if conexao == "OFFLINE" else "⚪ —")

    with st.container(border=True):
        s = st.columns(5)
        s[0].metric("ESP32", rotulo_conexao)
        s[1].metric("Risco", f"{ICONE_RISCO.get(risco, '⚪')} {risco or '—'}")
        s[2].metric("Cooler", f"{estado.get('fan', '—')} ({estado.get('fan_mode', '—')})")
        s[3].metric("Buzzer", formatar_buzzer(estado))
        s[4].metric("Pânico", "🚨 ATIVO" if panico_ativo else "Inativo")

    with st.expander("🎛️ Comandos rápidos", expanded=False):
        q1, q2, q3, q4 = st.columns(4)
        if q1.button("🚨 Ativar pânico", type="primary", width="stretch", key="q_panic_on"):
            enviar("panic", "ATIVAR")
        if q2.button("Desativar pânico", width="stretch", key="q_panic_off"):
            enviar("panic", "DESATIVAR")
        if q3.button("🔇 Silenciar", width="stretch", key="q_mute"):
            enviar("mute", "SILENCIAR")
        if q4.button("🔔 Reativar", width="stretch", key="q_unmute"):
            enviar("mute", "REATIVAR")

    if ultima is None:
        st.info("Aguardando telemetria da ESP32...")
        return

    idade = (datetime.now() - ultima.recebido_em).total_seconds()
    if idade > config.TELEMETRIA_TIMEOUT_S:
        st.warning(f"Última telemetria há {idade:.0f} s: os dados podem estar desatualizados.")
    else:
        st.caption(f"Última atualização: {ultima.recebido_em.strftime('%H:%M:%S')} (há {idade:.0f} s)")

    # Leituras principais
    st.subheader("Leituras principais")
    m = st.columns(4)

    delta_ch4, cor_ch4 = status_limiar("ch4", ultima.ch4)
    with m[0].container(border=True):
        st.metric("CH₄ (Metano)", formatar_valor(ultima.ch4), delta=delta_ch4, delta_color=cor_ch4)

    delta_co2, cor_co2 = status_limiar("co2", ultima.co2)
    with m[1].container(border=True):
        st.metric("CO₂", formatar_valor(ultima.co2, casas=0), delta=delta_co2, delta_color=cor_co2)

    delta_smoke, cor_smoke = status_limiar("smoke", ultima.smoke)
    with m[2].container(border=True):
        st.metric(
            "Fumaça",
            formatar_valor(ultima.smoke),
            delta=delta_smoke,
            delta_color=cor_smoke,
            help="Estimativa do MQ-4 (informativa; não aciona risco por padrão no firmware).",
        )

    with m[3].container(border=True):
        if ultima.temperature_valid:
            delta_temp, cor_temp = status_limiar("temperature", ultima.temperature)
            st.metric(
                "Temperatura",
                formatar_valor(ultima.temperature, sufixo="°C"),
                delta=delta_temp,
                delta_color=cor_temp,
            )
        else:
            st.metric("Temperatura", "Sensor inválido", delta="Desconectado", delta_color="inverse")

    # Outros gases (sempre visível abaixo das leituras principais)
    st.subheader("Outros gases")
    col_mq135, col_mq4 = st.columns(2)
    with col_mq135.container(border=True):
        st.markdown("**MQ-135 — Qualidade do Ar**")
        g1 = st.columns(3)
        g1[0].metric("CO", formatar_valor(ultima.co_mq135))
        g1[1].metric("Álcool", formatar_valor(ultima.alcohol))
        g1[2].metric("Amônia (NH₄)", formatar_valor(ultima.nh4))
        g2 = st.columns(3)
        g2[0].metric("Tolueno", formatar_valor(ultima.toluene))
        g2[1].metric("Acetona", formatar_valor(ultima.acetone))
        g2[2].metric("Tensão ADC", formatar_valor(ultima.voltage_mq135, sufixo="V", casas=2))

    with col_mq4.container(border=True):
        st.markdown("**MQ-4 — Gases Combustíveis**")
        g3 = st.columns(2)
        g3[0].metric("GLP", formatar_valor(ultima.lpg))
        g3[1].metric("Propano", formatar_valor(ultima.propane))
        g4 = st.columns(2)
        g4[0].metric("Hidrogênio (H₂)", formatar_valor(ultima.h2))
        g4[1].metric("Tensão ADC", formatar_valor(ultima.voltage_mq4, sufixo="V", casas=2))

    # Histórico filtrado por período
    leituras = repo.ultimas_leituras(DEVICE)
    df_completo = pd.DataFrame([l.model_dump() for l in leituras])
    df = filtrar_periodo(df_completo, st.session_state.get("filtro_periodo", "Últimos 15 min"))

    st.subheader("Histórico de telemetria")
    abas = st.tabs(["📊 Combinado", "CH₄", "CO₂", "Fumaça", "Temperatura"])

    with abas[0]:
        st.plotly_chart(
            grafico_combinado(df, [("ch4", "CH₄"), ("co2", "CO₂"), ("smoke", "Fumaça")]),
            width="stretch",
            config=PLOTLY_CONFIG,
            key="graf_combinado",
        )

    series = [
        (abas[1], "ch4", "CH₄", "ppm"),
        (abas[2], "co2", "CO₂", "ppm"),
        (abas[3], "smoke", "Fumaça", "ppm"),
        (abas[4], "temperature", "Temperatura", "°C"),
    ]
    for aba, campo, titulo, unidade in series:
        with aba:
            st.plotly_chart(
                grafico_individual(df, campo, titulo, unidade),
                width="stretch",
                config=PLOTLY_CONFIG,
                key=f"graf_{campo}",
            )

    st.subheader("Histórico — Outros gases")
    selecionados = st.multiselect(
        "Gases para plotar",
        options=list(GASES_SECUNDARIOS.keys()),
        default=["co_mq135", "lpg", "propane", "h2"],
        format_func=lambda k: GASES_SECUNDARIOS[k][0],
        key="gases_secundarios_plot",
    )
    if selecionados:
        st.plotly_chart(
            grafico_combinado(df, [(k, GASES_SECUNDARIOS[k][0]) for k in selecionados]),
            width="stretch",
            config=PLOTLY_CONFIG,
            key="graf_secundarios",
        )
    else:
        st.caption("Selecione ao menos um gás acima para visualizar o gráfico.")

    # Alertas
    st.subheader("Últimos alertas")
    eventos = repo.ultimos_eventos(DEVICE)
    if eventos:
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Horário": e.recebido_em.strftime("%H:%M:%S"),
                        "Evento": DESCRICAO_ALERTAS.get(e.tipo, e.tipo),
                        "Código": e.tipo,
                    }
                    for e in eventos
                ]
            ),
            width="stretch",
            hide_index=True,
        )
    else:
        st.caption("Nenhum alerta recebido.")


painel()
