# Guia Rápido de Montagem — Cooler 5V com Transistor 2N2222

Guia de consulta rápida para montar o acionamento do ventilador 5V (100 mA) na protoboard usando **2N2222**, **resistor 1 kΩ**, **diodo 1N4007** e **capacitor 1000 µF 10V**, com o firmware já gravado em modo **ativo em `HIGH`** (`GPIO 25`).

---

## Componentes
- **1x Transistor NPN `2N2222`** (encapsulamento TO-92)
- **1x Resistor `1 kΩ`**
- **1x Diodo `1N4007`**
- **1x Capacitor eletrolítico `1000 µF 10V`**
- **Motor / cooler 5V (100 mA)**
- **Fonte externa 5V 700 mA** (compartilhada com MQ-4 e MQ-135)

---

## Esquema de Ligação

```text
  FONTE 5V 700mA
  ┌──────────────────┐
  │ +5V ──┬──────────┴───┬───► (+) Motor 5V (fio vermelho)
  │       │              │
  │    [+]│           [1N4007]  ◄── FAIXA PRATEADA virada para o +5V!
  │   1000µF 10V         │
  │    [-]│              ├───► (-) Motor 5V (fio preto)
  │       │              │
  │       │            (C) Coletor  (pino da DIREITA)
  │       │  GPIO 25 ──[ 1 kΩ ]── (B) Base (pino do MEIO)  [2N2222]
  │       │            (E) Emissor  (pino da ESQUERDA)
  │       │              │
  │ GND ──┴──────────────┴───► GND comum (fonte 5V + ESP32)
  └──────────────────┘
```

---

## Atenção às Polaridades (Conferir Antes de Ligar!)

1. **Pinagem do `2N2222` (olhando a face reta/escrita virada para você):**
   - **Esquerda (`E` — Emissor):** direto no **`GND`** da fonte 5V.
   - **Meio (`B` — Base):** vai no **resistor `1 kΩ`**, e o outro lado do resistor vai direto no **`GPIO 25`** da ESP32 *(sem passar pelo conversor de nível lógico)*.
   - **Direita (`C` — Coletor):** vai no fio **negativo (`-` / preto)** do motor.
2. **Diodo `1N4007` (em paralelo com os fios do motor):**
   - Lado com a **faixa prateada (cátodo)** → **`+5V`** (junto com o fio `+` do motor).
   - Lado **sem faixa (ânodo)** → **Coletor (`C`)** do 2N2222 (junto com o fio `-` do motor).
   - *Atenção: nunca inverta o diodo, senão causa curto quando o transistor ligar.*
3. **Capacitor `1000 µF 10V` (no barramento da fonte 5V):**
   - Perna **mais longa (`+`)** → **`+5V`** da fonte.
   - Lado com a **faixa branca/cinza (`-`, perna mais curta)** → **`GND`** da fonte.
4. **GND comum:**
   - O `GND` da fonte 5V deve estar ligado ao `GND` da ESP32 (como já está via barramento/conversor), mas o **Emissor (`E`) do 2N2222** e o **`-` do capacitor** ficam **direto no barramento GND da fonte 5V**.

---

## Checklist de Teste (antes da apresentação)

1. **Conferência visual:** verifique `E - B - C` do 2N2222, faixa prateada do `1N4007` no `+5V` e faixa `-` do capacitor no `GND`.
2. **Ligar alimentação:** ligue a fonte 5V e a USB da ESP32 — o LED deve ficar **verde (`NORMAL`)** e o motor **parado**.
3. **Testar acionamento manual:**
   - Aperte o **Botão 1 (Pânico)** na placa → LED vermelho, buzzer toca e motor liga. Aperte de novo → tudo volta ao normal.
   - No dashboard, teste **Cooler → Ligar / Desligar / Auto**.
4. **Aquecimento dos sensores MQ:** deixe ligado **1 a 2 minutos** em ar limpo antes de demonstrar.

---

## Atalhos Úteis na Hora da Apresentação

- **Trocar de Wi-Fi (ex.: conectar no roteador do celular):**
  1. Segure **Botão 1 + Botão 2 juntos por 2 segundos** até o **LED ficar azul**.
  2. No celular/notebook, conecte no Wi-Fi **`Cinder-Gas-Monitor`** (senha: **`cinder123`**).
  3. Escolha a rede Wi-Fi da sala/celular, confira o broker **`broker.hivemq.com`** porta **`1883`** e salve.
- **Recalibrar sensores MQ em ar limpo:**
  - Pelo dashboard: barra lateral → **Calibração remota (R0)** → marcar confirmação → **Calibrar sensores**.
  - Ou físico: segurar **Botão 2** e dar um toque no botão **`EN`** da ESP32 (soltar quando o LED acender azul).
- **Rodar o dashboard localmente no notebook (se não usar o link do Streamlit Cloud):**
  ```powershell
  git pull
  python setup_env.py --yes --run
  ```
