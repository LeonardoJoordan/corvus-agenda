"""O desenho do corvo de dobradura: facetas chapadas sobre a pose que o movimento calculou.

As peças vêm do desenho aprovado pelo usuário (feito no Astra) e ficam nas coordenadas dele;
a asa é uma dobradura em 3D de seis pontos, que se abre a partir das facetas do corpo.
`paint` pinta com o quadril em (0, 0), sem sorteio nenhum: o mesmo estado dá a mesma imagem.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPolygonF

from .motion import HIP, NECK, TAIL, State, mix, rot, smooth

# ---- peças: (cor, pontos) ---------------------------------------------------------
TAIL_ART = [
    ("#151827", ((53, 42), (4, 75), (13, 84), (59, 53))),
    ("#384156", ((4, 75), (32, 54), (48, 49))),
    ("#242c40", ((4, 75), (50, 51), (33, 63), (13, 84))),
    ("#535e71", ((4, 75), (33, 63), (8, 78))),
]
BODY_ART = [
    ("#0e111c", ((26, 63), (60, 29), (77, 11), (95, 31), (89, 48), (74, 63))),
    ("#1d2231", ((38, 58), (80, 45), (74, 63), (53, 66))),
    ("#090c14", ((53, 66), (76, 52), (74, 63))),
    ("#313749", ((74, 63), (79, 41), (89, 48))),
    ("#151926", ((89, 48), (80, 36), (95, 31))),
    ("#1a2032", ((28, 62), (60, 30), (73, 44), (53, 60))),       # sob a asa aberta
]
HEAD_ART = [
    ("#121624", ((62, 30), (78, 10), (95, 7), (110, 24), (93, 37), (83, 43))),
    ("#414961", ((62, 30), (78, 10), (82, 30))),
    ("#343c52", ((78, 10), (95, 7), (82, 30))),
    ("#252b3d", ((82, 30), (95, 7), (110, 24), (100, 31))),
    ("#070b14", ((82, 30), (100, 31), (83, 43))),
    ("#21293b", ((62, 30), (82, 30), (83, 43))),
    ("#616c82", ((78, 10), (95, 7), (80, 12), (62, 30))),
]
JAW = (98, 32)                                                   # onde o bico articula
JAW_ART = [("#10121a", ((96, 30), (126, 46), (94, 35))), ("#303441", ((96, 32), (126, 46), (103, 38)))]
BEAK_ART = [("#171924", ((99, 32), (110, 24), (126, 46))), ("#5a5b63", ((99, 31), (110, 24), (126, 46)))]
FACE_ART = [
    ("#171b29", ((60, 21), (69, 8), (87, 5), (101, 17), (98, 35), (82, 46), (65, 36))),
    ("#455067", ((60, 21), (69, 8), (87, 5), (81, 18))),
    ("#30394d", ((81, 18), (87, 5), (101, 17), (83, 25))),
    ("#262d40", ((60, 21), (81, 18), (65, 36))),
    ("#090e19", ((65, 36), (81, 26), (98, 35), (82, 46))),
]
FACE_BEAK_ART = [("#505663", ((74, 30), (81, 24), (88, 30), (81, 43))), ("#161924", ((81, 24), (88, 30), (81, 43)))]
SIDE_EYE, FACE_EYES = (94, 22), ((70, 24), (92, 23))
LEG_COLOR, SHADOW_COLOR = "#201e22", "#352820"
SHADOW_ART = ((46, 75), (62, 72), (88, 74), (84, 77), (52, 78))

# ---- a asa: seis pontos, dobrada (desenho) ou aberta (3D) ----------------------------
FOLDED = {"T": (20, 65), "C": (47, 36), "A": (68, 26), "E1": (78, 48), "E2": (48, 59), "M": (53, 45)}
WING_ART = [("#48536b", "T C M"), ("#30394f", "T M E2"), ("#121621", "T E2 q2"), ("#59647a", "C A M"),
            ("#3c455c", "M A E1"), ("#282f42", "M E1 E2"), ("#81889a", "C A q1 T")]
WING_ART = [(color, tuple(names.split())) for color, names in WING_ART]
VIEW = math.sin(math.radians(12))                               # quem olha está um pouco acima


def _bary(p, a, b, c):
    d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
    u = ((b[1] - c[1]) * (p[0] - c[0]) + (c[0] - b[0]) * (p[1] - c[1])) / d
    v = ((c[1] - a[1]) * (p[0] - c[0]) + (a[0] - c[0]) * (p[1] - c[1])) / d
    return u, v, 1 - u - v


_Q1 = _bary((51, 36), FOLDED["C"], FOLDED["A"], FOLDED["M"])
_Q2 = _bary((51, 54), FOLDED["T"], FOLDED["M"], FOLDED["E2"])


def _face_x(yaw):
    """Quanto o perfil encolhe ao virar (nunca vira um risco)."""
    c = math.cos(math.radians(yaw))
    return math.copysign(max(.40, abs(c)), c)


def wing(st: State, side: int) -> dict:
    """side: +1 = a asa direita do corvo. Pontos relativos ao quadril."""
    p, yaw, sx = st.pitch, math.radians(st.yaw), _face_x(st.yaw)
    c, sn = math.cos(yaw), math.sin(yaw)
    f = st.fold
    s1, c1 = math.sin(math.radians(st.th1)), math.cos(math.radians(st.th1))
    s2, c2 = math.sin(math.radians(st.th2)), math.cos(math.radians(st.th2))
    shoulder = rot((64 - HIP[0], 35 - HIP[1]), p)
    e = smooth(st.ext) if st.ext < 1 else st.ext
    tip = 1 - .42 * f
    # (ao longo do corpo, no braço, na ponta)
    open_ = {"A": (11, 1, 0), "C": (-20, 2, 0), "E1": (13, 35, 0), "M": (-5, 27, 0),
             "E2": (3 - 20 * f, 35, 27 * tip), "T": (-34 - 15 * f, 35, 46 * tip)}
    out = {}
    for k, (a, arm, hand) in open_.items():
        up, lat = arm * s1 + hand * s2, (arm * c1 + hand * c2) * side
        x, y = rot((a, 0), p - 20)
        x, y = x + shoulder[0], y + shoulder[1] - up
        fx, fy = rot((FOLDED[k][0] - HIP[0], FOLDED[k][1] - HIP[1]), p)
        out[k] = (mix(fx * sx, x * c - lat * sn, e), mix(fy, y + (x * sn + lat * c) * VIEW, e))
    for name, q, ks in (("q1", _Q1, ("C", "A", "M")), ("q2", _Q2, ("T", "M", "E2"))):
        out[name] = (sum(w * out[k][0] for w, k in zip(q, ks)), sum(w * out[k][1] for w, k in zip(q, ks)))
    return out


def leg(st: State, i: int) -> list:
    """Quadril, joelho, pé e dedos (i: 0 = a de trás). No chão, o pé fica onde está."""
    sx = _face_x(st.yaw)
    q = ((61, 60), (71, 58))[i]
    hp = rot((q[0] - HIP[0], q[1] - HIP[1]), st.pitch)
    hp = (hp[0] * sx, hp[1])
    fr = ((-4, 0), (7, -1))[i]
    if st.ground:
        foot, turn = (st.foot[0] - st.H[0] + fr[0] * sx + st.feet[2 * i],
                      st.foot[1] - st.H[1] + fr[1] + st.feet[2 * i + 1]), 0.0
    else:                                                        # esticada para baixo ou recolhida atrás
        hang = rot((-11 + 3 * i + 11 * st.kick * (1 - 2 * i), 9 if st.kick else 7), st.pitch * .6)
        foot = (hp[0] + mix(2 + fr[0], hang[0], st.leg) * sx, hp[1] + mix(15, hang[1], st.leg))
        turn = 55 * st.leg
    d = (foot[0] - hp[0], foot[1] - hp[1])
    size = math.hypot(*d) or 1e-6
    knee = (hp[0] + d[0] / 2, hp[1] + d[1] / 2)
    bone = 8.5
    if size < 2 * bone:
        h = math.sqrt(bone * bone - size * size / 4)
        n = (-d[1] / size, d[0] / size)
        s = 1 if n[0] * sx < 0 else -1
        knee = (knee[0] + n[0] * h * s, knee[1] + n[1] * h * s)
    a, b = (rot(t, turn) for t in ((-6, 1), (8, 2) if i == 0 else (8, 1)))
    return [hp, knee, foot, (foot[0] + a[0] * sx, foot[1] + a[1]), foot, (foot[0] + b[0] * sx, foot[1] + b[1])]


def layout(st: State) -> dict:
    """Onde vai cada peça: (posição, espelho/achatamento, giro)."""
    sx, p = _face_x(st.yaw), st.pitch
    c = math.cos(math.radians(st.yaw))
    side = 1 if c > 0 else -1

    def joint(q):
        v = rot((q[0] - HIP[0], q[1] - HIP[1]), p)
        return v[0] * sx, v[1]

    turning = abs(c) < .62
    front = st.front or turning
    squash = (1 if turning else st.squash) * side if front else math.copysign(max(.62, abs(c)), c) * st.squash
    nx, ny = joint(NECK)
    return {"body": ((0, 0), sx, p), "tail": (joint(TAIL), sx, p + st.tail), "front": front,
            "head": ((nx + st.neck * side * .95, ny + st.neck * .12), squash, st.head * .35 if front else st.head),
            "near": wing(st, side), "far": wing(st, -side), "legs": (leg(st, 0), leg(st, 1)),
            "light": 1 + .30 * math.sin(math.radians(st.th1)) * min(1, st.ext)}


# ---- pintura ---------------------------------------------------------------------------
_poly_cache: dict = {}
_pen_cache: dict = {}


def _polygon(points) -> QPolygonF:
    q = _poly_cache.get(points)
    if q is None:
        q = _poly_cache[points] = QPolygonF([QPointF(*p) for p in points])
    return q


def _tint(color: str, k: float) -> QColor:
    """A cor da faceta com mais ou menos luz (em degraus, para guardar as canetas prontas)."""
    k = round(k * 48) / 48
    q = _pen_cache.get((color, k))
    if q is None:
        c = QColor(color)
        q = _pen_cache[color, k] = QColor(*(min(255, round(v * k)) for v in (c.red(), c.green(), c.blue())))
    return q


def _facet(p: QPainter, color: QColor, poly: QPolygonF) -> None:
    pen = QPen(color, .5)                 # o traço da própria cor fecha a fresta entre facetas
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(color)
    p.drawPolygon(poly)


def _piece(p: QPainter, place, pivot, draw) -> None:
    (x, y), sx, turn = place
    p.save()
    p.translate(x, y)
    p.scale(sx, 1)
    p.rotate(turn)
    p.translate(-pivot[0], -pivot[1])
    draw()
    p.restore()


def _paint_art(p: QPainter, art) -> None:
    for color, points in art:
        _facet(p, _tint(color, 1), _polygon(points))


def _paint_wing(p: QPainter, points: dict, light: float) -> None:
    for color, names in WING_ART:
        _facet(p, _tint(color, light), QPolygonF([QPointF(*points[n]) for n in names]))


# o branco do olho esquenta com a raiva
_EYE = [QColor(255, round(mix(0xf2, 0xc4, i / 12)), round(mix(0xcf, 0x5a, i / 12))) for i in range(13)]


def _paint_eye(p: QPainter, st: State, x, y, inner=1) -> None:
    """inner: de que lado do olho fica o bico (para onde desce a cara de bravo)."""
    big = 1 + .17 * st.wide
    p.save()
    p.translate(x, y)
    p.save()
    p.scale(big, max(.02, st.lid * big))
    p.setPen(Qt.NoPen)
    for r, color in ((7, "#10141e"), (5.65, _EYE[round(st.anger * 12)])):
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(0, 0), r, r)
    p.translate(*st.pupil)
    k = 1 - .38 * st.wide - .16 * st.anger
    p.scale(k, k)
    p.setBrush(QColor("#0c101c"))
    p.drawEllipse(QPointF(0, 0), 3.55, 3.55)
    p.setBrush(QColor("white"))
    p.drawEllipse(QPointF(-1, -1.5), 1.15, 1.15)
    p.restore()
    if st.anger > .02:                      # a testa desce inclinada e corta o olho: uma dobra de papel
        a = st.anger
        out, low = mix(-9.5, -7.6, a), mix(-8.5, 3.4, a)
        # (fora do olho … junto ao bico): fina de um lado, pesada do outro
        q = ((-8.8, out), (8.2, low), (9.8, low - 5.2), (3.0, mix(out, low, .7) - 6.0), (-7.0, out - 1.6))
        p.setOpacity(p.opacity() * min(1.0, a * 4))
        _facet(p, _tint("#1b2132", 1), QPolygonF([QPointF(x * inner, y) for x, y in q]))
        _facet(p, _tint("#8e98ab", 1), QPolygonF([QPointF(x * inner, y) for x, y in (
            q[4], q[3], q[2], (3.2, mix(out, low, .7) - 4.3))]))
    p.restore()


def paint(p: QPainter, st: State, shadow: float = .15) -> None:
    """Pinta o corvo com o quadril na origem do pintor."""
    parts = layout(st)
    p.save()
    if st.fade < 1:
        p.setOpacity(p.opacity() * st.fade)
    if st.size != 1:
        p.scale(st.size, st.size)
    if st.shadow > .01 and st.size == 1:
        c = QColor(SHADOW_COLOR)
        c.setAlphaF(shadow * st.shadow)
        p.save()
        dx = st.foot[0] - st.H[0] - 69 if st.ground else -HIP[0]
        p.translate(dx, st.foot[1] - st.H[1] - 74)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(c))
        p.drawPolygon(_polygon(SHADOW_ART))
        p.restore()
    if st.spin:
        p.rotate(st.spin * parts["body"][1] / abs(parts["body"][1]))
    _paint_wing(p, parts["far"], .70)
    pen = QPen(QColor(LEG_COLOR), 2.4)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    for pts in parts["legs"]:
        p.drawPolyline(QPolygonF([QPointF(*q) for q in pts]))
    _piece(p, parts["tail"], TAIL, lambda: _paint_art(p, TAIL_ART))
    _piece(p, parts["body"], HIP, lambda: _paint_art(p, BODY_ART))
    _paint_wing(p, parts["near"], parts["light"])

    def head():
        if parts["front"]:
            p.translate(-5, 6)
            _paint_art(p, FACE_ART)
            for (x, y), inner in zip(FACE_EYES, (1, -1)):
                _paint_eye(p, st, x, y, inner)
            _paint_art(p, FACE_BEAK_ART)
            return
        _paint_art(p, HEAD_ART)
        p.save()
        p.translate(*JAW)
        p.rotate(st.beak)
        p.translate(-JAW[0], -JAW[1])
        _paint_art(p, JAW_ART)
        p.restore()
        _paint_art(p, BEAK_ART)
        _paint_eye(p, st, *SIDE_EYE)

    _piece(p, parts["head"], NECK, head)
    p.restore()


# até onde o desenho chega, em volta do quadril, com as asas abertas e em qualquer giro
REACH = 112.0
