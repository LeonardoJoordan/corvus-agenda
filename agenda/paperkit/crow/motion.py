"""O movimento do corvo: um bonequinho com molas, não uma animação gravada.

No chão, corpo, cabeça, cauda e olhos são molas amortecidas que perseguem um alvo; no ar, o
quadril segue uma trajetória com impulso e freio, e a sustentação das asas empurra o corpo.
As reações (moves.py) só mudam os alvos, um passo de 1/120 s por vez. Por isso podem ser
interrompidas em qualquer instante sem salto na imagem.

Unidades: as do desenho (corvo com ~120 de comprimento), y para baixo, ângulos em graus.
Nada aqui conhece Qt, a tela ou tarefas.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

FS = 120                       # passos por segundo
DT = 1 / FS
BACK_OFF = .85                 # a menos disto do alcance do desvio, não basta contornar: também se afasta
DODGE_MAX = 230.0              # o maior desvio em voo: mais que isso, a volta ao rumo seria um salto

# Pontos do desenho parado, de perfil para a direita (os pés em FEET).
HIP = (66, 58)
FEET = (69, 74)
NECK = (76, 33)
TAIL = (50, 50)
BEAK = (126, 46)
# a inclinação em que o bico alcança a caixa da tarefa: (corpo, cabeça, avanço, descida)
PECK_POSE = (26, 22, 6, 4)


def rot(p, a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return p[0] * c - p[1] * s, p[0] * s + p[1] * c


def mix(a, b, t):
    return a + (b - a) * t


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (6 * t - 15) + 10)


def beak_tip(foot, pose=PECK_POSE, side=1):
    """Onde fica a ponta do bico com os pés em `foot`, nesta pose."""
    p, h, dx, dy = pose
    a = rot((NECK[0] - HIP[0], NECK[1] - HIP[1]), p)
    b = rot((BEAK[0] - NECK[0], BEAK[1] - NECK[1]), h)
    return foot[0] + side * (-3 + dx + a[0] + b[0]), foot[1] - 16 + dy + a[1] + b[1]


class Spring:
    """Mola amortecida: w = rapidez, z = amortecimento (abaixo de 1, balança antes de parar)."""

    __slots__ = ("x", "target", "v", "w", "z")

    def __init__(self, x=0.0, w=20.0, z=0.8):
        self.x = self.target = float(x)
        self.v = 0.0
        self.w, self.z = w, z

    def to(self, target, w=None, z=None):
        self.target = float(target)
        self.w = w or self.w
        self.z = z or self.z

    def step(self, dt=DT, n=4):
        h = dt / n
        for _ in range(n):
            self.v += h * (self.w * self.w * (self.target - self.x) - 2 * self.z * self.w * self.v)
            self.x += h * self.v
        return self.x

    def quiet(self):
        return abs(self.v) < 0.4 and abs(self.x - self.target) < 0.04


def spline(ts, ps, v0, v1):
    """Cúbica suave pelos pontos, com a velocidade dada nas pontas."""
    n = len(ts)
    h = [ts[i + 1] - ts[i] for i in range(n - 1)]
    a, b, c, d = [0.0] * n, [1.0] * n, [0.0] * n, [0.0] * n
    d[0], d[-1] = v0, v1
    for i in range(1, n - 1):
        a[i], b[i], c[i] = h[i], 2 * (h[i - 1] + h[i]), h[i - 1]
        d[i] = 3 * (h[i] * (ps[i] - ps[i - 1]) / h[i - 1] + h[i - 1] * (ps[i + 1] - ps[i]) / h[i])
    for i in range(1, n):
        m = a[i] / b[i - 1]
        b[i] -= m * c[i - 1]
        d[i] -= m * d[i - 1]
    v = [0.0] * n
    v[-1] = d[-1] / b[-1]
    for i in range(n - 2, -1, -1):
        v[i] = (d[i] - c[i] * v[i + 1]) / b[i]

    def f(t):
        i = 0
        while i < n - 2 and t > ts[i + 1]:
            i += 1
        u = (t - ts[i]) / h[i]
        q = u * u
        k = q * u
        return ((2 * k - 3 * q + 1) * ps[i] + (k - 2 * q + u) * h[i] * v[i]
                + (3 * q - 2 * k) * ps[i + 1] + (k - q) * h[i] * v[i + 1])
    return f


@dataclass(slots=True)
class State:
    """Um instante do corvo: tudo o que o desenho precisa saber."""
    H: tuple                   # quadril
    foot: tuple
    ground: bool               # pés no chão
    pitch: float               # inclinação do corpo
    spin: float                # giro do corpo inteiro em volta do quadril (cambalhota)
    head: float
    front: bool                # rosto virado para quem olha
    squash: float              # achatamento da cabeça ao virar
    yaw: float                 # 0 = direita, 180 = esquerda
    pupil: tuple
    beak: float                # abertura
    ext: float                 # asas: 0 = dobradas, 1 = abertas
    th1: float                 # ângulo do braço e da ponta da asa
    th2: float
    fold: float                # ponta recolhida na subida da batida
    tail: float
    lid: float                 # abertura do olho
    wide: float                # olho arregalado
    neck: float
    kick: float                # pernas batendo no ar
    leg: float                 # pernas recolhidas
    shadow: float
    feet: tuple = (0.0, 0.0, 0.0, 0.0)     # cada pé fora do lugar (x, y do de trás; x, y do da frente)
    anger: float = 0.0         # olhar zangado: a pálpebra desce inclinada para o bico
    size: float = 1.0          # menor = longe (chegando ou indo embora)
    fade: float = 1.0


class Crow:
    def __init__(self, foot, face=0, rnd=None):
        """rnd: de onde vem a variação natural (random.Random); None = sempre igual."""
        self.t = 0.0
        self.now = 0.0
        self.foot = list(foot)
        self.yaw = float(face)
        self.rnd = rnd
        self.mood = 0.0                        # 0 = calmo … 1 = sem paciência (atraso da tarefa)
        self.events: list[tuple[str, float]] = []
        self.mouse = None                      # função → (x, y) do ponteiro, ou None
        self.ceiling = -1e9                    # o quadril não passa daqui para cima
        self.walls = (-1e9, 1e9)               # nem daqui para os lados, no ataque
        self.dodge = 0.0                       # no ar, a que distância desvia do ponteiro (0 = não)
        self._off = (Spring(0, 13, 1), Spring(0, 13, 1))
        self._was, self._pass = None, 0        # o ponto anterior do voo; por que lado contorna o ponteiro
        # corpo
        self.dx, self.dy = Spring(0, 20, .7), Spring(0, 22, .45)
        self.pitch = Spring(0, 20, .6)
        self.tail = Spring(0, 30, .3)
        # cabeça e olhos
        self.head = Spring(-14, 52, .78)
        self.neck = Spring(0, 34, .8)
        self.beak = Spring(0, 70, .7)
        self.squash = Spring(1, 75, .85)
        self.px, self.py = Spring(1, 70, .9), Spring(0, 70, .9)
        self.wide, self.lid = Spring(0, 60, .7), Spring(1, 40, 1)
        self.anger = Spring(0, 26, 1)
        self.front = False
        # asas e pernas
        self.ext, self.mid, self.amp = Spring(0, 34, .9), Spring(20, 20, .9), Spring(0, 18, .9)
        self.phase = self.rate = 0.0
        self.leg, self.shadow = Spring(0, 26, .8), Spring(1, 30, 1)
        self.feet = [Spring(0, 60, 1) for _ in range(4)]
        self.heading = None                    # para onde está girando sobre os pés (graus), ou None
        self._sway = 0                         # no rodopio, o corpo pende para onde pendia
        self.kick = 0.0
        self.spin = 0.0
        self.size = self.fade = 1.0
        self.air = 0.0
        self.follow = 0.0                      # 0–1: quanto a cabeça segue o ponteiro
        self.H = None
        self.grounded = True
        self.lying = False                     # de costas no chão (fingindo de morto)
        self._blink = self._ruffle = -9.0
        self._vy = 0.0
        self._plan: list = []
        self._springs = (self.head, self.px, self.py, self.beak, self.ext, self.mid, self.amp, self.squash,
                         self.leg, self.shadow, self.wide, self.lid, self.neck, self.anger)

    # ---- variação natural ---------------------------------------------
    def pick(self, usual, *others):
        """O valor de sempre ou, com sorte (rnd), um dos parecidos."""
        return usual if self.rnd is None else self.rnd.choice((usual, *others))

    def about(self, v, spread=.18):
        return v if self.rnd is None else v * self.rnd.uniform(1 - spread, 1 + spread)

    # ---- comandos, já ou daqui a `after` segundos ----------------------
    def at(self, after, fn):
        self._plan.append((self.t + after, fn))
        self._plan.sort(key=lambda q: q[0])
        return self

    def look(self, h=None, px=None, py=None, front=None, w=52):
        def go():
            if h is not None:
                self.head.to(h, w)
            if px is not None:
                self.px.to(px)
            if py is not None:
                self.py.to(py)
            if front is not None and front != self.front:
                self.front = front
                self.squash.x, self.squash.v = .62, 0.0
                self.squash.to(1)
        return go

    def wink(self):
        self._blink = self.t

    def ruffle(self):
        """Arrepia as penas."""
        self._ruffle = self.t

    def caw(self):
        self.beak.to(17)
        self.head.to(self.head.target - 9)
        self.at(.13, lambda: (self.beak.to(0), self.head.to(self.head.target + 9)))

    def wag(self, v=300):
        def go():
            self.tail.v = v
        return go

    def mark(self, name):
        self.events.append((name, self.t))

    # ---- um passo -------------------------------------------------------
    def tick(self, H, ground):
        while self._plan and self._plan[0][0] <= self.t + 1e-9:
            self._plan.pop(0)[1]()
        if self.follow and self.mouse and self.mouse():
            self._track()
        for q in self._springs:
            q.step()
        for q in self.feet:
            if q.x or q.target:
                q.step()
        self.phase += self.rate * DT
        u = self.phase % 1
        # a sustentação empurra o corpo no ritmo das asas
        H = (H[0], H[1] + 2.7 * (self.amp.x / 48) * math.cos(2 * math.pi * (u - .06)) * self.air)
        vy = (H[1] - self.H[1]) * FS if self.H else 0.0
        self.tail.target = -.32 * self.pitch.v * .12 - .010 * vy - 8 * self.air
        self.tail.step()
        self.tail.v += -.0009 * (vy - self._vy) * FS * .6 * DT * FS * .05
        self._vy = vy
        self.H, self.grounded = H, ground
        self.now = self.t
        self.t += DT

    @staticmethod
    def _stroke(u):
        """Batida: descer é mais longo e forte; subir é mais rápido, com a ponta dobrada."""
        u %= 1
        return math.cos(math.pi * u / .56) if u < .56 else -math.cos(math.pi * (u - .56) / .44)

    def state(self) -> State:
        t, u, a = self.now, self.phase % 1, self.amp.x
        fold = max(0.0, math.sin(math.pi * (u - .56) / .44)) if u > .56 else 0.0
        e = t - self._ruffle
        shake = math.exp(-e * 4.5) * math.sin(e * 2 * math.pi * 9.5) if 0 <= e < .8 else 0.0
        return State(
            H=self.H or self.rest(), foot=tuple(self.foot), ground=self.grounded,
            pitch=self.pitch.x + 6 * shake + 1.6 * (a / 48) * math.sin(2 * math.pi * u) * self.air,
            spin=self.spin, head=self.head.x - 15 * shake, front=self.front, squash=self.squash.x, yaw=self.yaw,
            pupil=(self.px.x, self.py.x), beak=max(0.0, self.beak.x),
            ext=max(0.0, min(1.06, self.ext.x + .16 * abs(shake))),
            th1=self.mid.x + a * self._stroke(u), th2=self.mid.x * .9 + a * 1.12 * self._stroke(u - .13),
            fold=fold * min(1, abs(a) / 40), tail=max(-16.0, min(16.0, self.tail.x)),
            lid=min(self._eye(t), max(.07, self.lid.x)), wide=self.wide.x, neck=self.neck.x,
            kick=self.kick * math.sin(2 * math.pi * 7.5 * t), leg=self.leg.x,
            shadow=max(0.0, min(1.0, self.shadow.x)), feet=tuple(q.x for q in self.feet),
            anger=max(0.0, min(1.0, self.anger.x)), size=self.size, fade=self.fade)

    def _eye(self, t):
        d = t - self._blink
        if d < 0 or d > .13:
            return 1.0
        return max(.07, 1 - d / .04) if d < .04 else (.07 if d < .06 else min(1.0, .07 + (d - .06) / .07))

    def _track(self):
        """Os olhos seguem o ponteiro direto; a cabeça vai aos saltinhos, como a dos pássaros."""
        mx, my = self.mouse()
        side = self.side()
        nx, ny = self.H or self.rest()
        nx, ny = nx + 10 * side, ny - 25
        ahead = (mx - nx) * side
        a = math.degrees(math.atan2(my - ny, max(1, ahead) if ahead > -30 else ahead))
        if self.front:
            self.px.to(max(-1.8, min(1.8, (mx - nx) / 60)))
            self.py.to(max(-1.5, min(1.8, (my - ny) / 50)))
            return
        self.px.to(1.7 * math.cos(math.radians(a)))
        self.py.to(1.7 * math.sin(math.radians(a)))
        goal = max(-36, min(24, (a if abs(a) < 100 else 0) - 15)) * self.follow
        if abs(goal - self.head.target) > 7:
            self.head.to(goal, 52)

    def reset(self):
        """Larga a reação no meio e volta ao repouso, sem salto: as molas fazem a passagem."""
        self._plan = []
        if self.grounded and self.H:           # no meio do impulso, o corpo não está onde as molas dizem
            r = self.rest()
            self.dx.x, self.dy.x = (self.H[0] - r[0]) * self.side(), self.H[1] - r[1]
        self.follow = self.kick = self.rate = 0.0
        self._sway = 0
        self.squash.to(1)
        if self.front:
            self.front = False
            self.squash.x = .62
        for q, v in ((self.wide, 0), (self.lid, 1), (self.anger, 0), (self.neck, 0), (self.ext, 0), (self.amp, 0),
                     (self.beak, 0), (self.pitch, 0), (self.dx, 0), (self.dy, 0), *((q, 0) for q in self.feet)):
            q.to(v)
        self.heading = 180.0 * round(self.yaw / 180) if self.yaw % 180 else None    # estava de frente: desvira

    def still(self) -> bool:
        """Nada se mexe: dá para parar o relógio até a próxima ação."""
        return (self.grounded and self.heading is None and not self._plan and self.t - self._ruffle > .8 and self.t - self._blink > .14
                and all(q.quiet() for q in (*self._springs, *self.feet, self.pitch, self.dx, self.dy))
                and abs(self.tail.v) < .4)

    def side(self):
        return 1 if math.cos(math.radians(self.yaw)) > 0 else -1

    def head_room(self):
        """Quanto ele pode subir daqui sem a asa encostar no alto da janela."""
        return max(0.0, self.foot[1] - 16 - self.ceiling)

    def rest(self):
        return self.foot[0] - 3 * math.cos(math.radians(self.yaw)), self.foot[1] - 16

    # ---- no chão ---------------------------------------------------------
    def stand(self, dur):
        for _ in range(round(dur * FS)):
            r = self.rest()
            self.dx.step()
            self.dy.step()
            self.pitch.step()
            if self.heading is not None:
                self._steer()
            yield self.tick((r[0] + self.dx.x * (self._sway or self.side()), r[1] + self.dy.x), True)

    def _steer(self):
        d = self.heading - self.yaw
        self.yaw += d * min(1.0, 13 * DT)
        if abs(d) < 1:
            self.yaw, self.heading = self.heading % 360, None

    def face_you(self):
        """Gira sobre os pés até ficar de frente para quem olha (quase: ainda tem um lado)."""
        self.heading = 80.0 if self.side() > 0 else 100.0

    def face_side(self):
        self.heading = 0.0 if self.side() > 0 else 180.0

    def walk(self, dist, steps=4, dur=.17, lift=3.4, sway=4.0, lean=0.0, beat=None):
        """Anda de verdade, um pé de cada vez; o pé apoiado não escorrega. dist > 0 = para onde ele
        aponta, < 0 = de ré. beat(k): chamado a cada passo."""
        way = self.side() * (1 if dist > 0 else -1)
        x0, far = self.foot[0], abs(dist)
        n = max(1, round(dur * FS))
        at = [x0, x0]                                  # onde cada pé está

        def centre(q):                                 # arranca e para sem tranco
            return x0 + way * far * (q - .5 * math.sin(2 * math.pi * q) / (2 * math.pi))

        for k in range(steps + 1):
            last = k == steps                          # o passo que junta os pés
            i, a = k % 2, at[k % 2]
            goal = centre(min(1, (k + 1) / steps)) + (way * far / steps * .5 if k < steps - 1 else 0)
            self.pitch.to(lean + (0 if last else sway if i else -sway), 24, .7)
            self.dy.v += 26
            if beat and not last:
                beat(k)
            m = round(n * .7) if last else n
            for j in range(1, m + 1):
                u = j / m
                self.foot[0] = centre(min(1, (k + u) / steps))
                at[i] = mix(a, goal, smooth(u))
                for f in (0, 1):
                    q = self.feet[2 * f]
                    q.x = q.target = at[f] - self.foot[0]
                    q.v = 0.0
                q = self.feet[2 * i + 1]
                q.x = q.target = -lift * math.sin(math.pi * u)
                q.v = 0.0
                yield from self.stand(DT)
            self.feet[2 * i + 1].x = self.feet[2 * i + 1].target = 0.0
        for q in self.feet:
            q.x = q.target = q.v = 0.0

    def twirl(self, turns=1, dur=.5):
        """Rodopia sobre os pés e para virado para o mesmo lado."""
        y0, n = self.yaw, round(dur * FS)
        self.heading, self._sway = None, self.side()
        for i in range(1, n + 1):
            self.yaw = y0 + 360 * turns * (1 - (1 - i / n) ** 2)
            yield from self.stand(DT)
        self.yaw, self._sway = y0, 0

    def crouch(self, deep=9, lean=9, dur=.17, hold=.05):
        self.dy.to(deep, 26, .95)
        self.dx.to(3, 22, .9)
        self.pitch.to(lean, 24, .9)
        yield from self.stand(dur + hold)

    def push(self, v0, dur, out):
        """O impulso: as pernas esticam até o corpo sair com a velocidade v0."""
        side = self.side()
        r = self.rest()
        a, b = (self.H[0], self.H[1]), (r[0] + out[0] * side, r[1] + out[1])
        va = (self.dx.v * side, self.dy.v)
        n = round(dur * FS)
        for i in range(1, n + 1):
            u = i / n
            q = u * u
            k = q * u
            p = [(2 * k - 3 * q + 1) * a[j] + (k - 2 * q + u) * dur * va[j]
                 + (3 * q - 2 * k) * b[j] + (k - q) * dur * v0[j] for j in (0, 1)]
            self.pitch.step()
            yield self.tick(p, True)
        return b

    def touch_down(self, v, stiff=(17, .62, 23, .40, 17, .42)):
        """Os pés tocam o chão: a queda vira balanço das molas."""
        side, r = self.side(), self.rest()
        self.dx.x, self.dx.v = (self.H[0] - r[0]) * side, v[0] * side
        self.dy.x, self.dy.v = self.H[1] - r[1], v[1]
        self.dx.to(0, *stiff[0:2])
        self.dy.to(0, *stiff[2:4])
        self.pitch.to(0, *stiff[4:6])
        self.leg.to(0, 40)
        self.shadow.to(1)

    # ---- no ar -----------------------------------------------------------
    def fly(self, start, v0, knots, land, v1, face, turn=None, plan=(), wary=.20, hover=False, late=None):
        """knots = [(t, x, y)] do quadril; land = onde os pés pousam; turn = (t0, t1) da meia-volta;
        wary = em quanto tempo começa a desviar do ponteiro (já no ar, na hora). hover: não pousa,
        land é onde o quadril fica, batendo asas. late = (t0, t1): voa virado para o outro lado e só
        então se vira para `face`."""
        dur = knots[-1][0]
        side = 1 if math.cos(math.radians(face)) > 0 else -1
        end = land if hover else (land[0] - 3 * side, land[1] - 17.5)
        ts = [0] + [k[0] for k in knots]
        top = self.ceiling
        fx = spline(ts, [start[0]] + [k[1] for k in knots[:-1]] + [end[0]], v0[0], v1[0])
        fy = spline(ts, [start[1]] + [max(top, k[2]) for k in knots[:-1]] + [end[1]], v0[1], v1[1])
        y0, self.heading = self.yaw, None
        ahead = 180 - face if late else face           # para onde olha durante a travessia
        if turn is None and y0 != ahead:               # decolou no meio de um giro: termina no ar
            y0 = y0 % 360 - (360 if abs(y0 % 360 - ahead) > 180 else 0)
            turn = (0, .22)
        for d, fn in plan:
            self.at(d, fn)
        self.leg.to(1)
        self.shadow.to(0)
        self._was, self._pass = None, 0
        for i in range(1, round(dur * FS) + 1):
            t = i / FS
            self.air = smooth(t / .12) * (1.0 if hover else smooth((dur - t) / .12))
            if turn:
                self.yaw = mix(y0, ahead, smooth((t - turn[0]) / (turn[1] - turn[0])))
            if late and t > late[0]:
                self.yaw = mix(ahead, face, smooth((t - late[0]) / (late[1] - late[0])))
            self.pitch.step()
            yield self.tick(self.around((fx(t), fy(t)), smooth(t / wary) * smooth((dur - t) / .40)), False)
        self.yaw = face
        if hover:
            self.foot = [end[0] + 3 * side, end[1] + 16]     # onde ele está, para quem perguntar
            return
        self.air, self.foot = 0.0, list(land)
        self.touch_down(v1)

    def around(self, p, k=1.0):
        """O ponto do voo, desviado do ponteiro se ele estiver no caminho (k: 0 nas pontas)."""
        if not self.dodge:
            return p
        ox, oy = self._off
        m = self.mouse() if self.mouse else None
        x, y = p[0] + ox.x, p[1] + oy.x
        d = math.hypot(x - m[0], y - 14 - m[1]) if m else 1e9
        beside = self._beside(p, m)
        if beside:
            tx, ty = beside
            near = BACK_OFF * self.dodge - d
            if near > 0 and d > 1:                          # colado nele: também se afasta
                tx, ty = tx + (x - m[0]) / d * 2 * near, ty + (y - 14 - m[1]) / d * 2 * near
            far = min(1.0, DODGE_MAX / (math.hypot(tx, ty) or 1))
            ox.target, oy.target = tx * far, ty * far
        elif d < self.dodge:
            push = (self.dodge - d) * 1.5 + 20
            ux, uy = ((x - m[0]) / d, (y - 14 - m[1]) / d) if d > 1 else (0.0, 1.0)
            if uy < .8 and m[1] + 14 - .7 * self.dodge < self.ceiling:      # não cabe por cima: passa por baixo
                ux, uy = .6 * ux, .8
            tx, ty = ox.x + ux * push, oy.x + uy * push
            far = min(1.0, DODGE_MAX / (math.hypot(tx, ty) or 1))
            ox.target, oy.target = tx * far, ty * far
        else:
            ox.target = oy.target = 0.0
        ox.step()
        oy.step()
        return p[0] + ox.x * k, max(self.ceiling, p[1] + oy.x * k)

    def _beside(self, p, m):
        """O ponteiro está à frente, no caminho: quanto sair para o lado e contorná-lo. Empurrado só para
        trás, ele travava de cara com o ponteiro e o atravessava na hora de pousar. None = não está."""
        was, self._was = self._was, p
        if m is None or was is None:
            return None
        vx, vy = (p[0] - was[0]) * FS, (p[1] - was[1]) * FS
        speed = math.hypot(vx, vy)
        if speed < 60:
            return None
        vx, vy = vx / speed, vy / speed
        rx, ry = m[0] - p[0], m[1] + 14 - p[1]
        ahead = rx * vx + ry * vy - .12 * speed         # a mola demora: conta com onde ele vai estar
        lat = ry * vx - rx * vy                         # de que lado do rumo está o ponteiro
        if not -.3 * self.dodge < ahead < self.dodge or abs(lat) > self.dodge:
            self._pass = 0
            return None
        if not self._pass:                              # escolhe o lado uma vez só, senão hesita
            self._pass = -1 if lat > 0 else 1
            if self._pass * vx < -.3 and m[1] + 14 - .5 * self.dodge < self.ceiling:      # não cabe por cima
                self._pass = -self._pass
        out = self._pass * max(0.0, math.sqrt(self.dodge ** 2 - ahead ** 2) + self._pass * lat)
        return -vy * out, vx * out

    def hop(self, to, face, high=13, g=1900, deep=5.5, lean=5, prep=.085, wing=.42, end=0):
        """Pulinho, virando o corpo se preciso: agacha, vai por balística pura e pousa na mola."""
        yield from self.crouch(deep, lean, prep, .0)
        v = math.sqrt(2 * g * min(high, self.head_room() + 14))
        dur = 2 * v / g
        self.ext.to(wing, 40)
        self.mid.to(34)
        yield from self.push(((to[0] - self.foot[0]) / dur, -v), .06, (0, -2))
        self.leg.to(.55)
        self.shadow.to(.35)
        y0, a, n, self.heading = self.yaw, self.H, round(dur * FS), None
        side = 1 if math.cos(math.radians(face)) > 0 else -1
        for i in range(1, n + 1):
            t, u = i / FS, i / n
            self.yaw = mix(y0, face, smooth(u * 1.12 - .06))
            self.pitch.step()
            yield self.tick((mix(a[0], to[0] - 3 * side, u), a[1] - v * t + g * t * t / 2), False)
        self.yaw, self.foot = face, list(to)
        self.touch_down((0, v * .8), (17, .7, 24, .42, 17, .45))
        self.dx.x = 0.0
        self.dy.target = abs(end) * .35
        self.pitch.target = float(end)
        self.pitch.v += 60
        self.ext.to(0, 26)
        self.mid.to(20)

    def wings_up(self):
        self.ext.to(1, 30)
        self.mid.to(12, 30)
        self.amp.to(56, 30)
        self.phase = self.rate = 0.0

    def beat(self, rate, amp=50, mid=10):
        def go():
            self.rate = rate
            self.amp.to(amp, 16)
            self.mid.to(mid, 14)
        return go

    def lean(self, p, w=13, z=.85):
        return lambda: self.pitch.to(p, w, z)

    def fold(self):
        """Recolhe as asas e ajeita as penas."""
        self.rate = 0.0
        self.ext.to(0, 17, .95)
        self.mid.to(26, 14)
        self.amp.to(0, 20)
        self.at(.42, lambda: self.ext.to(.16, 40))
        self.at(.52, lambda: self.ext.to(0, 24))

    # ---- bicar: recua, dispara, bate e volta --------------------------------
    def peck(self, pose=PECK_POSE, back=.20, first=True, hold=.035, name="bate"):
        p, h, dx, dy = pose
        self.pitch.to(-7 if first else 6, 19, .8)
        self.dx.to(-3, 18, .8)
        self.dy.to(-1 if first else 1, 18, .8)
        self.head.to(-34 if first else -14, 24, .85)
        yield from self.stand(back)
        a = (self.dx.x, self.dy.x, self.pitch.x, self.head.x)
        n = round(.058 * FS)                       # 58 ms acelerando até a caixa
        for i in range(1, n + 1):
            u = (i / n) ** 2.1
            self.dx.x, self.dy.x, self.pitch.x = mix(a[0], dx, u), mix(a[1], dy, u), mix(a[2], p, u)
            self.head.x = self.head.target = mix(a[3], h, u)
            self.head.v = 0.0
            r = self.rest()
            yield self.tick((r[0] + self.dx.x * self.side(), r[1] + self.dy.x), True)
        self.mark(name)
        r = self.rest()
        for _ in range(round(hold * FS)):
            self.head.v = 0.0
            yield self.tick((r[0] + self.dx.x * self.side(), r[1] + self.dy.x), True)
        self.dx.v, self.dy.v, self.pitch.v, self.head.v = -60.0, -30.0, -190.0, -420.0   # o tranco
