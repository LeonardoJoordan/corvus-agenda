"""Gera os ícones do programa a partir do desenho em SVG.

    python tools/make_icons.py                  # refaz tudo a partir de assets/icons/corvus-agenda.svg
    python tools/make_icons.py NOVO.svg         # troca o desenho e refaz tudo

Saída em assets/icons/:
  corvus-agenda.svg       o desenho (menus do Linux e fonte de todos os outros)
  corvus-agenda.png       512 px (janela, AppImage) e corvus-agenda-256.png (bandeja)
  corvus-agenda.ico       Windows, de 16 a 256 px
  corvus-agenda.icns      macOS, de 16 a 1024 px

Ao trocar o desenho, os recortes (clip-path) são aplicados nas próprias formas: o Qt, que desenha
os ícones do KDE e os daqui, ignora clip-path e deixaria manchas pretas onde a forma sobra.
"""
from __future__ import annotations

import re
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter, QPainterPath
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "icons"
SOURCE = OUT / "corvus-agenda.svg"
TITLE = "Corvus Agenda"
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
# tipo do bloco no .icns → lado em pixels (PNG dentro, macOS 10.7 em diante). Os "@2x" repetem o tamanho.
ICNS_TYPES = ((b"icp4", 16), (b"icp5", 32), (b"ic11", 32), (b"ic12", 64), (b"ic07", 128), (b"ic13", 256),
              (b"ic08", 256), (b"ic14", 512), (b"ic09", 512), (b"ic10", 1024))
SVG = "http://www.w3.org/2000/svg"
MASTER = 1024


# ---- trocar o desenho ------------------------------------------------------------

def parse_path(d: str) -> QPainterPath:
    """Um path só com comandos absolutos M L H V C Q Z (o que os desenhos daqui usam)."""
    path, cmd, nums = QPainterPath(), "", []
    path.setFillRule(Qt.WindingFill)
    need = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Q": 4}
    for tok in re.findall(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?", d):
        if tok.isalpha():
            if tok == "Z" or tok == "z":
                path.closeSubpath()
                cmd = ""
            elif tok in need:
                cmd = tok
            else:
                raise ValueError(f"comando de path sem suporte: {tok}")
            nums = []
            continue
        nums.append(float(tok))
        if not cmd:
            raise ValueError("número solto no path")
        if len(nums) < need[cmd]:
            continue
        at = path.currentPosition()
        if cmd == "M":
            path.moveTo(*nums)
            cmd = "L"                       # os pares seguintes são linhas
        elif cmd == "L":
            path.lineTo(*nums)
        elif cmd == "H":
            path.lineTo(nums[0], at.y())
        elif cmd == "V":
            path.lineTo(at.x(), nums[0])
        elif cmd == "C":
            path.cubicTo(*nums)
        else:
            path.quadTo(*nums)
        nums = []
    return path


def path_data(path: QPainterPath) -> str:
    def n(v: float) -> str:
        return f"{v:.2f}".rstrip("0").rstrip(".")
    out, i = [], 0
    while i < path.elementCount():
        e = path.elementAt(i)
        if e.type == QPainterPath.MoveToElement:
            out.append(("Z" if out else "") + f"M{n(e.x)} {n(e.y)}")
        elif e.type == QPainterPath.LineToElement:
            out.append(f"L{n(e.x)} {n(e.y)}")
        else:                               # curva: este e os dois pontos seguintes
            pts = [path.elementAt(i + k) for k in range(3)]
            out.append("C" + " ".join(f"{n(p.x)} {n(p.y)}" for p in pts))
            i += 2
        i += 1
    return "".join(out) + ("Z" if out else "")


def bake_clips(root: ET.Element) -> int:
    """Troca cada <g clip-path> pelas formas já recortadas. Devolve quantas mudou."""
    clips = {c.get("id"): c for c in root.iter(f"{{{SVG}}}clipPath")}
    done = 0
    for g in list(root.iter(f"{{{SVG}}}g")):
        ref = re.fullmatch(r"url\(#([^)]+)\)", g.get("clip-path", ""))
        if not ref:
            continue
        shape = QPainterPath()
        for p in clips[ref.group(1)].iter(f"{{{SVG}}}path"):
            shape.addPath(parse_path(p.get("d")))
        for p in list(g):
            if p.tag != f"{{{SVG}}}path" or p.get("transform"):
                raise ValueError("só sei recortar <path> sem transform")
            cut = path_data(parse_path(p.get("d")).intersected(shape))
            if cut:
                p.set("d", cut)
            else:
                g.remove(p)
            done += 1
        del g.attrib["clip-path"]
    for parent in list(root.iter()):
        for child in list(parent):
            if child.tag == f"{{{SVG}}}clipPath":
                parent.remove(child)
    return done


def import_svg(src: Path) -> None:
    ET.register_namespace("", SVG)
    root = ET.fromstring(src.read_text(encoding="utf-8"))
    title = root.find(f"{{{SVG}}}title")
    if title is None:
        title = ET.Element(f"{{{SVG}}}title")
        root.insert(0, title)
    title.text = TITLE
    n = bake_clips(root)
    if root.find(f".//*[@clip-path]") is not None:
        raise ValueError("sobrou um clip-path fora de um <g>")
    OUT.mkdir(parents=True, exist_ok=True)
    SOURCE.write_text(ET.tostring(root, encoding="unicode") + "\n", encoding="utf-8")
    print(f"desenho trocado ({n} formas recortadas)")


# ---- os arquivos -------------------------------------------------------------------

def render(size: int, svg: Path = SOURCE) -> QImage:
    r = QSvgRenderer(str(svg))
    if not r.isValid() or r.viewBoxF().width() != r.viewBoxF().height():
        raise ValueError(f"desenho inválido (precisa ser um SVG quadrado): {svg}")
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    r.render(p, QRectF(0, 0, size, size))
    p.end()
    return img


def scaled(img: QImage, size: int) -> QImage:
    return img if img.width() == size else img.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def png_bytes(img: QImage) -> bytes:
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(data)


def write_ico(img: QImage, path: Path) -> None:
    pngs = [png_bytes(scaled(img, s)) for s in ICO_SIZES]
    head = struct.pack("<HHH", 0, 1, len(pngs))
    offset = len(head) + 16 * len(pngs)
    entries, blobs = b"", b""
    for s, data in zip(ICO_SIZES, pngs):
        entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    path.write_bytes(head + entries + blobs)


def write_icns(img: QImage, path: Path) -> None:
    body = b""
    for kind, size in ICNS_TYPES:
        data = png_bytes(scaled(img, size))
        body += kind + struct.pack(">I", 8 + len(data)) + data
    path.write_bytes(b"icns" + struct.pack(">I", 8 + len(body)) + body)


def main() -> int:
    app = QGuiApplication(sys.argv[:1])  # noqa: F841 (o QImage precisa de uma instância)
    try:
        if len(sys.argv) > 1:
            import_svg(Path(sys.argv[1]))
        img = render(MASTER)
    except (OSError, ValueError, ET.ParseError, KeyError) as e:
        print(f"não deu: {e}", file=sys.stderr)
        return 1
    scaled(img, 512).save(str(OUT / "corvus-agenda.png"))
    scaled(img, 256).save(str(OUT / "corvus-agenda-256.png"))
    write_ico(img, OUT / "corvus-agenda.ico")
    write_icns(img, OUT / "corvus-agenda.icns")
    for f in sorted(OUT.iterdir()):
        print(f"{f.relative_to(ROOT)}  {max(1, f.stat().st_size // 1024)} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
