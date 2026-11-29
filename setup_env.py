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
import threading
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
VENV_DIR = ROOT_DIR / ".venv"
REQUIREMENTS_FILE = ROOT_DIR / "requirements.txt"
ENV_EXAMPLE_FILE = ROOT_DIR / "backend" / ".env.example"
ENV_FILE = ROOT_DIR / "backend" / ".env"


def _suporta_cor() -> bool:
    if os.getenv("NO_COLOR") or not sys.stdout.isatty():
        return False
    if os.name == "nt":
        os.system("")  # habilita sequências ANSI no terminal do Windows
    return True


USAR_COR = _suporta_cor()


def _c(texto: str, codigo: str) -> str:
    if not USAR_COR:
        return texto
    return f"\033[{codigo}m{texto}\033[0m"


def bold(texto: str) -> str:
    return _c(texto, "1")


def dim(texto: str) -> str:
    return _c(texto, "2")


def cyan(texto: str) -> str:
    return _c(texto, "36")


def green(texto: str) -> str:
    return _c(texto, "32")


def yellow(texto: str) -> str:
    return _c(texto, "33")


def red(texto: str) -> str:
    return _c(texto, "31")


def passo(indice: int, total: int, titulo: str) -> None:
    print(f"\n{cyan(bold(f'[{indice}/{total}]'))} {bold(titulo)}")


def ok(msg: str) -> None:
    print(f"      {green('✓')} {msg}")


def aviso(msg: str) -> None:
    print(f"      {yellow('!')} {msg}")


def erro(msg: str) -> None:
    print(f"      {red('✗')} {msg}", file=sys.stderr)


def executar_com_spinner(cmd: list[str], mensagem: str, verbose: bool = False) -> None:
    if verbose:
        subprocess.run(cmd, check=True)
        return

    frames = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏") if USAR_COR else ("|", "/", "-", "\\")
    concluido = threading.Event()

    def animar() -> None:
        i = 0
        while not concluido.is_set():
            frame = cyan(frames[i % len(frames)])
            sys.stdout.write(f"\r      {frame} {mensagem}")
            sys.stdout.flush()
            i += 1
            time.sleep(0.09)

    thread = threading.Thread(target=animar, daemon=True)
    thread.start()
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    finally:
        concluido.set()
        thread.join()
        sys.stdout.write("\r" + " " * (len(mensagem) + 12) + "\r")
        sys.stdout.flush()

    if proc.returncode != 0:
        erro(f"Falha ao executar: {' '.join(cmd)}")
        detalhes = (proc.stderr or proc.stdout or "").strip()
        if detalhes:
            print(dim(detalhes), file=sys.stderr)
        raise subprocess.CalledProcessError(proc.returncode, cmd)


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


def contar_pacotes(caminho: Path) -> int:
    linhas = [
        l.strip()
        for l in caminho.read_text(encoding="utf-8").splitlines()
        if l.strip() and not l.strip().startswith("#")
    ]
    return len(linhas)


def criar_venv(verbose: bool) -> Path:
    passo(1, 3, "Ambiente virtual (.venv)")
    py = venv_python()
    if py.exists():
        ok(f"Já existe em {dim(str(VENV_DIR))}")
        return py

    executar_com_spinner(
        [sys.executable, "-m", "venv", str(VENV_DIR)],
        "Criando ambiente virtual...",
        verbose=verbose,
    )
    ok(f"Criado em {dim(str(VENV_DIR))}")
    return py


def instalar_dependencias(py: Path, verbose: bool) -> None:
    passo(2, 3, "Dependências (requirements.txt)")
    if not REQUIREMENTS_FILE.exists():
        aviso(f"{REQUIREMENTS_FILE} não encontrado, pulando instalação.")
        return

    qtd = contar_pacotes(REQUIREMENTS_FILE)
    cmd = [
        str(py), "-m", "pip", "install",
        "--disable-pip-version-check",
        "-r", str(REQUIREMENTS_FILE),
    ]
    if not verbose:
        cmd.insert(4, "--quiet")

    executar_com_spinner(
        cmd,
        f"Instalando {qtd} pacotes (pode levar alguns segundos)...",
        verbose=verbose,
    )
    ok(f"{qtd} pacotes instalados e prontos.")


def perguntar(rotulo: str, padrao: str, secreto: bool = False) -> str:
    dica = f" {dim(f'[{padrao}]')}" if padrao and not secreto else ""
    prompt = f"      {rotulo}{dica}: "
    resposta = getpass.getpass(prompt) if secreto else input(prompt)
    resposta = resposta.strip()
    return resposta if resposta else padrao


def configurar_env(automatico: bool) -> None:
    passo(3, 3, "Configuração (backend/.env)")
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
            ok("backend/.env já existe; mantendo arquivo atual.")
            return
        resp = input(f"      backend/.env já existe. Deseja reconfigurar? {dim('[s/N]')}: ").strip().lower()
        if resp not in {"s", "sim", "y", "yes"}:
            ok("Mantendo backend/.env atual.")
            return
        padroes.update(ler_env_arquivo(ENV_FILE))

    if automatico:
        escrever_env_arquivo(ENV_FILE, padroes)
        ok("backend/.env criado com valores padrão.")
        return

    print(f"      {dim('Pressione Enter para aceitar o valor padrão entre colchetes.')}")
    valores = dict(padroes)
    valores["MQTT_HOST"] = perguntar("Host do broker MQTT", valores["MQTT_HOST"])
    valores["MQTT_PORT"] = perguntar("Porta do broker MQTT", valores["MQTT_PORT"])
    valores["MQTT_USER"] = perguntar("Usuário MQTT (vazio se público)", valores["MQTT_USER"])
    if valores["MQTT_USER"]:
        valores["MQTT_PASSWORD"] = perguntar("Senha MQTT", valores["MQTT_PASSWORD"], secreto=True)
    else:
        valores["MQTT_PASSWORD"] = ""
    valores["DEVICE_ID"] = perguntar("ID do dispositivo (tópico)", valores["DEVICE_ID"])
    valores["DASHBOARD_REFRESH_S"] = perguntar(
        "Intervalo de atualização do dashboard (s)",
        valores["DASHBOARD_REFRESH_S"],
    )

    escrever_env_arquivo(ENV_FILE, valores)
    ok("backend/.env salvo com sucesso.")


def imprimir_proximos_passos() -> None:
    print(f"\n{green(bold('✓ Setup concluído!'))} Próximos passos:\n")
    if os.name == "nt":
        print(f"  1. Ative o ambiente virtual:\n     {cyan(r'.\.venv\Scripts\Activate.ps1')}")
    else:
        print(f"  1. Ative o ambiente virtual:\n     {cyan('source .venv/bin/activate')}")
    print(f"\n  2. Inicie o dashboard:\n     {cyan('streamlit run dashboard/app.py')}")
    print(f"\n  {dim('(Opcional) Para acessar pelo celular na mesma rede Wi-Fi:')}")
    print(f"     {cyan('streamlit run dashboard/app.py --server.address 0.0.0.0')}\n")


def executar_dashboard(py: Path) -> None:
    print(f"\n{cyan(bold('Iniciando o dashboard...'))} {dim('(Ctrl+C para encerrar)')}\n")
    try:
        subprocess.run([str(py), "-m", "streamlit", "run", str(ROOT_DIR / "dashboard" / "app.py")], check=True)
    except KeyboardInterrupt:
        print(f"\n{yellow('Dashboard encerrado.')}")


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
        "-v", "--verbose",
        action="store_true",
        help="Exibe a saída completa do pip durante a instalação.",
    )
    parser.add_argument(
        "--run",
        action="store_true",
        help="Inicia o dashboard automaticamente ao final do setup.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    print(f"\n{bold(cyan('🔥 Cinder Gas Monitor'))} {dim('— Setup do Ambiente')}")

    try:
        py = criar_venv(verbose=args.verbose)
        if not args.skip_install:
            instalar_dependencias(py, verbose=args.verbose)
        else:
            passo(2, 3, "Dependências (requirements.txt)")
            aviso("Instalação ignorada (--skip-install).")
        configurar_env(automatico=args.yes)
    except subprocess.CalledProcessError as exc:
        return exc.returncode
    except KeyboardInterrupt:
        print(f"\n{yellow('Setup cancelado pelo usuário.')}")
        return 130

    imprimir_proximos_passos()

    if args.run:
        executar_dashboard(py)
    elif not args.yes:
        try:
            resp = input(f"Deseja iniciar o dashboard agora? {dim('[S/n]')}: ").strip().lower()
        except KeyboardInterrupt:
            print(f"\n{yellow('Setup encerrado.')}")
            return 0
        if resp in {"", "s", "sim", "y", "yes"}:
            executar_dashboard(py)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
