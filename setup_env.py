#!/usr/bin/env python3
"""Script de setup rápido do Cinder Gas Monitor.

Cria o ambiente virtual (.venv), instala as dependências de requirements.txt
e prepara o arquivo backend/.env de forma interativa (ou automática com --yes).

Uso:
    python setup_env.py
    python setup_env.py --yes
    python setup_env.py --run
"""

from __future__ import annotations

import argparse
import getpass
import os
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
VENV_DIR = ROOT_DIR / ".venv"
REQUIREMENTS_FILE = ROOT_DIR / "requirements.txt"
ENV_EXAMPLE_FILE = ROOT_DIR / "backend" / ".env.example"
ENV_FILE = ROOT_DIR / "backend" / ".env"


def venv_python() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def ler_env_arquivo(caminho: Path) -> dict[str, str]:
    dados: dict[str, str] = {}
    if not caminho.exists():
        return dados
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        dados[chave.strip()] = valor.strip()
    return dados


def escrever_env_arquivo(caminho: Path, valores: dict[str, str]) -> None:
    linhas = [f"{chave}={valor}" for chave, valor in valores.items()]
    caminho.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def criar_venv() -> Path:
    py = venv_python()
    if py.exists():
        print(f"[1/3] Ambiente virtual já existe em: {VENV_DIR}")
        return py

    print(f"[1/3] Criando ambiente virtual em {VENV_DIR}...")
    subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)], check=True)
    print("      Ambiente virtual criado com sucesso.")
    return py


def instalar_dependencias(py: Path) -> None:
    if not REQUIREMENTS_FILE.exists():
        print(f"[2/3] Aviso: {REQUIREMENTS_FILE} não encontrado, pulando instalação.")
        return

    print("[2/3] Instalando dependências de requirements.txt...")
    subprocess.run([str(py), "-m", "pip", "install", "--upgrade", "pip"], check=False)
    subprocess.run([str(py), "-m", "pip", "install", "-r", str(REQUIREMENTS_FILE)], check=True)
    print("      Dependências instaladas com sucesso.")


def perguntar(rotulo: str, padrao: str, secreto: bool = False) -> str:
    dica = f" [{padrao}]" if padrao and not secreto else ""
    prompt = f"      {rotulo}{dica}: "
    resposta = getpass.getpass(prompt) if secreto else input(prompt)
    resposta = resposta.strip()
    return resposta if resposta else padrao


def configurar_env(automatico: bool) -> None:
    print("[3/3] Configurando backend/.env...")
    padroes = {
        "MQTT_HOST": "broker.hivemq.com",
        "MQTT_PORT": "1883",
        "MQTT_USER": "",
        "MQTT_PASSWORD": "",
        "MQTT_BASE_TOPIC": "cinder",
        "DEVICE_ID": "esp32",
        "DASHBOARD_REFRESH_S": "5",
        "TELEMETRIA_TIMEOUT_S": "20",
    }
    padroes.update(ler_env_arquivo(ENV_EXAMPLE_FILE))

    if ENV_FILE.exists():
        if automatico:
            print(f"      {ENV_FILE} já existe; mantendo arquivo atual.")
            return
        resp = input("      backend/.env já existe. Deseja reconfigurar? [s/N]: ").strip().lower()
        if resp not in {"s", "sim", "y", "yes"}:
            print("      Mantendo backend/.env atual.")
            return
        padroes.update(ler_env_arquivo(ENV_FILE))

    if automatico:
        escrever_env_arquivo(ENV_FILE, padroes)
        print(f"      {ENV_FILE} criado com valores padrão.")
        return

    print("      Pressione Enter para aceitar o valor padrão entre colchetes.")
    valores = dict(padroes)
    valores["MQTT_HOST"] = perguntar("Host do broker MQTT", valores["MQTT_HOST"])
    valores["MQTT_PORT"] = perguntar("Porta do broker MQTT", valores["MQTT_PORT"])
    valores["MQTT_USER"] = perguntar("Usuário MQTT (vazio se público)", valores["MQTT_USER"])
    if valores["MQTT_USER"]:
        valores["MQTT_PASSWORD"] = perguntar("Senha MQTT", valores["MQTT_PASSWORD"], secreto=True)
    else:
        valores["MQTT_PASSWORD"] = ""
    valores["DEVICE_ID"] = perguntar("ID do dispositivo (tópico)", valores["DEVICE_ID"])
    valores["DASHBOARD_REFRESH_S"] = perguntar("Intervalo de atualização do dashboard (s)", valores["DASHBOARD_REFRESH_S"])

    escrever_env_arquivo(ENV_FILE, valores)
    print(f"      {ENV_FILE} salvo com sucesso.")


def imprimir_proximos_passos() -> None:
    print("\nSetup concluído! Próximos passos:\n")
    if os.name == "nt":
        print("  1. Ative o ambiente virtual:")
        print(r"     .\.venv\Scripts\Activate.ps1")
    else:
        print("  1. Ative o ambiente virtual:")
        print("     source .venv/bin/activate")
    print("\n  2. Inicie o dashboard:")
    print("     streamlit run dashboard/app.py")
    print("\n  (Opcional) Para acessar pelo celular na mesma rede Wi-Fi:")
    print("     streamlit run dashboard/app.py --server.address 0.0.0.0\n")


def executar_dashboard(py: Path) -> None:
    print("\nIniciando o dashboard...")
    subprocess.run([str(py), "-m", "streamlit", "run", str(ROOT_DIR / "dashboard" / "app.py")], check=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Setup automático do ambiente do Cinder Gas Monitor.")
    parser.add_argument(
        "-y", "--yes",
        action="store_true",
        help="Modo não interativo: cria .env com os valores padrão sem perguntar.",
    )
    parser.add_argument(
        "--skip-install",
        action="store_true",
        help="Pula a instalação das dependências do requirements.txt.",
    )
    parser.add_argument(
        "--run",
        action="store_true",
        help="Inicia o dashboard automaticamente ao final do setup.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    print("=== Cinder Gas Monitor — Setup ===\n")

    try:
        py = criar_venv()
        if not args.skip_install:
            instalar_dependencias(py)
        else:
            print("[2/3] Instalação de dependências ignorada (--skip-install).")
        configurar_env(automatico=args.yes)
    except subprocess.CalledProcessError as exc:
        print(f"\nErro ao executar comando (código {exc.returncode}).", file=sys.stderr)
        return exc.returncode
    except KeyboardInterrupt:
        print("\nSetup cancelado pelo usuário.")
        return 130

    imprimir_proximos_passos()

    if args.run:
        executar_dashboard(py)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
