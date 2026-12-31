"""Quem decide o que o corvo faz, olhando o que o ponteiro está fazendo. Não desenha nada.

Um corvo por cabeça; o que é de todos (poleiros, vez de bicar, por onde ir embora) vem do
`world`, que precisa ter:
    room(mind)          -> (x0, x1): até onde ele pode andar no poleiro em que está
    perch(mind, mouse)  -> (x, y): um lugar livre, longe do ponteiro
    target(mind, urgent)-> Visit: o que bicar; None = agora não dá (fica devendo); False = não há o quê.
                           urgent: foi espantado (vai na hora, mesmo com outros indo)
    way_out(mind)       -> (x, y) por onde some, no ar
    pace()              -> quantas vezes mais ele descansa entre um gesto e outro (1 = sozinho)
    may_show()          -> False se a pessoa começou a escrever: então não bica

Tudo é motivo para ir bicar a tarefa que o prende ali (pedido do usuário, 2026-12-30): levou susto, o
ponteiro passou perto, alguém mexeu na agenda (Flock.stir) ou, de vez em quando, nada. Se na hora não dá
(o ponteiro está em cima da tarefa, a pessoa escreve, outros estão indo), ele fica devendo e vai depois.
    back(mind)          -> (x, y) do poleiro para onde volta depois de mostrar a tarefa
    may_attack(mind)    -> False se atacar o ponteiro agora atrapalharia (escrevendo, outro já ataca)
"""
from __future__ import annotations

import math
import random
from collections import deque
from typing import NamedTuple

from . import moves
from .motion import DT

NEAR = 270                  # a partir daqui ele presta atenção no ponteiro
STARTLE_SPEED = 850         # chegou a mais de tantas unidades por segundo: susto
CALM = {"idle", "alert", "turn"}                         # parado no poleiro
LOOSE = CALM | {"curious", "sulk", "peck"}               # dá para interromper no meio
SHOW_REACH = 1000           # indo mostrar a tarefa ele atravessa a folha mais depressa
VISIT_REACH = 700           # espantado ou por conta própria, um pouco menos
OWED_S = 20                 # por quanto tempo ele lembra de uma bicada que não pôde dar
AGAIN_S = 25                # bicou há menos que isto: só volta à tarefa se for espantado
URGE = .04                  # a cada gesto de espera, a chance de ir bicar sem motivo (o dobro, sem paciência)
STARED_S = 1.6              # o ponteiro parado por perto, sem mais nada a fazer: ele vai mostrar a tarefa
REACTIONS = {"back", "startle", "curious", "sulk", "fly", "peck", "swoop", "arrive", "attack"}
# Quantas vezes o ponteiro o faz voar antes de ele revidar: sorteado a cada vez, em média duas (ataca
# na terceira). Sem incômodo por CALM_DOWN_S, ele esquece.
PATIENCE = (1, 2, 2, 3)
CALM_DOWN_S = 90


# as versões de cada reação (moves.py)
BACK = ("back_hop", "sneak_back", "moonwalk", "waddle")
STARTLE = (moves.startle, moves.play_dead, moves.dizzy, moves.bluff)
CURIOUS = (moves.curious, moves.pounce, moves.doze, moves.peekaboo)
SULK = (moves.sulk, moves.tantrum, moves.lecture, moves.tug)
PARTY = (moves.celebrate, moves.victory, moves.flips, moves.groove)
# como mostra a tarefa: no ar, sem pousar, num ponto só | no ar, ao longo do texto | pousa e bica |
# pousa, duas depressa e segue
VISIT = ("swoop", "sweep", "pecks", "knock")


class Visit(NamedTuple):
    """O que ele vai bicar."""
    mark: tuple                 # (x, y) da ponta do bico
    side: int                   # para que lado olha
    foot: tuple                 # onde pisa, se pousar (e o lugar que ocupa para os outros)
    length: float = 0.0         # quanto texto há dali para a frente
    seen: bool = True           # False = a tarefa está fora da parte à vista: bica a beira da pauta
    air: bool = False           # o ponteiro está perto: dá para bicar, mas não para pousar


class Styles:
    """Qual versão da reação vem agora: embaralhadas, sem repetir nenhuma antes de passar por
    todas. Um só para o bando inteiro: quem olha vê os corvos como um conjunto."""

    def __init__(self, rnd=None):
        self.rnd = rnd or random.Random()
        self._deck: dict[str, list] = {}
        self._last: dict = {}

    def next(self, name, versions):
        deck = self._deck.get(name)
        if not deck:
            deck = self._deck[name] = self.rnd.sample(versions, len(versions))
            if deck[-1] == self._last.get(name):
                deck.reverse()
        self._last[name] = deck.pop()
        return self._last[name]


class Mind:
    def __init__(self, crow, world, rnd=None, styles=None):
        self.c, self.world = crow, world
        self.rnd = rnd or random.Random()
        self.mouse = None                 # onde está o ponteiro (unidades do corvo), ou None
        self.clock = 0.0                  # anda também quando ele está quieto
        self.rest = 0.0                   # quieto por mais tantos segundos: nada a calcular
        self.name = "idle"
        self.gone = False
        self.spot = None                  # para onde está voando (quem escolhe é o world)
        self.log: list = []
        self._gen = None
        self._left = 0.0
        self._trail: deque = deque()
        self._still = 0.0
        self._hops = 0
        self._used: dict[str, float] = {}
        self.home = None                  # o poleiro de onde saiu: não volta direto para ele
        self._owes = -99.0                # até quando ele deve uma bicada
        self._going = None                # o que combinou de ir bicar (Visit), já conferido
        self._near = 0.0                  # desde quando o ponteiro está por perto, sem mais nada
        self._passed = False              # o ponteiro andou por perto
        self.styles = styles or Styles(self.rnd)
        self._back = BACK[0]              # como ele está recuando desta vez
        self._patience = self.rnd.choice(PATIENCE)
        self._bothers = 0                 # quantas vezes já voou por causa do ponteiro
        self._bothered = -99.0
        self.order = ""                  # "party" | "leave" | "visit" | "show": pedido de fora
        self.task = None                  # onde pisa ao bicar a tarefa (indo ou já lá)
        self.back = None                  # o poleiro que ficou guardado para a volta
        self._plan = None
        crow.mouse = lambda: self.mouse
        crow.dodge = 150.0

    # ---- pedidos de fora ---------------------------------------------------
    def arrive(self, start, to):
        self.gone = False
        self._start("arrive", moves.arrive(self.c, start, to))

    def finish(self):
        """A tarefa foi concluída: festeja e vai embora."""
        self.order = "party"
        self.rest = 0.0
        self.task = self.back = None

    def dismiss(self):
        """A tarefa saiu da lista (adiada, apagada): vai embora sem festa."""
        self.order = "leave"
        self.rest = 0.0
        self.task = self.back = None

    def stay(self):
        """A tarefa voltou a estar por fazer antes de ele ir."""
        if self.order in ("party", "leave"):
            self.order = ""

    def visit(self):
        """Aconteceu alguma coisa: é motivo para ir bicar a tarefa, assim que der."""
        self._owes = self.clock + OWED_S
        if self.name == "idle" and self.c.H is not None and self.c.grounded:      # estava só esperando
            self.c.reset()
            self.rest, self._gen = 0.0, None

    def show(self, foot, side, back, brisk=False, start=None):
        """Vai até a tarefa, bica e volta para `back`. foot, side: onde pisa e para que lado
        olha. start: de onde vem voando, se ainda não estava na folha."""
        self.task, self.back = tuple(foot), tuple(back)
        plan = self._point(foot, side, brisk, start)
        if start is not None:
            self.gone = False
            self._start("arrive", plan)
        else:
            self.order, self._plan, self.rest = "show", plan, 0.0

    @property
    def leaving(self):
        return self.name in ("party", "leave") or self.order in ("party", "leave")

    @property
    def calm(self):
        return self.name in CALM

    # ---- o tempo passa ---------------------------------------------------------
    def advance(self, dt, mouse) -> bool:
        """Anda dt segundos. False = nada mudou na imagem."""
        if self.gone:
            return False
        self.mouse = mouse
        if self.rest > 0 and not self.order and not self.noticed(mouse):
            self.rest -= dt
            self.clock += dt
            self._trail.clear()
            return False
        self.rest = 0.0
        self._left = min(.1, self._left + dt)
        while self._left >= DT and not self.gone:
            self._left -= DT
            self.clock += DT
            self._step()
        return True

    def noticed(self, m) -> bool:
        return m is not None and math.hypot(m[0] - self.c.foot[0], m[1] - self.c.foot[1] + 30) < NEAR + 60

    def _step(self):
        c = self.c
        e = self._sense()
        down = c.H is not None and (c.grounded or c.lying)
        busy = self.name in ("party", "leave")
        self._passed |= e is not None and e["d"] < NEAR
        if self.order and down and not c.lying and not busy:
            order, self.order = self.order, ""
            if order == "party":
                c.reset()
                self._start("party", self._party())
            elif order == "leave":
                c.reset()
                self._start("leave", self._leave())
            elif order == "show":
                if self.name in CALM:
                    c.reset()
                    self._start("fly", self._plan)
                else:                                  # distraiu-se: quem mandou manda de novo
                    self.task = self.back = None
            elif self.name in CALM:
                c.reset()
                self._start("fly", self._flee(None, visit=self._going))
        elif e and down and not busy:
            if self.name in LOOSE:
                self._decide(e)
            elif self._danger(e) and self.since(self.name) > (0 if self.name in ("back", "startle") else .9) \
                    and self.name not in ("arrive", "attack"):          # alcançou? larga tudo e foge
                self._run_away(e["m"])
        elif e and c.H is not None and not down and not busy and not c.lying and not c.spin \
                and self.name not in ("fly", "arrive", "attack") and self._caught_in_air():
            c.reset()                                   # saltou e o ponteiro continuou vindo
            self._bothers, self._bothered = self._bothers + 1, self.clock
            self._hops = 0
            self.task = self.back = None
            self._start("fly", self._flee(e["m"], air=True, later=self.name == "swoop"))
        if self._gen is None:
            self._next(e)
        try:
            next(self._gen)
        except StopIteration:
            self._next(e)
            if self.gone:
                return
            try:
                next(self._gen)
            except StopIteration:
                pass

    def _next(self, e):
        """Acabou o que estava fazendo."""
        if self.name in ("party", "leave"):
            self.gone, self._gen = True, None
            return
        if self.name in REACTIONS:
            self.c.follow = 0
        if self.name in ("curious", "sulk"):              # o descanso conta de quando ela acaba
            self._used[self.name] = self.clock
        if self.name in ("startle", "curious", "sulk"):
            self._owe()
        if e and e["d"] < NEAR:
            if self.name in ("idle", "fly", "arrive"):
                self._near = self.clock
            self.name, self._gen = "alert", self._watch()
        else:
            if self._passed:                              # só passou perto: também é motivo
                self._passed = False
                self._owe()
            self.name, self._gen = "idle", self._idle()

    def _start(self, name, gen):
        self.name, self._gen, self.rest = name, gen, 0.0
        self._used[name] = self.clock
        self.log.append((round(self.clock, 2), name))
        del self.log[:-40]

    def since(self, name):
        return self.clock - self._used.get(name, -99)

    # ---- o que o ponteiro está fazendo ---------------------------------------------
    def _sense(self):
        m = self.mouse
        if m is None:
            self._trail.clear()
            return None
        c, t, trail = self.c, self.clock, self._trail
        trail.append((t, m[0], m[1]))
        while trail and t - trail[0][0] > 3.5:
            trail.popleft()
        cx, cy = c.foot[0] + 12 * c.side(), c.foot[1] - 30

        def dist(q):
            return math.hypot(q[1] - cx, q[2] - cy)

        d = dist(trail[-1])
        if d > 560:                                        # longe demais para importar
            self._hops = 0
            return {"d": d, "speed": 0, "closing": 0, "roaming": 0, "straight": False, "aimed": False, "m": m}
        q = next((q for q in trail if t - q[0] <= .10), trail[-1])
        dt = max(.03, t - q[0])
        speed = math.hypot(m[0] - q[1], m[1] - q[2]) / dt
        closing = (dist(q) - d) / dt
        # a reta em que ele vem passa por cima do corvo, ou ao largo?
        vx, vy = m[0] - q[1], m[1] - q[2]
        aimed = abs(vx * (cy - m[1]) - vy * (cx - m[0])) < 110 * (math.hypot(vx, vy) or 1)
        path = list(trail)[::4]
        roaming = sum(math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(path, path[1:]) if dist(b) < 300)
        last = [q for q in trail if t - q[0] <= .3][::5] + [trail[-1]]
        walked = sum(math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(last, last[1:]))
        # vem direto para ele ou está só rodeando?
        straight = walked < 12 or (last[-1][0] - last[0][0] > .24 and math.hypot(
            last[-1][1] - last[0][1], last[-1][2] - last[0][2]) / walked > .93)
        self._still = self._still + DT if speed < 10 else 0.0
        if d > 260:
            self._hops = 0
        return {"d": d, "speed": speed, "closing": closing, "roaming": roaming, "straight": straight,
                "aimed": aimed, "m": m}

    def _danger(self, e):
        """Perto demais. Vindo direto, conta a velocidade; rodeando, não."""
        reach = 80 + (.26 * max(0, min(420, e["closing"])) if e["straight"] else 0)
        return e["d"] < reach + (45 if self.c.lying else 0)       # deitado, demora mais para sair

    def _caught_in_air(self):
        """No meio de um pulo e o ponteiro vem atrás: não dá para esperar cair."""
        t, mx, my = self._trail[-1]
        q = next(q for q in self._trail if t - q[0] <= .08)
        x, y = self.c.H
        ux, uy = x - mx, y - 14 - my
        d = math.hypot(ux, uy) or 1.0
        rush = ((mx - q[1]) * ux + (my - q[2]) * uy) / d / max(.03, t - q[0])
        return rush > 60 and d - .17 * rush < 62

    def _space(self):
        """Quanto ainda dá para recuar (e avançar) neste poleiro."""
        x0, x1 = self.world.room(self)
        x, side = self.c.foot[0], self.c.side()
        return (x - x0, x1 - x) if side > 0 else (x1 - x, x - x0)

    def _facing(self, m):
        """O espaço contado depois de virar para o ponteiro."""
        behind, ahead = self._space()
        return (ahead, behind) if (m[0] - self.c.foot[0]) * self.c.side() < -15 else (behind, ahead)

    def _decide(self, e):
        c, d, m = self.c, e["d"], e["m"]
        perched = self.name != "peck"
        behind, ahead = self._facing(m)
        # quem vem depressa é percebido de mais longe, senão chegaria antes de ele decolar
        if e["closing"] > STARTLE_SPEED and self.since("startle") > .5 \
                and d < 240 + min(260, .11 * (e["closing"] - STARTLE_SPEED)):
            if perched and behind > 52 and self.since("startle") > 6 \
                    and not (e["aimed"] and e["closing"] > 1300):
                c.reset()
                self._start("startle", self._startled())
            else:
                self._run_away(m, e["closing"] > 1500)
            return
        if self._danger(e):
            self._run_away(m)
            return
        if perched and 100 < d < 300 and e["roaming"] > 1150 - 350 * c.mood and self.name != "sulk" \
                and self.since("sulk") > 14:
            self._trail.clear()
            c.reset()
            move = self.styles.next("sulk", SULK)
            self._start("sulk", move(c, ahead if move is moves.lecture else behind))
            return
        if perched and self.name != "sulk" and d < 150 and (e["straight"] and e["closing"] > 18 or d < 112):
            if self._hops >= 3 or behind < 24:
                self._run_away(m)
                return
            if self.name == "curious":
                c.reset()
            self._start("back", self._step_back())
            return
        if self.name in ("sulk", "curious", "peck"):
            return
        if d < 250 and self._still > 1.2 and self.since("curious") > 7:
            self._start("curious", self.styles.next("curious", CURIOUS)(c, ahead))
            return
        if self.name == "alert" and (m[0] - c.foot[0]) * c.side() < -25:
            self._start("turn", moves.turn_to_mouse(c))

    # ---- o que ele faz -----------------------------------------------------------------
    def _owe(self):
        """Mais um motivo para ir bicar (se não acabou de fazer isso)."""
        if self.since("peck") > AGAIN_S:
            self._owes = self.clock + OWED_S

    def _pay(self):
        """Deve uma bicada: se der para ir agora, vai no próximo passo."""
        if self._owes <= self.clock or self.order:
            return False
        self._going = self.world.target(self, False)
        if self._going is False:
            self._owes = -99.0
        elif self._going:
            self.order = "visit"
        return bool(self._going)

    def _watch(self):
        self.c.follow = 1
        if self.clock - self._near > STARED_S:
            self._pay()
        yield from self.c.stand(.25)

    def _idle(self):
        c = self.c
        if self._owes <= self.clock and self.since("peck") > AGAIN_S \
                and self.rnd.random() < URGE * (1 + c.mood):
            self._owe()
        if self._pay():
            yield from c.stand(.05)
            return
        yield from moves.idle(c, self.rnd, self._space())
        for _ in range(60):
            if c.still():
                break
            yield from c.stand(.05)
        self.rest = self.rnd.uniform(5, 14) * (1 - .35 * c.mood) * self.world.pace()
        if self._owes > self.clock:
            self.rest = min(self.rest, 1.5)

    def _step_back(self):
        c = self.c
        yield from moves.turn_to_mouse(c)
        if self._hops == 0:
            self._back = self.styles.next("back", BACK)
        room = max(0, self._space()[0])
        i, self._hops = self._hops, self._hops + 1
        if i == 0 and self._back == "back_hop":
            yield from moves.wary(c)
        yield from getattr(moves, self._back)(c, i, room)
        self._owe()
        self.name = "alert"

    def _startled(self):
        c = self.c
        yield from moves.turn_to_mouse(c)
        yield from self.styles.next("startle", STARTLE)(c, max(0, self._space()[0]))

    def _point(self, foot, side, brisk, start):
        """Mostra a tarefa: vai até ela, bica e volta para o lugar."""
        c = self.c
        if start is None:
            yield from moves.fly_to(c, foot, 1, SHOW_REACH)
        else:
            yield from moves.arrive(c, start, foot)
        if c.side() != side:
            yield from c.hop(foot, moves.face(side))
        if self._may_peck():
            self.name = "peck"
            self._used["peck"] = self.clock
            yield from (moves.knock if brisk else moves.pecks)(c)
            c.follow = 1
            yield from c.stand(c.about(.2, .4))
        self.name = "fly"
        self._used["fly"] = self.clock
        self.task = None
        yield from moves.fly_to(c, self.world.back(self), 0, .7 * SHOW_REACH)

    def _run_away(self, m, at_once=False):
        """O ponteiro chegou perto demais: voa; ou, se já perdeu a paciência, ataca e aí voa."""
        self._hops = 0
        self.task = self.back = None
        lying, later = self.c.lying, self.name == "peck"
        if self.clock - self._bothered > CALM_DOWN_S:
            self._bothers = 0
        self._bothered = self.clock
        self.c.reset()
        if self._bothers >= self._patience and not lying and self.world.may_attack(self):
            self._bothers, self._patience = 0, self.rnd.choice(PATIENCE)
            self._start("attack", self._attack(at_once))
        else:
            self._bothers += 1
            self._start("fly", self._flee(m, lying, at_once, later=later))

    def _attack(self, at_once):
        home = tuple(self.c.foot)
        if not (yield from moves.attack(self.c, at_once)):
            self._bothers = self._patience                # nem uma bicada: continua bravo
        self.name = "fly"
        self._used["fly"] = self.clock
        yield from self._flee(self.mouse, air=True)
        self.home = home

    def _flee(self, m, lying=False, at_once=False, air=False, visit=None, later=False):
        """Levanta voo, passa na tarefa e bica (no ar ou pousado); pousa em outro lugar, longe do
        ponteiro. air: já está voando. visit: o que bicar, se já foi combinado. later: o ponteiro o
        espantou da própria tarefa, então só volta lá depois."""
        c = self.c
        if lying:                                     # estava fingindo: pula de pé, para o lado livre
            away = -1 if m and m[0] > c.H[0] else 1
            x0, x1 = self.world.room(self)
            yield from moves.get_up(c, max(x0 - c.H[0], min(x1 - c.H[0], 40 * away)))
        self.home = tuple(c.foot)
        hurry = 2 if at_once else m is not None and math.hypot(m[0] - c.foot[0], m[1] - c.foot[1] + 30) < 150
        if not visit:
            visit = None if later else self.world.target(self, True)
        self._owes = self.clock + OWED_S if visit is None else -99.0       # não deu: bica depois
        if visit:
            self.task = visit.foot
            air = yield from self._point_out(visit, hurry, air)
            hurry, self.task = False, None
            self.name = "fly"
        self._used["fly"] = self.clock
        to = self.world.perch(self, self.mouse or m)
        yield from (moves.fly_off(c, to) if air else moves.fly_to(c, to, hurry))

    def _may_peck(self):
        """Chegou à tarefa: ainda faz sentido bicar? (a pessoa escreve; ou já a concluiu, no caminho)"""
        return self.world.may_show() and not self.leaving

    def _point_out(self, visit, hurry, air):
        """Vai até a tarefa e bica. Devolve True se terminou no ar."""
        c, side = self.c, visit.side
        way = self.styles.next("visit", VISIT)
        n = 3 + (c.mood > .55)
        if way in ("swoop", "sweep") or air or visit.air or not visit.seen:
            step = min(95.0, (visit.length - 20) / (n - 1)) if way == "sweep" and not visit.air else 0
            if step < 25:                             # texto curto: bica sempre ali, sem ser no mesmo ponto
                step = 5.0
            marks = [(visit.mark[0] + side * step * k, visit.mark[1]) for k in range(n)]
            yield from moves.fly_over(c, marks[0], side, hurry, air, VISIT_REACH)
            if self._may_peck():
                self.name = "swoop"
                self._used["peck"] = self.clock
                yield from moves.air_pecks(c, marks, side, ("bate", "forte") if visit.seen else ("beira", "beira"))
            return True
        yield from moves.fly_to(c, visit.foot, hurry, VISIT_REACH)
        if c.side() != side:
            yield from c.hop(visit.foot, moves.face(side))
        if self._may_peck():
            self.name = "peck"
            self._used["peck"] = self.clock
            yield from getattr(moves, way)(c)
            c.follow = 1
            yield from c.stand(c.about(.4, .4))
        return False

    def _party(self):
        c = self.c
        out = self.world.way_out(self)
        side = 1 if out[0] > c.foot[0] else -1
        move = self.styles.next("party", PARTY)
        if move is moves.victory:                     # termina no ar
            yield from move(c, side)
            yield from moves.vanish(c, out, (side * 300, 0))
        else:
            yield from move(c)
            yield from moves.leave(c, out)

    def _leave(self):
        yield from moves.leave(self.c, self.world.way_out(self))
