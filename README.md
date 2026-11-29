# 🔥 Cinder Gas Monitor

Sistema embarcado e plataforma de monitoramento em tempo real para detecção e mitigação de vazamento de gases e anomalias térmicas, arquitetado sobre **ESP32** com comunicação via **MQTT** e dashboard interativo em **Streamlit**.

## Visão Geral

- **Monitoramento contínuo:** leitura dos sensores **MQ-4** (metano/GLP/propano/H₂/fumaça), **MQ-135** (CO₂/CO/álcool/NH₄/tolueno/acetona) e **DS18B20** (temperatura).
- **Classificação de risco e atuação local:** categoriza o ambiente em **Normal**, **Atenção** e **Perigo** (com confirmação de leituras consecutivas contra ruído), acionando localmente sinalização visual (LED RGB), alarme sonoro (buzzer) e ventilação forçada (relé/cooler).
- **Redundância física:** painel local com botões de **Pânico** (exaustão e alarme imediatos), **Silenciar alarme** (60 s), recalibração de `R0` e abertura do portal Wi-Fi/MQTT.
- **Dashboard remoto responsivo:** visualização em tempo real de telemetria, gráficos individuais e combinados, filtro de período, histórico de alertas e envio de comandos remotos (`fan`, `mute`, `panic`, `calibrate`), adaptado para desktop e celular.

---

## Estrutura do Repositório

```text
cinder-gas-monitor/
├── dashboard/              # Interface web responsiva (Streamlit + Plotly)
│   └── app.py
├── backend/                # Cliente MQTT, modelos Pydantic e camada de dados
│   ├── config.py           # Carrega .env e st.secrets (Streamlit Cloud)
│   ├── models.py           # Leitura, EstadoAtuadores e Evento
│   ├── .env.example
│   ├── data/               # Repositório em memória (futuro SQLite em db.py)
│   └── ingestor/           # Cliente MQTT, handlers e ponto de entrada standalone
├── firmware/               # Código da ESP32
│   ├── firmware_device/    # Firmware principal (veja README próprio)
│   └── firmware_debug/     # Sketch auxiliar de diagnóstico
├── .streamlit/             # Configurações do Streamlit (mobile / Cloud)
├── tests/                  # Suíte de testes automatizados (pytest)
├── setup_env.py            # Script de setup automático (.venv, pip e .env)
└── requirements.txt
```

> Para pinagem, calibração de sensores MQ, configuração Wi-Fi/MQTT e contrato completo de tópicos da ESP32, consulte [firmware/firmware_device/README.md](firmware/firmware_device/README.md).

---

## Como Rodar Localmente

### Opção rápida (script automático)
Cria o `.venv`, instala as dependências e configura o `backend/.env` de forma interativa:
```powershell
python setup_env.py
```
*(Use `python setup_env.py --yes --run` para configurar tudo com os padrões e já abrir o dashboard.)*

### Opção manual

#### 1. Ambiente Python
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

#### 2. Configuração
Copie `backend/.env.example` para `backend/.env` e ajuste se necessário (por padrão usa `broker.hivemq.com`):
```powershell
Copy-Item backend\.env.example backend\.env
```

#### 3. Executar o Dashboard
```powershell
streamlit run dashboard/app.py
```

Para acessar pelo **celular na mesma rede Wi-Fi**, inicie com:
```powershell
streamlit run dashboard/app.py --server.address 0.0.0.0
```
E abra `http://<IP-DO-PC>:8501` no navegador do celular.

### 4. Executar apenas o Ingestor (opcional)
```powershell
python -m backend.ingestor.main
```

---

## Deploy no Streamlit Community Cloud

1. Acesse [share.streamlit.io](https://share.streamlit.io) e clique em **Create app**.
2. Selecione este repositório, branch `main` e defina **Main file path** como `dashboard/app.py`.
3. *(Opcional)* Configure variáveis em **Advanced settings → Secrets** (ex.: `MQTT_HOST`, `MQTT_PORT`, `MQTT_USER`, `MQTT_PASSWORD`, `DEVICE_ID`).
4. Clique em **Deploy**.

---

## To-Do

- [ ] **Persistência em SQLite:** implementar `backend/data/db.py` e repositório SQLite para manter histórico após reinícios e desacoplar ingestor e dashboard.
- [x] **Testes automatizados (`pytest`):** suíte em `tests/` cobrindo modelos Pydantic, handlers MQTT, cliente MQTT e repositório.
- [x] **Taxa de variação no firmware:** detecção por velocidade de aumento da concentração de gás (`CH₄` e `CO₂`) em `calculateRisk()`.
- [x] **Segurança MQTT no firmware:** suporte a autenticação (`user`/`password`), `device_id` configurável e `clientId` único com sufixo do MAC.
- [x] **Tópico `buttons` no backend:** handler registrado para `cinder/<device>/buttons` em `backend/ingestor/handlers.py`.
