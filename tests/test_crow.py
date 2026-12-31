"""O corvo de dobradura: movimento sem saltos, desenho dentro do quadro, e um ponteiro que nunca o
alcança (agenda/paperkit/crow/); quem ganha corvo (agenda/flock.py). A janela de verdade é
exercitada por crow_check.py, num processo próprio."""
import json
import math
import os
import random
import subprocess
import sys
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QPoint, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter

from agenda.data import Repository
from agenda.flock import Flock
from agenda.paperkit.crow import art, moves
from agenda.paperkit.crow import mind as mind_mod
from agenda.paperkit.crow.mind import (AGAIN_S, BACK, CALM_DOWN_S, CURIOUS, PARTY, PATIENCE, SHOW_REACH, STARTLE, SULK,
                                       VISIT, VISIT_REACH, Mind, Styles, Visit)
from agenda.paperkit.crow.motion import BEAK, FS, NECK, Crow, beak_tip, rot
from agenda.service import AgendaService

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "theme" / "default.json").read_text(encoding="utf-8"))["crow"]


def three(c, move):
    for i in range(3):
        yield from move(c, i)


def attack_and_go(c, hurry=False):
    yield from moves.attack(c, hurry)
    yield from moves.fly_off(c, (-300, 120))


def peck_in_the_air(c, side=1, hurry=False, sweep=60):
    """Sai do poleiro, bica três pontos de uma tarefa sem pousar e vai embora."""
    x = 500 if side > 0 else 760
    marks = [(x + side * sweep * k, 300) for k in range(3)]
    yield from moves.fly_over(c, marks[0], side, hurry, reach=VISIT_REACH)
    yield from moves.air_pecks(c, marks, side)
    yield from moves.fly_off(c, (-300, 120))


def attack_and_peck(c):
    yield from moves.attack(c)
    yield from moves.fly_over(c, (500, 300), -1, air=True, reach=VISIT_REACH)
    yield from moves.air_pecks(c, [(500, 300)] * 3, -1)
    yield from moves.fly_off(c, (-300, 120))


MOVES = {
    "recuo": lambda c: moves.back_hop(c), "de fininho": lambda c: moves.sneak_back(c),
    "susto": lambda c: moves.startle(c), "finge de morto": lambda c: moves.play_dead(c),
    "curioso": lambda c: moves.curious(c), "bote": lambda c: moves.pounce(c),
    "birra": lambda c: moves.sulk(c), "bate o pé": lambda c: moves.tantrum(c),
    "festa": lambda c: moves.celebrate(c), "bica": lambda c: moves.pecks(c), "bica depressa": lambda c: moves.knock(c),
    "moonwalk": lambda c: three(c, moves.moonwalk), "rebola": lambda c: three(c, moves.waddle),
    "tonto": lambda c: moves.dizzy(c), "blefe": lambda c: moves.bluff(c),
    "cochila": lambda c: moves.doze(c), "esconde-esconde": lambda c: moves.peekaboo(c),
    "sermão": lambda c: moves.lecture(c), "puxa o papel": lambda c: moves.tug(c),
    "mortais": lambda c: moves.flips(c), "dança": lambda c: moves.groove(c),
    "voa": lambda c: moves.fly_to(c, (420, 10)), "voa virando": lambda c: moves.fly_to(c, (-300, 120)),
    "ataca": lambda c: attack_and_go(c), "ataca já": lambda c: attack_and_go(c, True),
    "pulinhos": lambda c: moves.little_hops(c, 1, 3, 24), "pulinhos para trás": lambda c: moves.little_hops(c, -1, 2, 20),
    "bica no ar": lambda c: peck_in_the_air(c), "bica no ar, do outro lado": lambda c: peck_in_the_air(c, -1, 1, 95),
    "bica no ar, já": lambda c: peck_in_the_air(c, 1, 2, 5), "ataca e bica no ar": attack_and_peck,
    "voa para mostrar": lambda c: moves.fly_to(c, (1500, 500), 1, SHOW_REACH),
}


def play(move, face=0, seed=None, mouse=(230, 40), mood=0.0):
    c = Crow((69, 74), face, random.Random(seed) if seed is not None else None)
    c.mouse, c.mood = (lambda: mouse), mood
    out = [c.state() for _ in move(c)]
    return c, out


def visit(x, y, side=1, length=200.0, **kw):
    tip = beak_tip((0, 0), side=side)
    return Visit((x, y), side, (x - tip[0], y - tip[1]), length, **kw)


class World:
    """Três poleiros e uma tarefa, sem tela."""
    PERCHES = [(260, 450, 121), (1308, 1740, 96), (1308, 1740, 655), (93, 93, 520), (93, 93, 1060)]

    def __init__(self, seed):
        self.rnd = random.Random(seed)

    def room(self, mind):
        x, y = mind.c.foot
        return next(((a, b) for a, b, q in self.PERCHES if abs(q - y) < 1 and a - 1 <= x <= b + 1), (x, x))

    def perch(self, mind, mouse):
        m = mouse or (0, 0)
        return max((math.hypot(x - m[0], y - m[1]) + self.rnd.uniform(0, 260), x, y)
                   for a, b, y in self.PERCHES for x in (a, (a + b) / 2, b))[1:]

    def target(self, mind, urgent):
        self.asked = getattr(self, "asked", []) + [urgent]
        if mind.mouse and math.dist(mind.mouse, (290, 600)) < 190:
            return None
        return visit(290, 600) if urgent or mind.since("peck") > 6 else None

    def pace(self):
        return 1

    def may_show(self):
        return True

    def may_attack(self, mind):
        return True

    def way_out(self, mind):
        return 960, 200


def mind(seed=1, foot=(350, 121)):
    rnd = random.Random(seed)
    c = Crow(foot, 0, rnd)
    c.ceiling, c.walls = 62, (60, 1800)
    return Mind(c, World(seed), rnd)


class MovesTest(unittest.TestCase):
    def test_no_jumps_and_back_on_its_feet(self):
        for name, move in MOVES.items():
            for face in (0, 180):
                for seed in (None, 3, 8):
                    with self.subTest(name, face=face, seed=seed):
                        c, st = play(move, face, seed)
                        for a, b in zip(st, st[1:]):
                            step = math.hypot(a.H[0] - b.H[0], a.H[1] - b.H[1]) * FS
                            self.assertLess(step, 1100)                 # nada de teletransporte
                        self.assertTrue(c.grounded and not c.lying and c.spin == 0)
                        self.assertIn(c.yaw % 360, (0, 180))
                        r = c.rest()
                        self.assertLess(math.hypot(c.H[0] - r[0], c.H[1] - r[1]), 9)

    def test_interrupted_anywhere_it_flies_away_smoothly(self):
        """O mouse chega no meio de qualquer reação: larga tudo e voa, sem salto e sem ficar torto."""
        for name, move in MOVES.items():
            if name.startswith("voa"):
                continue
            total = len(play(move, 0, 3)[1])
            for cut in range(20, total, 47):
                c = Crow((69, 74), 0, random.Random(3))
                c.mouse = lambda: (230, 40)
                gen, last = move(c), None
                for _ in range(cut):
                    next(gen)
                if not c.grounded or c.lying:          # no ar ele termina o que começou
                    continue
                last = c.H
                c.reset()
                with self.subTest(name, cut=cut):
                    for _ in moves.fly_to(c, (420, 10), 1):
                        self.assertLess(math.dist(last, c.H) * FS, 1100)
                        last = c.H
                    for _ in c.stand(1.0):
                        pass
                    self.assertEqual((c.yaw % 360, c.spin, c.heading), (0, 0, None))
                    self.assertLess(max(abs(q.x) for q in c.feet), .05)

    def test_walking_plants_each_foot(self):
        """O pé apoiado não escorrega: anda um de cada vez."""
        c = Crow((0, 74))
        where = []
        for _ in c.walk(60, 5):
            where.append(tuple(c.foot[0] + c.feet[2 * i].x for i in (0, 1)))
        moving = [sum(abs(a - b) > 1e-6 for a, b in zip(p, q)) for p, q in zip(where, where[1:])]
        self.assertLessEqual(max(moving), 1)
        self.assertAlmostEqual(c.foot[0], 60, places=3)
        self.assertEqual([q.x for q in c.feet], [0, 0, 0, 0])

    def test_same_seed_same_moves(self):
        for name, move in MOVES.items():
            self.assertEqual(play(move, 0, 5)[1], play(move, 0, 5)[1], name)

    def test_the_beak_hits_the_box(self):
        c = Crow((0, 0))
        hits = []
        for _ in moves.pecks(c):
            if len(c.events) > len(hits):
                s = c.state()
                hits.append((s.H, s.pitch, s.head))
        tip = beak_tip((0, 0))
        self.assertGreaterEqual(len(hits), 3)
        for H, p, h in hits:
            self.assertAlmostEqual(p, 26, delta=2)
            self.assertAlmostEqual(h, 22, delta=2)
        self.assertGreater(tip[0], 40)

    def test_the_attack_pecks_the_pointer(self):
        """Duas ou três bicadas, com a ponta do bico no ponteiro e o corpo longe; bravo o tempo todo."""
        for mouse in ((215, 40), (190, 90), (170, -20), (-70, 50), (120, 130)):
            for seed in range(4):
                c = Crow((69, 74), 0, random.Random(seed))
                c.mouse = lambda m=mouse: m
                hits, angry, near, wings = [], [], 1e9, []
                for _ in moves.attack(c):
                    st = c.state()
                    near = min(near, math.hypot(c.H[0] - mouse[0], c.H[1] - 14 - mouse[1]))
                    if c.t > .3:
                        angry.append(st.anger)
                    if c.t > .8:
                        wings.append(st.ext)
                    if len(c.events) > len(hits):
                        (x, y), sx, turn = art.layout(st)["head"]
                        bx, by = rot((BEAK[0] - NECK[0], BEAK[1] - NECK[1]), turn)
                        hits.append(math.hypot(st.H[0] + x + bx * sx - mouse[0], st.H[1] + y + by - mouse[1]))
                with self.subTest(mouse=mouse, seed=seed):
                    self.assertIn(len(hits), (2, 3))
                    self.assertLess(max(hits), 16)
                    self.assertGreater(near, 44)
                    self.assertGreater(min(angry), .9)
                    self.assertGreater(min(wings), .85)

    def test_pecks_in_the_air_hit_the_marks(self):
        """A ponta do bico chega em cada ponto, sem encostar no chão; olha para quem está na frente e reclama."""
        for side in (1, -1):
            for seed in range(4):
                c = Crow((69, 74), 0, random.Random(seed))
                marks = [(500 + side * 80 * k, 300) for k in range(3)]
                hits, front, low = [], False, []

                def run():
                    yield from moves.fly_over(c, marks[0], side)
                    yield from moves.air_pecks(c, marks, side)
                    low.append(1)
                    yield from moves.fly_off(c, (900, 74))
                for _ in run():
                    st = c.state()
                    if not low and c.t > .5:
                        self.assertFalse(st.ground)
                    front |= st.front
                    if len(c.events) > len(hits):
                        (x, y), sx, turn = art.layout(st)["head"]
                        bx, by = rot((BEAK[0] - NECK[0], BEAK[1] - NECK[1]), turn)
                        hits.append((st.H[0] + x + bx * sx, st.H[1] + y + by))
                with self.subTest(side=side, seed=seed):
                    self.assertEqual([n for n, _ in c.events], ["bate", "bate", "forte"])
                    self.assertLess(max(math.dist(p, q) for p, q in zip(hits, marks)), 14)
                    self.assertTrue(front)

    def test_gives_up_pecking_in_the_air_if_the_pointer_comes(self):
        c = Crow((69, 74), 0, random.Random(1))
        for _ in moves.fly_over(c, (500, 300), 1):
            pass
        c.mouse = lambda: (c.H[0] + 60, c.H[1])
        self.assertLess(sum(1 for _ in moves.air_pecks(c, [(500, 300)] * 3, 1)), 5)
        self.assertEqual(c.events, [])

    def test_late_tasks_get_more_pecks(self):
        calm, late = (len(play(moves.pecks, mood=m)[0].events) for m in (0, 1))
        self.assertGreater(late, calm)


class ArtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def picture(self, st):
        side = int(2 * art.REACH)
        img = QImage(side, side, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(side / 2, side / 2)
        art.paint(p, st)
        p.end()
        return img

    def test_every_pose_fits_the_item(self):
        """O item tem o tamanho exato de REACH: tinta na borda seria um corvo cortado."""
        for name, move in {**MOVES, "looping": lambda c: moves.victory(c)}.items():
            for st in play(move)[1][::11]:
                img = self.picture(st)
                n = img.width() - 1
                edge = max(img.pixelColor(QPoint(*q)).alpha() for i in range(n + 1)
                           for q in ((i, 0), (i, n), (0, i), (n, i)))
                self.assertLess(edge, 8, f"{name}: encosta na borda")

    def test_painting_is_stable(self):
        st = play(moves.celebrate)[1][90]
        self.assertEqual(self.picture(st), self.picture(st))

    def test_faces_the_side_it_should(self):
        for face, want in ((0, 1), (180, -1)):
            img = self.picture(Crow((69, 74), face).state())
            c = img.width() // 2
            bill = [x - c for y in range(c - 60, c - 8) for x in range(img.width())    # acima da cauda
                    if QColor(img.pixelColor(x, y)).alpha() > 200]
            self.assertGreater(want * (max(bill) + min(bill)), 0)


class MindTest(unittest.TestCase):
    def test_the_pointer_never_gets_there(self):
        """Perseguido sem parar, em qualquer velocidade, o ponteiro não encosta."""
        for speed in (90, 300, 900, 2500, 4000):
            for seed in (1, 2):
                m, p, wait = mind(seed), [900.0, 500.0], 0.0
                closest, names, r, fight = 1e9, set(), random.Random(seed), 0.0
                for _ in range(40 * 60):
                    x, y = m.c.H or m.c.rest()
                    d = math.hypot(x - p[0], y - 14 - p[1])
                    # atacando é ele que chega perto: quem se joga em cima depressa pode encostar
                    fight = .3 if m.name == "attack" else fight - 1 / 60
                    if fight <= 0 or speed <= 300:
                        closest = min(closest, d)
                    if wait > 0:
                        wait -= 1 / 60
                    elif d > 2:
                        k = min(1, speed / 60 / d)
                        p[0], p[1] = p[0] + (x - p[0]) * k, p[1] + (y - 14 - p[1]) * k
                    if m.name == "fly" and wait <= 0:
                        wait = r.uniform(.5, 2.5)
                    if m.name == "attack" and m.since("attack") < .02:
                        wait = r.uniform(.2, 1.2)
                    m.advance(1 / 60, tuple(p))
                    names.add(m.name)
                with self.subTest(speed=speed, seed=seed):
                    self.assertGreater(closest, 34)
                    self.assertTrue({"peck", "swoop"} & names)     # espantado, passa na tarefa

    def test_goes_around_a_pointer_left_in_the_way(self):
        """O ponteiro esquecido no meio do caminho: ele contorna pelo lado, sem atravessar e sem salto."""
        for a, b in (((350, 121), (1500, 96)), ((1600, 655), (350, 121)), ((93, 520), (1500, 655)), ((350, 121), (93, 1060))):
            for f in (.25, .4, .5, .6, .75):
                for aside in (-40, 0, 40):
                    m = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f - 60 + aside)
                    if min(math.dist(m, a), math.dist(m, b)) < 200:
                        continue
                    c = Crow(a, 0, random.Random(3))
                    c.ceiling, c.dodge, c.mouse = 62, 150, lambda: m
                    with self.subTest(a=a, b=b, f=f, aside=aside):
                        was, low = c.rest(), 1e9
                        for _ in moves.fly_to(c, b):
                            low = min(low, math.hypot(c.H[0] - m[0], c.H[1] - 14 - m[1]))
                            self.assertLess(math.dist(c.H, was) * FS, 1500)
                            was = tuple(c.H)
                        self.assertGreater(low, 60)
                        self.assertLess(math.dist(c.foot, b), 1)

    def test_chased_in_the_middle_of_a_jump(self):
        """Saltou de susto e o ponteiro continuou vindo: sai voando dali mesmo."""
        jumps = 0
        for speed in (900, 1300):
            for seed in range(8):
                m, r = mind(seed, (1500, 655)), random.Random(seed)
                a = r.uniform(0, math.pi)
                p = [1500 + 500 * math.cos(a), 655 - 500 * math.sin(a)]
                for i in range(60 * 4):
                    m.advance(1 / 60, tuple(p))
                    x, y = m.c.H
                    d = math.hypot(x - p[0], y - 14 - p[1])
                    if m.name == "startle":
                        jumps += 1
                        self.assertGreater(d, 60)
                    elif m.name == "fly":
                        break
                    if i > 60:
                        k = speed / 60 / d
                        p = [p[0] + (x - p[0]) * k, p[1] + (y - 14 - p[1]) * k]
        self.assertTrue(jumps)

    @staticmethod
    def bother(m, times, gap=0.0):
        """Chega nele `times` vezes, esperando que pouse (e mais `gap` s); devolve o que ele fez."""
        did = []
        for _ in range(times):
            while not m.calm:
                m.advance(1 / 60, None)
            m.clock += gap
            m._run_away((m.c.foot[0] + 90, m.c.foot[1] - 30))
            did.append(m.name)
            m.advance(1 / 60, None)
        return did

    def test_loses_its_patience(self):
        """Voa uma, duas ou três vezes e então ataca; esquece se o deixarem em paz."""
        first = []
        for seed in range(60):
            m = mind(seed)
            m.advance(1 / 60, None)
            did = self.bother(m, 9)
            first.append(did.index("attack"))
            self.assertGreaterEqual(did.count("attack"), 2)
        self.assertEqual(set(first), set(PATIENCE))                # nem sempre na mesma vez
        self.assertAlmostEqual(sum(first) / len(first), 2, delta=.35)
        for seed in range(10):
            m = mind(seed)
            m.advance(1 / 60, None)
            self.assertNotIn("attack", self.bother(m, 6, CALM_DOWN_S + 1))

    def test_attacks_and_flies_on(self):
        """Depois do ataque, passa na tarefa e pousa em outro lugar."""
        m = mind(3)
        m.advance(1 / 60, None)
        home = tuple(m.c.foot)
        m._bothers, m._bothered, names, pecks = 9, m.clock, [], 0
        p = (home[0] + 82, home[1] - 25)
        for i in range(60 * 40):
            if i > 60 * 14 and m.calm and m.c.grounded:
                break
            m.advance(1 / 60, p if i < 60 * 9 else None)
            pecks += sum(n == "ponteiro" for n, _ in m.c.events)
            m.c.events.clear()
            if not names or names[-1] != m.name:
                names.append(m.name)
        i = names.index("attack")
        self.assertEqual(names[i + 1:i + 3], ["fly", "swoop"])         # já no ar: bica sem pousar
        self.assertIn(pecks, (2, 3))
        self.assertTrue(m.c.grounded)
        self.assertGreater(math.dist(home, m.c.foot), 110)
        self.assertLess(m.c.anger.x, .05)

    def test_hops_about_when_idle(self):
        """Parado, dá 2 ou 3 pulinhos para um lado ou para o outro, sem sair do poleiro."""
        runs, ways = [], set()
        hops = moves.little_hops

        def spy(c, way, n, step):
            runs.append(n)
            ways.add(way)
            return hops(c, way, n, step)
        with mock.patch.object(moves, "little_hops", spy), mock.patch.object(mind_mod, "URGE", 0):
            for foot, (x0, x1) in (((1500, 96), (1308, 1740)), ((93, 520), (69, 123))):
                m = mind(5, foot)
                m.world.PERCHES = [(x0, x1, foot[1])]
                seen = set()
                for _ in range(60 * 240):
                    m.advance(1 / 60, None)
                    if m.c.grounded:
                        seen.add(round(m.c.foot[0]))
                    self.assertTrue(x0 - 1 <= m.c.foot[0] <= x1 + 1)
                self.assertGreater(len(seen), 5)
        self.assertEqual((set(runs), ways), ({2, 3}, {1, -1}))

    def react(self, path, seconds=9, seed=1):
        """O que ele faz com o ponteiro neste caminho: path(t) → (x, y)."""
        m = mind(seed)
        names = []
        for i in range(int(seconds * 60)):
            m.advance(1 / 60, path(i / 60))
            if not names or names[-1] != m.name:
                names.append(m.name)
        return names

    def test_each_approach_has_its_reaction(self):
        x, y = 350, 91
        slow = lambda t: (x + max(118, 330 - 45 * t), y + 20)  # noqa: E731
        sudden = lambda t: (x + (600 if t < 1 else max(170, 600 - 2100 * (t - 1))), y + 190 * max(0, 1 - t))  # noqa: E731
        still = lambda t: (x + 200, y + 30)  # noqa: E731
        around = lambda t: (x + 200 * math.cos(5 * t), y + 30 + 150 * math.sin(5 * t))  # noqa: E731
        self.assertIn("back", self.react(slow))
        self.assertTrue({"startle", "fly"} & set(self.react(sudden)))
        self.assertIn("curious", self.react(still))
        self.assertIn("sulk", self.react(around))

    PECKS = {"peck", "swoop"}

    def test_scared_it_always_goes_to_the_task(self):
        """Queixa do usuário: "às vezes eu passo a mão e eles só voam pra outro lado"."""
        for seed in range(12):
            m = mind(seed)
            m.advance(1 / 60, None)
            for _ in range(4):
                while not m.calm:
                    m.advance(1 / 60, None)
                m._bothers = 0                                 # sem perder a paciência
                m.log.clear()
                m._run_away((m.c.foot[0] + 90, m.c.foot[1] - 30))
                names = {m.name}
                while not m.calm:
                    m.advance(1 / 60, None)
                    names.add(m.name)
                self.assertTrue(self.PECKS & names, (seed, names))
                self.assertIn(True, m.world.asked)

    def test_anything_is_a_reason(self):
        """O ponteiro só passou por perto, ou parou ali: ele vai bicar a tarefa."""
        with mock.patch.object(mind_mod, "URGE", 0):
            for path in (lambda t: (350 + 230, 91 + 700 - 420 * t),                  # passa ao largo
                         lambda t: (350 + 215, 60) if t < 9 else (3000, 3000)):      # para perto
                for seed in range(6):
                    m = mind(seed)
                    names = set()
                    for i in range(60 * 14):
                        m.advance(1 / 60, path(i / 60))
                        names.add(m.name)
                    self.assertTrue(self.PECKS & names, (seed, names))
            m, names = mind(2), set()                          # e, sem motivo nenhum, não vai
            for i in range(60 * 60):
                m.advance(1 / 60, None)
                names.add(m.name)
            self.assertFalse(self.PECKS & names)
            m.visit()                                          # aconteceu algo na agenda: vai já
            for i in range(60 * 4):
                m.advance(1 / 60, None)
                names.add(m.name)
            self.assertTrue(self.PECKS & names)

    def test_now_and_then_for_no_reason(self):
        """Quarenta minutos sem ninguém mexer: vai algumas vezes, não o tempo todo; mais, sem paciência."""
        count = []
        for mood in (0, 1):
            n = 0
            for seed in range(4):
                m, last = mind(seed), ""
                m.c.mood = mood
                for _ in range(60 * 600):
                    m.advance(1 / 60, None)
                    n += m.name != last and m.name in self.PECKS
                    last = m.name
            count.append(n)
        self.assertTrue(4 <= count[0] < count[1] <= 48, count)

    def test_four_ways_to_show_the_task(self):
        """No ar num ponto só, no ar ao longo do texto, pousado e depressa: um de cada antes de repetir."""
        ways = []
        real = Styles.next

        def spy(st, name, versions):
            got = real(st, name, versions)
            if name == "visit":
                ways.append(got)
            return got
        with mock.patch.object(Styles, "next", spy):
            m = mind(6)
            m.advance(1 / 60, None)
            names = []
            for _ in range(8):
                while not m.calm or m.since("peck") < AGAIN_S + 1:
                    m.advance(1 / 60, None)
                m.visit()
                while not self.PECKS & set(names[-1:]) or m.calm:
                    m.advance(1 / 60, None)
                    if not names or names[-1] != m.name:
                        names.append(m.name)
        self.assertEqual(set(ways[:4]), set(VISIT))
        self.assertTrue({"peck", "swoop"} <= set(names))

    def test_a_task_out_of_sight_is_pecked_in_the_air(self):
        """Rolada para fora: bica a beira da pauta, sem pousar e sem acender letra nenhuma."""
        for seed in range(4):
            m = mind(seed)
            m.world.target = lambda _m, _u: visit(700, 300, seen=False)
            m.advance(1 / 60, None)
            m.visit()
            names, marks = set(), []
            for _ in range(60 * 8):
                m.advance(1 / 60, None)
                names.add(m.name)
                marks += [n for n, _ in m.c.events]
                m.c.events.clear()
            self.assertIn("swoop", names)
            self.assertNotIn("peck", names)
            self.assertEqual(set(marks), {"beira"})

    def test_every_version_comes_before_any_repeats(self):
        st = Styles(random.Random(2))
        for name, group in (("back", BACK), ("startle", STARTLE), ("curious", CURIOUS), ("sulk", SULK), ("party", PARTY),
                            ("visit", VISIT)):
            self.assertEqual(len(set(group)), 4)
            seen = [st.next(name, group) for _ in range(40)]
            for i in range(0, 40, 4):
                self.assertEqual(set(seen[i:i + 4]), set(group))
            self.assertTrue(all(a != b for a, b in zip(seen, seen[1:])))

    def test_resting_costs_nothing(self):
        m = mind()
        busy = sum(m.advance(1 / 60, None) for _ in range(60 * 60))
        self.assertLess(busy / 3600, .5)                       # um minuto sozinho: quase sempre parado

    def test_pecks_later_if_the_pointer_was_on_the_task(self):
        class Busy(World):
            def target(self, m, urgent):
                p = m.mouse
                return None if p and math.dist(p, (300, 500)) < 190 else visit(300, 500)
        c = Crow((0, 74), 0, random.Random(3))
        m = Mind(c, Busy(3), random.Random(3))
        m.arrive((-300, -60), (0, 74))
        for _ in range(60 * 6):
            m.advance(1 / 60, None)
        m.log.clear()
        m._run_away((300, 480))                                # o ponteiro está na caixa da tarefa
        names = set()
        for _ in range(60 * 8):
            m.advance(1 / 60, (300, 480))
            names.add(m.name)
        self.assertFalse(self.PECKS & names)
        for _ in range(60 * 8):                                # saiu de lá
            m.advance(1 / 60, (3000, 3000))
            names.add(m.name)
        self.assertTrue(self.PECKS & names)

    def test_finish_and_dismiss(self):
        for order, name in (("finish", "party"), ("dismiss", "leave")):
            m = mind()
            m.advance(.05, None)
            getattr(m, order)()
            names = set()
            for _ in range(60 * 20):
                m.advance(1 / 60, None)
                names.add(m.name)
            self.assertTrue(m.gone)
            self.assertIn(name, names)


class FakePrefs(QObject):
    crowsChanged = Signal()
    on = True

    def get(self, key):
        return self.on


class FlockTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QGuiApplication.instance() or QGuiApplication([])

    def setUp(self):
        self.now = datetime(2026, 12, 29, 14, 0)
        self.svc = AgendaService(Repository(":memory:"), today=lambda: self.now.date())
        self.prefs = FakePrefs()
        self.flock = Flock(self.svc, self.prefs, CFG, (1240, 1025), clock=lambda: self.now, rnd=random.Random(4))

    def add(self, title, start, end=None, day="2026-12-29"):
        return self.svc.add(day, title, start, end)

    def here(self):
        return {a.item_id for a in self.flock._actors if a.mind is not None and not a.mind.leaving}

    def run_for(self, seconds):
        for _ in range(int(seconds * 60)):
            self.flock.frame(1 / 60)

    def test_only_the_late_tasks_of_today(self):
        late = {self.add("Linha", "10:00"), self.add("Bloco", "11:00", "13:30")}
        self.add("Ainda vai", "15:00")
        self.add("Em curso", "13:00", "15:00")
        self.add("Começou agora", "13:45")                     # sem fim: vale até 14:15
        self.add("De ontem", "10:00", day="2026-12-28")        # essa espera na página dela
        done = self.add("Feita", "09:00")
        self.svc.set_done(done, True)
        self.flock.reload()
        self.run_for(5)
        self.assertEqual(self.here(), late)

    # ---- a página apareceu: cada um mostra a sua tarefa ----------------------------------
    def on_paper(self, width=200):
        """Uma pauta de mentira: linhas de meia hora com 20 px, textos de `width` px."""
        def answer(item_id):
            it = next(i for i in self.svc.day_items(self.flock._seen, google=False) if i["id"] == item_id)
            h, m = map(int, it["start_time"].split(":"))
            y = 230 + (h * 60 + m - 360) / 30 * 20
            self.flock.setTarget(190, y, 190 + width, y)
        self.flock.targetAsked.connect(answer)

    def watch(self, seconds):
        """Quem bicou o quê, de que lado, e se dois ficaram um em cima do outro."""
        pecked, sides, tight, lit = [], {}, [], set()
        listen = self.flock._listen

        def spy(a):
            for name, _ in a.mind.c.events:
                if name == "forte":
                    pecked.append(a.item_id)
                    sides[a.item_id] = a.mind.c.side()
            listen(a)
        self.flock._listen = spy
        dx, dy = CFG["showApart"]
        for _ in range(int(seconds * 60)):
            self.flock.frame(1 / 60)
            at = [a.mind.task for a in self.flock._actors if a.mind and a.mind.task]
            tight += [(p, q) for i, p in enumerate(at) for q in at[:i]
                      if abs(p[0] - q[0]) < dx and abs(p[1] - q[1]) < dy]
            lit = max(lit, {k for k, v in self.flock.glows.items() if v == 1}, key=len)
        self.flock._listen = listen
        return pecked, sides, tight, lit

    def test_opening_shows_every_late_task_once(self):
        self.on_paper()
        ids = [self.add(f"Tarefa {i}", f"{7 + i // 2:02d}:{i % 2 * 30:02d}") for i in range(8)]
        self.flock.reload()
        with mock.patch.object(mind_mod, "URGE", 0):
            pecked, sides, tight, lit = self.watch(20)
        self.assertEqual(sorted(pecked), sorted(ids))              # chegando, já passam na tarefa
        self.assertFalse(tight)
        self.assertEqual(self.flock.glows, {})
        homes = {a.key: tuple(a.mind.c.foot) for a in self.flock._actors if a.mind}
        self.assertEqual(len(set(homes.values())), 8)
        self.assertTrue(all(y not in range(300, 700) or x < 150 or x > 1200 for x, y in homes.values()))
        self.flock._begin()                                        # fechou e abriu de novo
        with mock.patch.object(moves, "HOP", 1e9), mock.patch.object(mind_mod, "URGE", 0):       # só a apresentação
            pecked, sides, tight, lit = self.watch(14)
        self.assertEqual(sorted(pecked), sorted(ids))
        self.assertFalse(tight)
        self.assertEqual(lit, set(ids))                            # no fim, todas acesas juntas
        self.assertEqual(set(sides.values()), {1, -1})             # uns pela caixa, outros pelo fim do texto
        self.assertEqual({a.key: tuple(a.mind.c.foot) for a in self.flock._actors if a.mind}, homes)
        self.assertFalse(self.flock._show)

    def test_each_page_has_its_own_crows(self):
        self.on_paper()
        old = {self.add("Ontem", "10:00", day="2026-12-28"), self.add("Ontem à noite", "21:00", "23:30", day="2026-12-28")}
        done = self.add("Ontem, feita", "11:00", day="2026-12-28")
        self.svc.set_done(done, True)
        self.add("Amanhã", "08:00", day="2026-12-30")
        today = self.add("Hoje", "09:00")

        def turn(day):
            self.flock.showDay(day)
            self.flock._page.stop()
            self.flock.reload()
        turn("2026-12-29")
        self.run_for(8)
        self.assertEqual(self.here(), {today})
        turn("2026-12-28")
        pecked = self.watch(12)[0]
        self.assertEqual((self.here(), set(pecked)), (old, old))
        self.assertEqual({a.mind.c.mood for a in self.flock._actors if a.mind}, {1.0})
        turn("2026-12-30")
        self.run_for(6)
        self.assertEqual(self.here(), set())
        turn("2026-12-29")
        self.assertEqual(set(self.watch(8)[0]), {today})

    def test_leafing_through_the_days_waits_for_the_last(self):
        self.add("Hoje", "09:00")
        for day in ("2026-12-29", "2026-12-28", "2026-12-27"):
            self.flock.showDay(day)
            self.flock.reload()                                    # outra mudança no meio: espera
        self.assertEqual(self.flock._seen, "")
        self.assertTrue(self.flock._page.isActive())

    def test_nobody_pecks_while_you_write(self):
        self.on_paper()
        task = self.add("Hoje", "09:00")
        self.flock.quiet = True
        self.flock.reload()
        self.assertEqual(self.watch(8)[0], [])
        self.assertEqual(self.here(), {task})
        self.flock.quiet = False                                   # parou de escrever: ele vai
        self.assertEqual(self.watch(9)[0], [task])

    def test_one_attack_at_a_time_and_none_while_you_write(self):
        self.add("Uma", "09:00")
        self.add("Outra", "10:00")
        self.flock.reload()
        self.run_for(8)
        a, b = [x.mind for x in self.flock._actors if x.mind]
        self.assertTrue(self.flock.may_attack(a))
        self.flock.quiet = True
        self.assertFalse(self.flock.may_attack(a))
        self.flock.quiet = False
        a._bothers, a._bothered = 9, a.clock
        a._run_away((a.c.foot[0] + 90, a.c.foot[1]))
        self.assertEqual(a.name, "attack")
        self.assertFalse(self.flock.may_attack(b))
        self.flock.frame(1 / 60)
        self.assertTrue(self.flock.loose)                          # no ar: a janela não o recorta

    def test_the_pointer_on_the_task_makes_it_wait(self):
        self.on_paper(100)
        task = self.add("Hoje", "09:00")
        self.flock.quiet = True
        self.flock.reload()
        self.run_for(6)
        self.flock.quiet = False
        near = [False]
        for _ in range(60 * 4):
            self.flock.pointerMoved(240, 350)                      # no meio do texto: perto dos dois lados
            self.flock.frame(1 / 60)
            near[0] |= any(a.mind and a.mind.task for a in self.flock._actors)
        self.assertFalse(near[0])
        self.flock.pointerMoved(700, 900)
        self.assertEqual(self.watch(9)[0], [task])

    # ---- tudo é motivo -----------------------------------------------------------------
    def settled(self, *starts):
        """Os corvos destas tarefas, já pousados e há tempo sem bicar."""
        self.on_paper()
        ids = [self.add(f"Tarefa {h}", h) for h in starts]
        self.flock.reload()
        self.run_for(12 + 2 * len(starts))
        self.assertFalse(self.flock._show)
        self.run_for(AGAIN_S + 1)
        return ids

    def test_whatever_happens_one_goes_and_pecks(self):
        """Clicou, salvou, rolou, voltou o ponteiro, fechou o menu: alguém vai lembrar da tarefa."""
        reasons = {"clicou ou rolou": self.flock.stir, "salvou": self.flock.touched,
                   "o ponteiro voltou": lambda: self.flock.pointerMoved(700, 990),
                   "parou de escrever": lambda: (setattr(self.flock, "quiet", True), setattr(self.flock, "quiet", False))}
        with mock.patch.object(mind_mod, "URGE", 0):
            ids = self.settled("08:00", "10:00", "12:00")
            order = []
            for name, happen in reasons.items():
                self.flock.pointerLeft()
                happen()
                self.app.processEvents()
                pecked = self.watch(10)[0]                         # de longe, a viagem leva uns 4 s
                with self.subTest(name):
                    self.assertEqual(len(pecked), 1)
                order += pecked
                self.run_for(CFG["stirGapMs"] / 1000 * 1.3)
            self.assertEqual(set(order[:3]), set(ids))             # vai quem está há mais tempo sem ir

    def test_after_one_pecks_the_others_give_it_a_rest(self):
        """Metade das idas (pedido do usuário, 30/12/2026): uma bicada vale pelo bando por um tempo. Quem é
        espantado não espera por isso."""
        with mock.patch.object(mind_mod, "URGE", 0):
            ids = self.settled("08:00", "10:00", "12:00", "13:00")
            n = 0
            for _ in range(60):
                self.flock.stir()                                  # um minuto clicando sem parar
                n += len(self.watch(1)[0])
            self.assertTrue(3 <= n <= 7, n)
            self.run_for(8)
            self.flock.stir()
            self.watch(6)
            a = next(a for a in self.flock._actors if a.mind and a.mind.calm)
            a.mind._patience = 9
            a.mind._run_away((a.mind.c.foot[0] + 90, a.mind.c.foot[1] - 30))
            self.assertIn(a.item_id, self.watch(7)[0])
            self.assertIn(a.item_id, ids)

    def test_reasons_do_not_pile_up(self):
        with mock.patch.object(mind_mod, "URGE", 0):
            self.settled("08:00", "10:00", "12:00", "13:00")
            most = 0
            for _ in range(60 * 20):
                self.flock.stir()                                  # cliques sem parar
                self.flock.frame(1 / 60)
                most = max(most, len(self.flock._busy_at_tasks()))
            self.assertLessEqual(most, CFG["stirTogether"])
            self.flock.quiet = True                                # escrevendo: guarda para depois
            self.run_for(AGAIN_S + 1)
            self.flock.stir()
            self.assertEqual(self.watch(6)[0], [])
            self.flock.quiet = False
            self.assertEqual(len(self.watch(7)[0]), 1)

    def test_scared_together_they_all_peck(self):
        """Antes só um por vez podia bicar: os outros apenas mudavam de lugar."""
        with mock.patch.object(mind_mod, "URGE", 0):
            ids = self.settled("08:00", "10:00", "12:00", "13:00")
            for a in self.flock._actors:
                if a.mind:
                    a.mind._patience = 9
                    a.mind._run_away((a.mind.c.foot[0] + 90, a.mind.c.foot[1] - 30))
            pecked, _, tight, _ = self.watch(9)
            self.assertEqual(sorted(pecked), sorted(ids))
            self.assertFalse(tight)

    def test_a_task_scrolled_away_is_pecked_at_the_edge(self):
        with mock.patch.object(mind_mod, "URGE", 0):
            self.flock.targetAsked.connect(lambda _id: self.flock.setHidden(400, 230))
            self.add("Rolada", "08:00")
            self.flock.reload()
            self.run_for(20)                                       # na chegada, desiste logo de mostrar
            self.assertFalse(self.flock._show)
            (m,) = [a.mind for a in self.flock._actors if a.mind]
            self.flock.stir()
            names, glow = set(), False
            for _ in range(60 * 6):
                self.flock.frame(1 / 60)
                names.add(m.name)
                glow |= bool(self.flock.glows)
            self.assertIn("swoop", names)
            self.assertFalse(glow)

    def test_a_task_out_of_sight_is_let_go(self):
        self.add("Hoje", "09:00")                                  # ninguém responde onde ela está
        self.flock.reload()
        self.run_for(30)
        self.assertFalse(self.flock._show)

    def test_repeating_task_keeps_its_crow_when_it_changes_id(self):
        first = self.add("Diária", "10:00", day="2026-12-20")
        self.svc.set_repeat(first, {"freq": "daily"})
        self.flock.reload()
        self.run_for(4)
        (virtual,) = self.here()
        self.assertTrue(virtual.startswith("r:"))
        self.svc.set_important(virtual, True)                  # o dia vira item, com outro id
        actor = next(a for a in self.flock._actors if a.mind)
        self.flock.reload()
        self.assertFalse(actor.mind.leaving)
        self.assertNotEqual(self.here(), {virtual})

    def test_crowd_fits_and_keeps_apart(self):
        for i in range(20):
            self.add(f"Tarefa {i}", f"{6 + i // 4:02d}:{i % 4 * 15:02d}")
        self.flock.reload()
        self.run_for(16)
        feet = [a.mind.c.foot for a in self.flock._actors if a.mind]
        self.assertEqual(len(feet), CFG["max"])
        gap = CFG["spacing"] * 120 / CFG["size"]
        for i, p in enumerate(feet):
            for q in feet[:i]:
                if abs(p[1] - q[1]) < 40:
                    self.assertGreater(abs(p[0] - q[0]), gap * .55)

    def test_a_crowd_waiting_is_mostly_still(self):
        """Sete corvos esperando não podem manter a animação ligada o tempo todo."""
        self.on_paper()
        for i in range(7):
            self.add(f"Tarefa {i}", f"{6 + i:02d}:00")
        self.flock.reload()
        self.run_for(10)
        minds = [a.mind for a in self.flock._actors if a.mind]
        self.assertEqual(len(minds), 7)

        def moving(seconds):
            on = 0
            for _ in range(seconds * 60):
                on += any([m.advance(1 / 60, None) for m in minds])
            return on / (seconds * 60)
        moving(60)
        self.assertLess(moving(300), .6)                       # com o ponteiro por perto há pouco
        self.flock._pointer_at -= 3600                         # ninguém usa a agenda há uma hora
        moving(120)
        self.assertLess(moving(300), .22)
        self.flock.pointerMoved(5, 5)                          # voltou: eles se animam
        self.assertLess(max(m.rest for m in minds), 13)

    def test_a_resting_crow_notices_the_pointer_at_once(self):
        self.add("Linha", "10:00")
        self.flock.reload()
        self.run_for(10)
        (a,) = [a for a in self.flock._actors if a.mind]
        self.flock.pointerMoved(5, 990)                        # entrar na agenda já é motivo para um ir bicar
        self.run_for(10)
        a.mind.rest = 60.0
        self.flock.frame(.001)
        self.assertFalse(self.flock.awake)
        x, y = a.mind.c.foot
        self.flock.pointerMoved((x + 900) * a.unit, y * a.unit)          # longe: continua
        self.assertFalse(self.flock.awake)
        self.flock.pointerMoved((x + 60) * a.unit, (y - 40) * a.unit)    # em cima dele: já
        self.assertTrue(self.flock.awake)
        self.run_for(1.5)
        self.assertNotEqual(a.mind.name, "idle")

    def test_never_lands_where_it_came_from(self):
        self.add("Linha", "10:00")
        self.flock.reload()
        self.run_for(10)
        (a,) = [a for a in self.flock._actors if a.mind]
        self.flock.targetAsked.connect(lambda _id: self.flock.setTarget(150, 300, 350, 300))
        for _ in range(12):
            home = tuple(a.mind.c.foot)
            a.mind._used.pop("peck", None)                     # como se já fizesse tempo
            self.flock._hush = -99.0
            a.mind.visit()
            self.run_for(1)
            self.assertIn(a.mind.name, ("fly", "swoop"))
            while not a.mind.calm:
                self.run_for(.1)
            self.assertGreater(math.dist(home, a.mind.c.foot), 105)

    def test_resting_forever_fits_the_timer(self):
        """A foto (--snapshot) deixa todos parados para sempre: o prazo não pode estourar o QTimer."""
        self.add("Linha", "10:00")
        self.flock.still_life()
        self.flock.frame(.5)
        self.assertFalse(self.flock.awake)
        self.assertLessEqual(self.flock._wake.interval(), 3_600_000)

    def test_switched_off(self):
        self.add("Linha", "10:00")
        self.prefs.on = False
        self.flock.reload()
        self.run_for(3)
        self.assertEqual(self.here(), set())
        self.assertFalse(self.flock.awake)

    def test_mask_covers_whoever_is_perched(self):
        self.add("Linha", "10:00")
        self.flock.reload()
        self.run_for(1)
        self.assertTrue(self.flock.loose)                      # voando: a janela inteira
        self.run_for(5)
        self.assertFalse(self.flock.loose)
        self.assertEqual(len(self.flock.maskRects()), 1)


class WindowTest(unittest.TestCase):
    def test_window(self):
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("crow_check.py"))],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for bad in ("Internal error", "TypeError", "ReferenceError", "Binding loop", "Unable to assign"):
            self.assertNotIn(bad, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
