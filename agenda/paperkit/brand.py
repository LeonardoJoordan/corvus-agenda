"""Os traços da marca "Corvus Agenda" (data/marca.svg) e do lema dela (data/lema.svg), prontos para
pintar.

Os mesmos arquivos servem ao site e aos documentos; aqui só entram os comandos que eles usam
(M, L, C e Z absolutos), para não depender do módulo QtSvg no pacote."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainterPath

DATA = Path(__file__).resolve().parents[2] / "data"
_TOKEN = re.compile(r"[MLCZ]|-?\d+(?:\.\d+)?")


def _path(d: str) -> QPainterPath:
    out, cmd, nums = QPainterPath(), "", []
    out.setFillRule(Qt.OddEvenFill)
    need = {"M": 2, "L": 2, "C": 6}
    for tok in _TOKEN.findall(d):
        if tok == "Z":
            out.closeSubpath()
        elif tok in need:
            cmd, nums = tok, []
        else:
            nums.append(float(tok))
            if len(nums) == need[cmd]:
                {"M": out.moveTo, "L": out.lineTo, "C": out.cubicTo}[cmd](*nums)
                nums = []
    return out


@lru_cache(maxsize=2)
def strokes(name: str = "marca") -> tuple[QRectF, dict[str, QPainterPath]]:
    """(caixa do desenho, traços). "marca": "nome" (letras) e "risco" (pincelada); "lema": "lema"."""
    root = ElementTree.parse(DATA / f"{name}.svg").getroot()
    box = QRectF(*(float(v) for v in root.get("viewBox").split()))
    return box, {p.get("id"): _path(p.get("d")) for p in root.iter() if p.tag.endswith("path")}
