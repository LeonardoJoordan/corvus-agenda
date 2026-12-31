"""O programa dentro do Flatpak (packaging/flatpak). Fora dele, inside() é falso e nada muda.

O sandbox esconde do programa quase tudo o que é do sistema. O que a agenda precisa de fora:
- os dados: são as mesmas pastas da versão AppImage (o manifesto libera só elas, e o lançador
  aponta as variáveis XDG para lá), então trocar de um para o outro não perde nada;
- os programas instalados e os ícones deles: /run/host, só leitura;
- quais estão abertos: os processos não aparecem, as janelas do X11 sim (agenda/blockers.py);
- uma agenda só na tela: cada abertura tem o seu XDG_RUNTIME_DIR, menos a pasta do shared_dir().
"""
from __future__ import annotations

import os
from pathlib import Path

APP_ID = "com.leobelisario.CorvusAgenda"
LAUNCHER = "corvus-agenda"              # /app/bin, dentro do sandbox
HOST = Path("/run/host")


def inside() -> bool:
    return os.environ.get("FLATPAK_ID") == APP_ID


def shared_dir() -> str:
    """A única pasta de execução que o sandbox e o sistema enxergam no mesmo lugar."""
    return os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), "app", APP_ID)


def on_host(path: Path) -> Path:
    """Onde uma pasta do sistema aparece aqui dentro: o /usr do sandbox é o do runtime."""
    return HOST / path.relative_to("/") if inside() and path.parts[:2] == ("/", "usr") else path
