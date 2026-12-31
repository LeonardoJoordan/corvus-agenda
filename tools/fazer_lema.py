#!/usr/bin/env python3
"""Desenha o lema da marca ("Insistentemente eficiente!") em data/lema.svg.

    python tools/fazer_lema.py KaushanScript-Regular.ttf ["outro texto" destino.svg]

É desenho, não texto: as letras viram traços, com a mesma largura de data/marca.svg, e o programa não
precisa levar a fonte. A letra é a Kaushan Script (OFL, https://fonts.google.com/specimen/Kaushan+Script),
a que mais parece escrita com o pincel da marca. Outro idioma = outro arquivo, com o texto traduzido.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import (QFont, QFontDatabase, QGuiApplication, QImage, QPainter, QPainterPath,  # noqa: E402
                           QTransform)

from agenda import TAGLINE  # noqa: E402
from agenda.paperkit import brand  # noqa: E402


def commands(path: QPainterPath) -> str:
    """Só M, L, C e Z absolutos, como em marca.svg (é o que os dois programas leem)."""
    out, i, n = [], 0, path.elementCount()
    num = lambda e: f"{e.x:.1f} {e.y:.1f}".replace(".0", "")  # noqa: E731
    while i < n:
        e = path.elementAt(i)
        if e.type == QPainterPath.ElementType.MoveToElement:
            out.append(("Z" if out else "") + "M" + num(e))
        elif e.type == QPainterPath.ElementType.LineToElement:
            out.append("L" + num(e))
        else:                                       # curva: ela e os dois pontos seguintes
            out.append("C" + " ".join(num(path.elementAt(i + k)) for k in range(3)))
            i += 2
        i += 1
    return "".join(out) + "Z"


def check(path: QPainterPath) -> None:
    """Letra em cima de letra viraria um furo (o preenchimento é par-ímpar): as duas pinturas têm de ser iguais."""
    seen = []
    for rule in (Qt.WindingFill, Qt.OddEvenFill):
        path.setFillRule(rule)
        im = QImage(1632, 200, QImage.Format_Grayscale8)
        im.fill(255)
        p = QPainter(im)
        p.scale(4, 4)
        p.fillPath(path, Qt.black)
        p.end()
        seen.append(im)
    if seen[0] != seen[1]:
        sys.exit("há letras que se sobrepõem: elas ficariam furadas")


def main() -> None:
    app = QGuiApplication([])                                                              # noqa: F841
    font = QFont(QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(sys.argv[1]))[0])
    font.setPixelSize(200)
    text = sys.argv[2] if len(sys.argv) > 2 else TAGLINE
    target = Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / "data" / "lema.svg"
    path = QPainterPath()
    path.addText(0, 0, font, text)
    width = brand.strokes()[0].width()
    r = path.boundingRect()
    k = width / r.width()
    path = QTransform().scale(k, k).translate(-r.x(), -r.y()).map(path)
    check(path)
    target.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!-- O lema da marca, com a largura de marca.svg. Feito por tools/fazer_lema.py: letra Kaushan\n'
        '     Script (Pablo Impallari, OFL), em traços. Só M, L, C e Z absolutos. -->\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {r.height() * k:.1f}">\n'
        f'<title>{text}</title>\n'
        f'<path id="lema" fill="#10264A" fill-rule="evenodd" d="{commands(path)}"/>\n</svg>\n', "utf-8")
    print(f"{target}: {width:g} x {r.height() * k:.1f}, linha de base em {-r.y() * k:.1f}")


if __name__ == "__main__":
    main()
