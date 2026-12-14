#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "Python 3 não encontrado."
  exit 1
fi

if [ ! -d ".mouseqr-venv" ]; then
  "$PYTHON" -m venv .mouseqr-venv || {
    echo "Falha ao criar o ambiente virtual."
    echo "No Linux Mint/Ubuntu, execute:"
    echo "sudo apt install python3-venv python3-tk scrot"
    exit 1
  }
fi

".mouseqr-venv/bin/python" -m pip install --upgrade pip
".mouseqr-venv/bin/python" -m pip install -r requirements.txt
exec ".mouseqr-venv/bin/python" MouseQR.py
