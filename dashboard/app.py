# Dashboard: streamlit run dashboard/app.py

import base64
import logging
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# O streamlit run não põe a raiz do projeto no sys.path; sem isso, "import backend" falha
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from backend import config
from backend.data.repository import PostgresRepository
from backend.ingestor.handlers import make_handlers
from backend.ingestor.mqtt_client import CinderMQTTClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")

st.set_page_config(
    page_title="Cinder Gas Monitor",
    page_icon=":material/local_fire_department:",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# CSS responsivo e padronização visual dos cards com ícones vetoriais
st.markdown(
    """
    <style>
    @keyframes cinder-spin {
        from { transform: rotate(0deg); }
        to { transform: rotate(360deg); }
    }
    .cinder-status-card {
        display: flex;
        align-items: center;
        gap: 0.85rem;
        padding: 0.35rem 0.25rem;
        min-height: 68px;
    }
    .cinder-icon-badge {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 54px;
        height: 54px;
        min-width: 54px;
        border-radius: 12px;
        background: #161b26;
        border: 1.5px solid rgba(255, 255, 255, 0.18);
        padding: 7px;
        box-sizing: border-box;
    }
    .cinder-icon-badge-sm {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 32px;
        height: 32px;
        min-width: 32px;
        border-radius: 8px;
        background: #161b26;
        border: 1px solid rgba(255, 255, 255, 0.18);
        padding: 4px;
        box-sizing: border-box;
    }
    .cinder-icon-badge img,
    .cinder-icon-badge svg,
    .cinder-icon-badge-sm img,
    .cinder-icon-badge-sm svg {
        width: 100%;
        height: 100%;
        object-fit: contain;
    }
    .cinder-icon-spin {
        animation: cinder-spin 2.2s linear infinite;
    }
    .cinder-status-label {
        font-size: 0.85rem;
        opacity: 0.72;
        line-height: 1.2;
        margin-bottom: 0.15rem;
    }
    .cinder-status-value {
        font-size: 1.45rem;
        font-weight: 600;
        line-height: 1.2;
        white-space: nowrap;
    }
    .cinder-status-sub {
        font-size: 0.78rem;
        opacity: 0.65;
        line-height: 1.2;
        margin-top: 0.1rem;
    }
    .cinder-sidebar-heading {
        display: flex;
        align-items: center;
        gap: 0.55rem;
        font-size: 1.1rem;
        font-weight: 600;
        margin: 0.85rem 0 0.45rem 0;
    }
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
        [data-testid="stHorizontalBlock"] {
            flex-wrap: wrap !important;
            gap: 0.5rem !important;
        }
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
            flex: 1 1 46% !important;
            min-width: 145px !important;
        }
        [data-testid="stMetricValue"] {
            font-size: 1.2rem !important;
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.8rem !important;
        }
        .cinder-icon-badge {
            width: 44px;
            height: 44px;
            min-width: 44px;
        }
        .cinder-status-value {
            font-size: 1.15rem !important;
        }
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

ICONS_DIR = Path(__file__).resolve().parent / "icons"
DEVICE = config.DEVICE_ID

# SVGs minimalistas no mesmo traço branco dos ícones customizados (48x48)
INLINE_SVGS: dict[str, str] = {
    "risco": (
        '<svg viewBox="0 0 48 48" fill="none" stroke="#ffffff" stroke-width="2.4" '
        'stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">'
        '<path d="M24 5L40 12V23C40 33.5 33.2 41.2 24 44C14.8 41.2 8 33.5 8 23V12L24 5Z"/>'
        '<line x1="24" y1="16" x2="24" y2="26"/>'
        '<circle cx="24" cy="32" r="1.4" fill="#ffffff"/>'
        "</svg>"
    ),
    "buzzer_on": (
        '<svg viewBox="0 0 48 48" fill="none" stroke="#ffffff" stroke-width="2.4" '
        'stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">'
        '<path d="M10 19H17L27 11V37L17 29H10V19Z"/>'
        '<path d="M33 17C35.8 19.8 35.8 28.2 33 31"/>'
        '<path d="M38 12.5C43 17.5 43 30.5 38 35.5"/>'
        "</svg>"
    ),
    "buzzer_off": (
        '<svg viewBox="0 0 48 48" fill="none" stroke="#ffffff" stroke-width="2.4" '
        'stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">'
        '<path d="M10 19H17L27 11V37L17 29H10V19Z"/>'
        '<line x1="33" y1="18" x2="43" y2="30"/>'
        '<line x1="43" y1="18" x2="33" y2="30"/>'
        "</svg>"
    ),
    "panico": (
        '<svg viewBox="0 0 48 48" fill="none" stroke="#ffffff" stroke-width="2.4" '
        'stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">'
        '<path d="M14 35V24A10 10 0 0 1 34 24V35"/>'
        '<rect x="10" y="35" width="28" height="6" rx="2"/>'
        '<line x1="24" y1="6" x2="24" y2="10"/>'
        '<line x1="10" y1="12" x2="13" y2="15"/>'
        '<line x1="38" y1="12" x2="35" y2="15"/>'
        '<line x1="5" y1="24" x2="9" y2="24"/>'
        '<line x1="39" y1="24" x2="43" y2="24"/>'
        "</svg>"
    ),
}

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
    "GAS_CRITICO": "Gás crítico (PERIGO)",
    "GAS_ELEVADO": "Gás elevado (ATENÇÃO)",
    "RISCO_NORMALIZADO": "Risco normalizado",
    "PANICO_ACIONADO": "Pânico acionado",
    "ALARM_MUTED": "Alarme silenciado no dispositivo",
}


@st.cache_data
def carregar_icone_data_uri(nome_arquivo: str) -> str | None:
    caminho = ICONS_DIR / nome_arquivo
    if not caminho.exists():
        return None
    conteudo = base64.b64encode(caminho.read_bytes()).decode("ascii")
    return f"data:image/svg+xml;base64,{conteudo}"


def html_card_status(
    rotulo: str,
    valor: str,
    subtitulo: str = "",
    arquivo_icone: str | None = None,
    svg_inline: str | None = None,
    cor_borda: str = "rgba(255,255,255,0.18)",
    cor_valor: str | None = None,
    girar: bool = False,
) -> str:
    classe_spin = "cinder-icon-spin" if girar else ""
    conteudo_icone = ""
    if arquivo_icone:
        uri = carregar_icone_data_uri(arquivo_icone)
        if uri:
            conteudo_icone = f'<img src="{uri}" alt="{rotulo}" class="{classe_spin}" />'
    elif svg_inline:
        conteudo_icone = f'<span class="{classe_spin}" style="display:flex;width:100%;height:100%;">{svg_inline}</span>'

    badge = (
        f'<span class="cinder-icon-badge" style="border-color:{cor_borda};">{conteudo_icone}</span>'
        if conteudo_icone
        else ""
    )
    estilo_valor = f' style="color:{cor_valor};"' if cor_valor else ""
    bloco_sub = f'<div class="cinder-status-sub">{subtitulo}</div>' if subtitulo else ""

    return (
        f'<div class="cinder-status-card">'
        f"{badge}"
        f"<div>"
        f'<div class="cinder-status-label">{rotulo}</div>'
        f'<div class="cinder-status-value"{estilo_valor}>{valor}</div>'
        f"{bloco_sub}"
        f"</div>"
        f"</div>"
    )


def html_titulo_sidebar(titulo: str, arquivo_icone: str | None = None, svg_inline: str | None = None) -> str:
    conteudo = ""
    if arquivo_icone:
        uri = carregar_icone_data_uri(arquivo_icone)
        if uri:
            conteudo = f'<img src="{uri}" alt="{titulo}" />'
    elif svg_inline:
        conteudo = svg_inline
    badge = f'<span class="cinder-icon-badge-sm">{conteudo}</span>' if conteudo else ""
    return f'<div class="cinder-sidebar-heading">{badge}<span>{titulo}</span></div>'


@st.cache_resource
def iniciar_backend():
    """Roda UMA vez por servidor Streamlit: cria o repositório e liga o MQTT em segundo plano."""
    repo = PostgresRepository(
        database_url=config.DATABASE_URL,
        intervalo_persistencia_s=config.PERSIST_INTERVAL_S,
        retencao_medicoes_dias=config.RETENCAO_MEDICOES_DIAS,
        max_pontos_dashboard=config.MAX_PONTOS_DASHBOARD,
    )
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
        st.toast(f"Enviado: {comando} → {valor}", icon=":material/check_circle:")
    else:
        st.toast("Sem conexão com o broker", icon=":material/warning:")


def status_buzzer(estado: dict) -> tuple[str, str, str, str]:
    """Retorna (valor, subtitulo, chave_svg, cor_borda)."""
    buzzer = estado.get("buzzer")
    if buzzer is None:
        return "—", "Aguardando", "buzzer_on", "rgba(255,255,255,0.18)"
    if buzzer == "OFF":
        return "Silenciado", "Som desabilitado", "buzzer_off", "#94a3b8"
    if estado.get("risk") == "PERIGO" or estado.get("panic"):
        return "Tocando", "Alarme ativo", "buzzer_on", "#ef4444"
    return "Armado", "Pronto para soar", "buzzer_on", "#22c55e"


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
    corte = datetime.now().astimezone() - delta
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
    st.markdown(html_titulo_sidebar("Comandos", arquivo_icone="Conexão.svg"), unsafe_allow_html=True)
    st.caption(f"Dispositivo: `{DEVICE}` • Broker: `{config.MQTT_HOST}:{config.MQTT_PORT}`")

    st.markdown(html_titulo_sidebar("Cooler", arquivo_icone="Ventoinha.svg"), unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3)
    if c1.button("Ligar", width="stretch"):
        enviar("fan", "LIGAR")
    if c2.button("Desligar", width="stretch"):
        enviar("fan", "DESLIGAR")
    if c3.button("Auto", width="stretch"):
        enviar("fan", "AUTO")

    st.markdown(html_titulo_sidebar("Alarme", svg_inline=INLINE_SVGS["buzzer_on"]), unsafe_allow_html=True)
    a1, a2 = st.columns(2)
    if a1.button("Silenciar", icon=":material/volume_off:", width="stretch"):
        enviar("mute", "SILENCIAR")
    if a2.button("Reativar", icon=":material/notifications_active:", width="stretch"):
        enviar("mute", "REATIVAR")

    st.markdown(html_titulo_sidebar("Pânico", svg_inline=INLINE_SVGS["panico"]), unsafe_allow_html=True)
    if st.button("Ativar pânico", icon=":material/emergency_home:", type="primary", width="stretch"):
        enviar("panic", "ATIVAR")
    if st.button("Desativar pânico", icon=":material/check_circle:", width="stretch"):
        enviar("panic", "DESATIVAR")

    st.divider()
    with st.expander("Calibração remota (R0)", icon=":material/tune:", expanded=False):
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
            icon=":material/build:",
            disabled=not confirmar_calibracao,
            width="stretch",
        ):
            enviar("calibrate", "CALIBRAR")


# ---------- Painel principal: redesenha a cada N segundos ----------
cabecalho_esq, cabecalho_dir = st.columns([3, 1])
with cabecalho_esq:
    st.title(":material/local_fire_department: Cinder Gas Monitor")
with cabecalho_dir:
    st.selectbox(
        "Período dos gráficos",
        options=list(JANELAS_TEMPO.keys()),
        index=1,
        key="filtro_periodo",
    )


@st.fragment(run_every=config.DASHBOARD_REFRESH_S)
def painel():
    if not cliente.conectado:
        st.error(
            f"Sem conexão com o broker {config.MQTT_HOST}:{config.MQTT_PORT}. Tentando reconectar...",
            icon=":material/wifi_off:",
        )

    estado = repo.estado_atual(DEVICE)
    ultima = repo.ultima_leitura(DEVICE)
    risco = estado.get("risk")
    panico_ativo = bool(estado.get("panic"))

    # Banner de destaque conforme criticidade
    if panico_ativo:
        st.error(
            "**MODO PÂNICO ATIVO** — Ventilação forçada e alarme acionados.",
            icon=":material/emergency_home:",
        )
    elif risco == "PERIGO":
        st.error(
            "**NÍVEL DE PERIGO** — Concentração crítica detectada. Exaustão ativa.",
            icon=":material/error:",
        )
    elif risco == "ATENCAO":
        st.warning(
            "**NÍVEL DE ATENÇÃO** — Concentração elevada. Monitore o ambiente.",
            icon=":material/warning:",
        )

    # Estado dos atuadores (todos os 5 cards padronizados no mesmo tamanho)
    conexao = estado.get("connection")
    cor_conexao = "#22c55e" if conexao == "ONLINE" else ("#ef4444" if conexao == "OFFLINE" else "rgba(255,255,255,0.18)")
    cor_txt_conexao = "#22c55e" if conexao == "ONLINE" else ("#ef4444" if conexao == "OFFLINE" else None)

    cor_risco = {"NORMAL": "#22c55e", "ATENCAO": "#f59e0b", "PERIGO": "#ef4444"}.get(risco, "rgba(255,255,255,0.18)")
    cor_txt_risco = {"NORMAL": "#22c55e", "ATENCAO": "#f59e0b", "PERIGO": "#ef4444"}.get(risco)

    fan_ligado = estado.get("fan") == "ON"
    cor_fan = "#38bdf8" if fan_ligado else "rgba(255,255,255,0.18)"
    fan_valor = estado.get("fan", "—")
    fan_modo = estado.get("fan_mode", "—")

    buz_valor, buz_sub, buz_svg, buz_cor = status_buzzer(estado)
    cor_panico = "#ef4444" if panico_ativo else "rgba(255,255,255,0.18)"

    with st.container(border=True):
        s = st.columns(5)
        s[0].markdown(
            html_card_status(
                "ESP32",
                conexao or "—",
                subtitulo=f"ID: {DEVICE}",
                arquivo_icone="Conexão.svg",
                cor_borda=cor_conexao,
                cor_valor=cor_txt_conexao,
            ),
            unsafe_allow_html=True,
        )
        s[1].markdown(
            html_card_status(
                "Risco",
                risco or "—",
                subtitulo="Classificação local",
                svg_inline=INLINE_SVGS["risco"],
                cor_borda=cor_risco,
                cor_valor=cor_txt_risco,
            ),
            unsafe_allow_html=True,
        )
        s[2].markdown(
            html_card_status(
                "Cooler",
                fan_valor,
                subtitulo=f"Modo: {fan_modo}",
                arquivo_icone="Ventoinha.svg",
                cor_borda=cor_fan,
                cor_valor="#38bdf8" if fan_ligado else None,
                girar=fan_ligado,
            ),
            unsafe_allow_html=True,
        )
        s[3].markdown(
            html_card_status(
                "Buzzer",
                buz_valor,
                subtitulo=buz_sub,
                svg_inline=INLINE_SVGS[buz_svg],
                cor_borda=buz_cor,
                cor_valor="#ef4444" if buz_valor == "Tocando" else None,
            ),
            unsafe_allow_html=True,
        )
        s[4].markdown(
            html_card_status(
                "Pânico",
                "ATIVO" if panico_ativo else "Inativo",
                subtitulo="Acionamento manual",
                svg_inline=INLINE_SVGS["panico"],
                cor_borda=cor_panico,
                cor_valor="#ef4444" if panico_ativo else None,
            ),
            unsafe_allow_html=True,
        )

    with st.expander("Comandos rápidos", icon=":material/tune:", expanded=False):
        q1, q2, q3, q4 = st.columns(4)
        if q1.button("Ativar pânico", icon=":material/emergency_home:", type="primary", width="stretch", key="q_panic_on"):
            enviar("panic", "ATIVAR")
        if q2.button("Desativar pânico", icon=":material/check_circle:", width="stretch", key="q_panic_off"):
            enviar("panic", "DESATIVAR")
        if q3.button("Silenciar", icon=":material/volume_off:", width="stretch", key="q_mute"):
            enviar("mute", "SILENCIAR")
        if q4.button("Reativar", icon=":material/notifications_active:", width="stretch", key="q_unmute"):
            enviar("mute", "REATIVAR")

    if ultima is None:
        st.info("Aguardando telemetria da ESP32...", icon=":material/sensors:")
        return

    idade = (datetime.now().astimezone() - ultima.recebido_em).total_seconds()
    if idade > config.TELEMETRIA_TIMEOUT_S:
        st.warning(
            f"Última telemetria há {idade:.0f} s: os dados podem estar desatualizados.",
            icon=":material/schedule:",
        )
    else:
        st.caption(f"Última atualização: {ultima.recebido_em.strftime('%H:%M:%S')} (há {idade:.0f} s)")

    # Leituras principais
    st.subheader(":material/sensors: Leituras principais")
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
    st.subheader(":material/science: Outros gases")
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

    st.subheader(":material/show_chart: Histórico de telemetria")
    abas = st.tabs([":material/stacked_line_chart: Combinado", "CH₄", "CO₂", "Fumaça", "Temperatura"])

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

    st.subheader(":material/analytics: Histórico — Outros gases")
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
    st.subheader(":material/notifications: Últimos alertas")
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
