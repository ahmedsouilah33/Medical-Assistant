"""
Démarre l'API sur 127.0.0.1. Si le port demandé est déjà pris (WinError 10048),
utilise automatiquement le premier port libre suivant.
Usage : python run.py
Variable d'environnement optionnelle : API_PORT (défaut 12717).
"""
from __future__ import annotations

import os
import socket
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

HOST = os.environ.get("API_HOST", "127.0.0.1")
PREFERRED = int(os.environ.get("API_PORT", "12717"))
MAX_TRIES = 40


def pick_free_port(host: str, start: int) -> int:
    for port in range(start, start + MAX_TRIES):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
            except OSError:
                continue
            return port
    msg = f"Aucun port libre entre {start} et {start + MAX_TRIES - 1} sur {host}"
    raise RuntimeError(msg)


if __name__ == "__main__":
    port = pick_free_port(HOST, PREFERRED)
    if port != PREFERRED:
        print(f"[run] Le port {PREFERRED} est occupé ; démarrage sur le port {port}.")
    print(f"[run] http://{HOST}:{port}/docs")
    uvicorn.run("main:app", host=HOST, port=port, reload=False)
