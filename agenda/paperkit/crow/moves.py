"""As reações do corvo. Cada uma é um gerador que anda um passo de 1/120 s por vez, a partir da
pose em que ele estiver: a mesma reação serve para uma animação gravada e para o corvo vivo.

Cada reação tem quatro versões, e quem escolhe é o cérebro (mind.py):
    mouse chegando devagar   back_hop   recua aos pulinhos      sneak_back  sai de fininho
                             moonwalk   desliza de ré           waddle      vai embora rebolando
    mouse de repente         startle    salta batendo as asas   play_dead   finge de morto
                             dizzy      roda e fica tonto       bluff       se arma todo e murcha
    mouse parado por perto   curious    chega perto e estala    pounce      arma o bote, como um gato
                             doze       cochila em pé           peekaboo    esconde-esconde
    mouse rodeando           sulk       vira as costas          tantrum     bate o pé e ignora
                             lecture    anda e passa sermão     tug         puxa o papel e cai sentado
    tarefa concluída         celebrate  dança e agradece        victory     dá um looping no ar
                             flips      mortais e "tã-dã"       groove      dança no ritmo e dá tchau
Fora dessa conta: attack, quando o ponteiro já o espantou vezes demais: vai para cima dele.

`c.about` e `c.pick` são a variação natural: com `c.rnd` nulo, tudo sai sempre igual.
"""
from __future__ import annotations

import math

from .motion import BEAK, DT, FS, HIP, NECK, Spring, mix, rot, smooth, spline


def face(side):
    return 0 if side > 0 else 180


def turn_to_mouse(c):
    """Vira para o ponteiro, se ele estiver atrás."""
    m = c.mouse() if c.mouse else None
    if m and (m[0] - c.foot[0]) * c.side() < -15:
        yield from c.hop(tuple(c.foot), face(-c.side()), 9, prep=.06)


# ---- 1. o mouse chega devagar ------------------------------------------------
def wary(c):
    """Desconfia: encolhe e não tira o olho."""
    c.follow = 1
    c.pitch.to(-6, 24, .8)
    c.dx.to(-4, 22, .8)
    c.dy.to(3, 24, .8)
    c.at(.10, c.wag(260))
    yield from c.stand(c.about(.36, .3))


def back_hop(c, i=0, room=1e9):
    """Pulinho para trás, sem virar as costas."""
    side = c.side()
    c.follow = 1
    i %= 3
    step = min(room, c.about((30, 24, 20)[i], .15))
    yield from c.hop((c.foot[0] - side * step, c.foot[1]), face(side), c.about((11, 9, 13)[i], .2), deep=6.5, lean=-5,
                     prep=.09, wing=(.22, .28, .50)[i], end=-5)
    c.at(.08, c.wag(240))
    yield from c.stand(c.about((.30, .20, .34)[i]))


def sneak_back(c, i=0, room=1e9):
    """Sai de fininho: passinhos miúdos para trás, olhando para o alto, como quem não quer nada."""
    side = c.side()
    n = c.pick(5, 4, 6)
    step = min(room, 40) / n
    c.follow = 0
    if i == 0:                                       # "eu? não estava fazendo nada"
        c.look(-24, .7, -1.5, True)()
        c.neck.to(-3)
        c.at(.16, c.wink)
        yield from c.stand(.34)
    c.look(-27, -.9 * side, -1.6, True)()
    c.beak.to(5, 40)                                 # assobiando
    c.ext.to(.10, 20)
    for k in range(n):
        c.at(0, lambda k=k: c.head.to(-27 + (5 if k % 2 else -5), 40))
        yield from c.hop((c.foot[0] - side * step, c.foot[1]), face(side), 2.6, 1500, deep=2.2, lean=-3, prep=.035,
                         wing=.08, end=-3)
        yield from c.stand(.035)
    c.beak.to(0)
    c.neck.to(0)
    c.look(-8, 1.6 * side, .4, True)()               # confere de canto de olho
    c.lid.to(.62, 30)
    yield from c.stand(.40)
    c.lid.to(1, 24)
    c.look(-14, 1, 0, False)()
    c.follow = 1
    yield from c.stand(.12)


def moonwalk(c, i=0, room=1e9):
    """Desliza de ré, olhando para você, como se estivesse andando para a frente."""
    side = c.side()
    dist = min(room, c.about((36, 32, 28)[i % 3], .12))
    c.follow = 0
    if i == 0:                                        # faz pose
        c.look(-4, side * 1.2, .2, True)()
        c.lid.to(.58, 20)
        c.pitch.to(-7, 18, .7)
        c.ext.to(.18, 24)
        yield from c.stand(.34)
    c.look(-12, 1.3, .1, False)()
    c.lid.to(.62, 24)
    c.ext.to(.14, 24)
    c.neck.to(4)
    c.dx.to(3, 18, .8)

    def beat(k):                                      # a cabeça marca o ritmo
        c.head.to(-20 if k % 2 else 0, 34)
    yield from c.walk(-dist, c.pick(6, 5, 7), .125, lift=.5, sway=2.4, lean=7, beat=beat)
    c.dx.to(0, 18, .8)
    c.neck.to(0)
    if i % 3 == 1:                                    # giradinha na ponta dos pés
        c.dy.to(-3, 24, .8)
        c.pitch.to(-5, 20, .7)
        yield from c.twirl(side, .46)
        c.dy.to(0, 20, .6)
    c.pitch.to(-8, 20, .55)
    c.look(-6, side * 1.3, 0, True)()
    c.at(.18, c.wink)
    yield from c.stand(c.about(.36))
    c.look(-14, 1, 0, False)()
    c.pitch.to(0, 16, .7)
    c.ext.to(0, 20)
    c.lid.to(1, 20)
    c.follow = 1
    yield from c.stand(.12)


def waddle(c, i=0, room=1e9):
    """Dá meia-volta e vai embora rebolando, espiando por cima do ombro. Cada vez com mais pressa."""
    side = c.side()
    c.follow = 0
    if i == 0:                                        # "bom… já vou indo"
        c.look(-6, side * .5, 0, True)()
        c.at(.12, c.wink)
        yield from c.stand(.40)
    c.look(-16, 1, 0, False)()
    yield from c.hop(tuple(c.foot), face(-side), 8, prep=.06)
    c.look(-20, 1, -.4, False)()
    c.ext.to(.10, 20)
    pace = (.16, .125, .095)[i % 3]
    yield from c.walk(min(room, c.about(42, .1)), (4, 5, 6)[i % 3], pace, lift=4.2, sway=9, lean=-3,
                      beat=lambda k: c.wag(330 if k % 2 else -330)())
    c.ext.to(0, 20)
    c.look(4, side * 1.7, .3, True)()                 # ainda está aí?
    c.pitch.to(-3, 18, .7)
    yield from c.stand(c.about((.42, .30, .22)[i % 3]))
    c.look(-14, 1, 0, False)()
    yield from c.hop(tuple(c.foot), face(side), 8, prep=.05)
    c.follow = 1
    yield from c.stand(.10)


def step_ahead(c, step=36, high=12):
    side = c.side()
    yield from c.hop((c.foot[0] + side * step, c.foot[1]), face(side), high, deep=6, lean=9, prep=.09, wing=.25)
    yield from c.stand(.12)


# ---- 2. o mouse vem de repente -----------------------------------------------
def startle(c, room=1e9):
    """Salta batendo asas e pernas, cai duro, se arrepia e reclama."""
    side = c.side()
    x, y = c.foot
    back = min(66, room) / 66
    c.follow = 1
    c.wide.to(1, 90)
    c.pitch.to(-13, 34, .8)
    c.at(0, c.wings_up)
    c.ext.to(1, 55)
    yield from c.crouch(6, -6, .06, 0)
    c.beat(8, 54, 14)()
    v = (-side * 150 * back, -350)
    b = yield from c.push(v, .05, (-3, -20))
    c.kick = 1.0
    yield from c.fly(b, v, [(.16, x - side * 24 * back, y - 66), (.33, x - side * 40 * back, y - 80),
                            (.50, x - side * 54 * back, y - 60), (.70, 0, 0)],
                     (x - side * 66 * back, y), (-side * 50, 210), face(side), None,
                     [(.05, c.lean(-17, 18)), (.40, c.beat(6.5, 46, 18)), (.44, c.lean(-8, 14)),
                      (.52, lambda: (setattr(c, "kick", 0.0), c.leg.to(0, 30)))])
    c.rate = 0.0
    c.amp.to(0, 24)
    c.ext.to(.22, 22)
    c.mid.to(24, 16)
    c.pitch.to(-9, 20, .4)
    c.dx.to(-3, 18, .7)
    c.at(.32, c.wink)
    c.at(.50, c.wink)
    yield from c.stand(.72)
    c.wide.to(0, 26)
    c.ext.to(0, 22)
    c.ruffle()
    c.pitch.to(0, 18, .6)
    c.dx.to(0, 18, .7)
    yield from c.stand(.62)
    c.pitch.to(9, 20, .6)
    c.neck.to(4)
    c.dx.to(3, 20, .7)
    c.lid.to(.62)
    c.at(.10, c.caw)
    c.at(.36, c.caw)
    yield from c.stand(.70)
    c.pitch.to(0, 16, .7)
    c.neck.to(0)
    c.dx.to(0, 16, .8)
    c.lid.to(1, 14)
    yield from c.stand(.25)


LYING = 34.0          # do chão ao quadril, deitado de costas
DEAD = -163.0         # o giro do corpo deitado de costas


def get_up(c, step=0.0):
    """De costas no chão para de pé, num pulo que termina a volta (`step`: quanto anda no ar)."""
    side = c.side()
    x1, land = c.H
    y = land + LYING
    g = 1500
    c.lying = False
    c.wide.to(0, 60)
    c.lid.to(1, 40)
    c.beak.to(0, 40)
    c.leg.to(1, 40)
    for i in range(1, round(.13 * FS) + 1):           # encolhe as pernas e junta o corpo
        u = i / (.13 * FS)
        c.spin = DEAD + 13 * smooth(u)
        c.pitch.step()
        yield c.tick((x1, land + 1.5 * math.sin(math.pi * u)), False)
    up = 46.0
    v = math.sqrt(2 * g * up)
    rest = y - 17.5
    dur = (v + math.sqrt(v * v + 2 * g * (rest - land))) / g
    n = round(dur * FS)
    s0 = c.spin
    c.leg.to(.5, 40)
    c.head.to(-14)
    c.shadow.to(.3)
    c.rate = 7
    for i in range(1, n + 1):
        t, u = i * dur / n, i / n
        c.spin = mix(s0, -360, smooth(u * 1.08))
        if u > .35:                                   # as asas só abrem fora do chão
            c.ext.to(1, 45)
            c.mid.to(24, 30)
            c.amp.to(46, 30)
        if u > .6:
            c.leg.to(0, 40)
        c.pitch.step()
        yield c.tick((x1 + step * u, land - v * t + g * t * t / 2), False)
    c.spin = 0.0
    c.foot = [x1 + step + 3 * side, y]
    c.touch_down((0, 260))


def play_dead(c, room=1e9):
    """Finge de morto: pula, gira no ar, cai de costas com as pernas para cima, espia… e levanta."""
    side = c.side()
    x, y = c.foot
    back = min(48, room)
    c.follow = 0
    c.wide.to(1, 90)
    c.look(-14, 1.2, 0, False)()
    yield from c.crouch(5, -8, .07, 0)
    # 1. o salto: balística pura, com o giro dado pelo impulso
    g, up = 1500, min(40.0, c.head_room() + 14)
    v = math.sqrt(2 * g * up)
    c.ext.to(.55, 40)
    c.mid.to(30, 30)
    yield from c.push((-side * 60, -v), .05, (-2, -12))
    a = c.H
    land = y - LYING
    dur = (v + math.sqrt(v * v + 2 * g * (land - a[1]))) / g
    n = round(dur * FS)
    c.leg.to(0, 40)
    c.shadow.to(.3)
    x1 = x - side * back
    for i in range(1, n + 1):
        t, u = i * dur / n, i / n
        c.spin = DEAD * (u + .10 * math.sin(math.pi * u))
        c.pitch.to(0, 26, .9)
        c.pitch.step()
        if u > .55:
            c.ext.to(.10, 30)
            c.head.to(18, 40)
        yield c.tick((mix(a[0], x1, u), a[1] - v * t + g * t * t / 2), False)
    # 2. bate no chão, quica uma vez e fica duro
    c.lying = True
    c.shadow.to(1)
    c.wide.to(0, 80)
    c.lid.to(.07, 90)
    c.at(.02, lambda: c.beak.to(11, 60))
    for hop_up, turn in ((6.0, 9), (1.4, -4)):
        vv = math.sqrt(2 * g * hop_up)
        m = max(2, round(2 * vv / g * FS))
        for i in range(1, m + 1):
            t, u = i / FS, i / m
            c.spin = DEAD + turn * math.sin(math.pi * u)
            c.pitch.step()
            yield c.tick((x1, land - max(0.0, vv * t - g * t * t / 2)), False)
    c.spin = DEAD

    def lie(dur, sway=0.0):
        for i in range(round(dur * FS)):
            u = i / (dur * FS)
            c.spin = DEAD + sway * math.sin(2 * math.pi * u) * (1 - u)
            c.pitch.step()
            yield c.tick((x1, land), False)

    c.at(.30, lambda: setattr(c, "kick", .8))         # a perninha treme
    c.at(.52, lambda: setattr(c, "kick", 0.0))
    yield from lie(c.about(1.05, .15), 2)
    # 3. abre um olho… fecha depressa… e confere de novo
    c.px.to(1.6)
    c.py.to(-1.2)
    c.lid.to(.55, 30)
    yield from lie(c.about(.42))
    c.lid.to(.07, 80)
    yield from lie(c.about(.50))
    c.beak.to(0, 40)
    c.lid.to(.80, 30)
    c.px.to(-1.4)
    yield from lie(.28)
    c.px.to(1.6)
    yield from lie(.26)
    # 4. levanta num pulo e disfarça
    yield from get_up(c)
    c.fold()
    yield from c.stand(.30)
    c.ruffle()                                        # sacode a poeira e disfarça
    yield from c.stand(.62)
    c.follow = 1
    yield from c.stand(.20)


def dizzy(c, room=1e9):
    """O susto o faz rodar como um pião; quando para, o mundo continua girando."""
    side = c.side()
    c.follow = 0
    c.wide.to(1, 90)
    c.beat(8, 30, 30)()
    yield from c.hop((c.foot[0] - side * min(16, room * .5), c.foot[1]), c.yaw + side * 720, 40, 1500, deep=8, lean=-6,
                     prep=.05, wing=.9)
    c.yaw %= 360
    c.rate = 0.0
    c.amp.to(0, 24)
    c.ext.to(.45, 24)
    c.mid.to(8, 20)
    c.pitch.to(-11, 20, .8)
    yield from c.twirl(2 * side, .95)                 # ainda embalado, já no chão
    c.wide.to(.35, 20)
    c.lid.to(.72, 20)
    c.ext.to(.24, 14)
    c.mid.to(-6, 14)
    c.look(0, 0, 0, True)()
    n = round(c.about(1.75, .12) * FS)
    x0, step, drift = c.foot[0], min(5, room * .3), 0.0
    for i in range(n):                                # cambaleia, com os olhos em roda
        t, u = i / FS, i / n
        k = 1 - .75 * u
        a = 2 * math.pi * t
        c.px.to(2.0 * k * math.cos(a * 2.2))
        c.py.to(1.8 * k * math.sin(a * 2.2))
        c.head.to(66 * k * math.sin(a * 1.05 + .5))
        c.pitch.to(15 * k * math.sin(a * 1.05), 12, .7)
        c.dx.to(9 * k * math.sin(a * 1.05), 12, .7)
        c.dy.to(2 + 2.5 * abs(math.sin(a * 1.05)) * k, 14, .7)
        drift = -side * step * math.sin(a * .52) * smooth(u * 5) * k
        c.foot[0] = x0 + drift
        c.feet[1].to(-3.5 * k * max(0, math.sin(a * 1.05)))      # um pé de cada vez sai do chão
        c.feet[3].to(-3.5 * k * max(0, -math.sin(a * 1.05)))
        yield from c.stand(DT)
    for q in (c.feet[1], c.feet[3], c.pitch, c.dx, c.dy):
        q.to(0)
    c.lid.to(.07, 40)                                 # fecha os olhos e sacode a cabeça
    for k, h in enumerate((52, -52, 46, -36, 0)):
        c.at(.12 + .085 * k, c.look(h, w=44))
    yield from c.stand(.62)
    c.wide.to(0, 30)
    c.lid.to(1, 40)
    c.look(-14, 1, 0, False)()
    c.ext.to(0, 20)
    c.at(.20, c.wink)
    c.at(.40, c.wink)
    yield from c.stand(.56)
    c.follow = 1
    yield from c.stand(.20)


def bluff(c, room=1e9):
    """Vira de frente, abre as asas e tenta parecer enorme. Dura pouco."""
    side = c.side()
    c.follow = 0
    c.wide.to(1, 90)
    c.at(0, c.wings_up)
    yield from c.hop((c.foot[0] - side * min(10, room), c.foot[1]), 80.0 if side > 0 else 100.0, 15, 1800, deep=7, lean=-4,
                     prep=.05, wing=1.0)
    c.ext.to(1, 34)
    c.mid.to(44, 26)
    c.amp.to(5, 20)
    c.rate = 11                                       # as pontas tremem
    c.wide.to(.55, 30)
    c.look(0, side * 1.2, .2, True)()
    c.dy.to(-4, 20, .5)
    c.pitch.to(-13, 20, .6)
    yield from c.stand(.30)
    for k in range(c.pick(2, 2, 3)):                  # "BU!"
        c.at(0, c.caw)
        c.dy.v = 190.0
        c.mid.x, c.mid.v = c.mid.x, -260.0
        c.head.v += 160 * (1 if k % 2 else -1)
        yield from c.stand(.34)
    yield from c.stand(c.about(.30))
    c.wide.to(0, 20)                                  # …não funcionou
    c.at(.02, c.wink)
    c.at(.26, c.wink)
    yield from c.stand(.46)
    c.rate = 0.0
    c.amp.to(0, 14)
    c.mid.to(-18, 9, 1)                               # murcha, asa por asa
    c.dy.to(9, 9, .9)
    c.pitch.to(-10, 10, .9)
    c.lid.to(.66, 12)
    yield from c.stand(.52)
    c.ext.to(0, 13, 1)
    c.at(.22, c.lean(4, 12, .9))
    for k, x in enumerate((1.7, -1.7, .4)):           # alguém viu?
        c.at(.10 + .24 * k, c.look(12 if k % 2 else -12, x, .5, True, 26))
    yield from c.stand(.86)
    c.look(-12, 1, 0, False)()
    c.face_side()
    c.lid.to(1, 16)
    c.pitch.to(0, 16, .7)
    c.dy.to(0, 18, .6)
    yield from c.stand(.40)
    c.ruffle()
    c.follow = 1
    yield from c.stand(.70)


# ---- 3. o mouse fica parado por perto ------------------------------------------
def _reach(c, wanted, keep=92):
    """Quanto dá para avançar sem alcançar o ponteiro."""
    m = c.mouse() if c.mouse else None
    return wanted if not m else min(wanted, (m[0] - c.foot[0]) * c.side() - keep)


def curious(c, room=1e9):
    """Entorta a cabeça, chega mais perto, estala o bico e volta."""
    yield from turn_to_mouse(c)
    c.follow = 1
    side = c.side()
    yield from c.stand(.30)
    c.follow = 0
    a = c.about(52, .15)
    c.at(0, c.look(a, side * 1.3, .6, True, 30))
    c.at(.55, c.look(6 - a, side * 1.3, .6, True, 30))
    c.at(.92, c.wink)
    yield from c.stand(1.12)
    c.follow = 1
    c.look(front=False)()
    c.head.to(-6)
    yield from c.stand(.16)
    step = min(_reach(c, 17), room)                   # para antes de alcançar o ponteiro
    if step > 4:
        yield from c.hop((c.foot[0] + side * step, c.foot[1]), face(side), 7, deep=5, lean=10, prep=.10, wing=.12,
                         end=12)
    else:
        step = 0
    c.neck.to(6, 14)
    c.pitch.to(15, 12, .9)
    c.dx.to(6, 12, .9)
    c.dy.to(4, 12, .9)
    yield from c.stand(.55)
    for k in range(c.pick(2, 2, 3)):                  # clac, clac: avisa, mas não encosta
        c.at(.17 * k, lambda: (c.beak.to(15, 95), c.neck.to(9, 60)))
        c.at(.17 * k + .07, lambda: (c.beak.to(0, 95), c.neck.to(4, 50)))
    yield from c.stand(.44)
    c.neck.to(0, 40)
    yield from c.hop((c.foot[0] - side * max(step, 10), c.foot[1]), face(side), 10, deep=5, lean=-6, prep=.06, wing=.35,
                     end=-4)
    c.at(.06, c.wag(280))
    yield from c.stand(.42)
    c.pitch.to(0, 14, .8)


def pounce(c, room=1e9):
    """Arma o bote como um gato: abaixa, balança a cauda, salta curto e bica o chão, orgulhoso."""
    yield from turn_to_mouse(c)
    side = c.side()
    c.follow = 1
    c.pitch.to(17, 13, .95)                           # rente ao chão, sem tirar o olho
    c.dy.to(8, 13, .95)
    c.dx.to(-2, 13, .95)
    c.neck.to(5, 14)
    c.lid.to(.72, 16)
    yield from c.stand(.50)
    for k in range(c.pick(4, 3, 5)):                  # balança a traseira
        c.at(.15 * k, c.wag(420 if k % 2 else -420))
        c.at(.15 * k, lambda k=k: c.dx.to(-3.6 if k % 2 else -.6, 30, .8))
    yield from c.stand(.72)
    c.lid.to(1, 40)
    c.wide.to(.7, 50)
    step = max(0, min(_reach(c, 30, 100), room))
    c.follow = 0
    yield from c.hop((c.foot[0] + side * step, c.foot[1]), face(side), 17, 1750, deep=10, lean=17, prep=.07, wing=.62,
                     end=10)
    c.wide.to(0, 30)
    c.neck.to(0)
    for k in range(c.pick(2, 1, 3)):                  # toc, toc: pegou… o papel
        yield from c.peck((30, 23, 5, 4), .16 if k == 0 else .11, k == 0, .03, "papel")
        c.pitch.to(12, 20, .6)
        c.dx.to(2, 20, .6)
        c.dy.to(2, 20, .6)
        c.head.to(4, 30, .6)
        yield from c.stand(.09)
    c.pitch.to(-8, 17, .55)                           # peito estufado: "viu?"
    c.dx.to(0, 17, .6)
    c.dy.to(-1, 18, .6)
    c.look(-20, 1, -.4)()
    c.at(.26, c.look(-8, side * .8, 0, True))
    c.at(.60, c.wink)
    yield from c.stand(.86)
    c.look(-12, 1, 0, False)()
    c.pitch.to(0, 16, .7)
    c.dy.to(0, 18, .7)
    yield from c.hop((c.foot[0] - side * max(step, 8), c.foot[1]), face(side), 10, deep=5, lean=-6, prep=.07, wing=.30,
                     end=-3)
    c.follow = 1
    yield from c.stand(.35)


def doze(c, room=1e9):
    """Nada acontece… boceja, cochila em pé, quase cai do poleiro e finge que não foi nada."""
    yield from turn_to_mouse(c)
    side = c.side()
    c.follow = 1
    c.lid.to(.72, 8)
    yield from c.stand(.50)
    c.follow = 0
    c.pitch.to(-9, 8, .9)                             # bocejo
    c.head.to(-34, 9)
    c.lid.to(.16, 9)
    c.beak.to(21, 11)
    c.ext.to(.14, 9)
    yield from c.stand(.74)
    c.beak.to(0, 26)
    c.ext.to(0, 14)
    c.pitch.to(0, 9, .9)
    c.look(-10, 1, .5)()
    c.lid.to(.50, 10)
    yield from c.stand(.42)
    for k in range(c.pick(2, 1)):                     # pesca: a cabeça cai, ele levanta
        c.lid.to(.07, 9)
        c.head.to(14 + 5 * k, 6)
        c.pitch.to(5, 6, .9)
        c.dy.to(3, 6, .9)
        yield from c.stand(.78)
        c.lid.to(.60, 40)
        c.head.to(-14, 34)
        c.pitch.to(0, 16, .7)
        c.dy.to(0, 16, .7)
        yield from c.stand(.34)
    c.lid.to(.07, 9)                                  # agora foi
    c.head.to(22, 5)
    c.dy.to(7, 6, .9)
    n = round(c.about(2.1, .15) * FS)
    for i in range(n):                                # ressona, e vai tombando para a frente
        t, u = i / FS, i / n
        c.ext.to(.05 + .05 * math.sin(2 * math.pi * t / 1.1), 20)
        c.pitch.to(6 + 3 * math.sin(2 * math.pi * t / 1.1) + 20 * smooth((u - .45) / .55), 10, .9)
        c.dx.to(11 * smooth((u - .5) / .5), 10, .9)
        yield from c.stand(DT)
    c.wide.to(1, 90)                                  # opa!
    c.lid.to(1, 80)
    c.beat(9, 44, 30)()
    c.head.to(-24, 60)
    yield from c.hop(tuple(c.foot), face(side), 15, 1800, deep=6, lean=-9, prep=.03, wing=.95, end=-6)
    c.rate = 0.0
    c.amp.to(0, 24)
    yield from c.stand(.24)
    c.look(-10, side * 1.7, 0, True)()                # ninguém viu, né?
    c.at(.26, c.look(8, -side * 1.7, 0, True))
    c.at(.52, c.look(-6, side * .4, 0, True))
    c.at(.62, c.wink)
    c.wide.to(.3, 20)
    yield from c.stand(.84)
    c.wide.to(0, 24)
    c.look(-24, 1, -.8, False)()                      # assobia, olhando para o alto
    c.beak.to(5, 40)
    c.pitch.to(-5, 16, .7)
    yield from c.stand(.50)
    c.beak.to(0)
    c.pitch.to(0, 16, .7)
    c.follow = 1
    yield from c.stand(.30)


def peekaboo(c, room=1e9):
    """Esconde-esconde: some atrás da asa… e "achou!"."""
    yield from turn_to_mouse(c)
    side = c.side()
    c.follow = 0
    c.look(-8, side * .8, 0, True)()
    c.at(.16, c.wink)
    yield from c.stand(.42)
    rounds = c.pick(3, 2)
    for k in range(rounds):
        c.look(40, 1, .6, False)()                    # agacha, cabeça embaixo da asa
        c.head.to(58, 20)
        c.neck.to(-9, 18)
        c.lid.to(.07, 24)
        c.dy.to(10, 16, .85)
        c.pitch.to(9, 14, .9)                         # a cauda não afunda no papel
        c.ext.to(.46, 16)
        c.mid.to(-6, 14)
        yield from c.stand((.52, .40, .95)[k] if rounds == 3 else (.5, .95)[k])
        if k == rounds - 1:                           # na última, espia antes
            c.lid.to(.55, 30)
            c.head.to(40, 16)
            yield from c.stand(.30)
            c.head.to(58, 24)
            c.lid.to(.07, 40)
            yield from c.stand(.32)
        c.lid.to(1, 90)                               # achou!
        c.wide.to(.85, 90)
        c.neck.to(0, 40)
        c.face_you()
        c.look(0, side * .6, 0, True)()
        c.dy.to(-3, 26, .42)
        c.pitch.to(-12, 22, .6)
        c.ext.to(1, 40)
        c.mid.to(40, 34)
        c.at(.08, c.caw)
        yield from c.stand(.50)
        c.wide.to(0, 30)
        c.face_side()
    c.ext.to(0, 20)
    c.mid.to(20)
    c.dy.to(0, 18, .5)
    c.pitch.to(0, 16, .6)
    for k in range(2):                                # ri, sacudindo
        c.dy.v = 90.0
        c.at(.0, c.caw)
        yield from c.stand(.24)
    c.look(-14, 1, 0, False)()
    c.follow = 1
    yield from c.stand(.36)


# ---- 4. o mouse fica rodeando ---------------------------------------------------
def sulk(c, room=1e9):
    """Faz que não, vira as costas, nariz empinado, e espia para ver se você ainda está aí."""
    yield from turn_to_mouse(c)
    side = c.side()
    c.follow = 1
    c.lid.to(.5, 16)
    yield from c.stand(.45)
    c.follow = 0
    c.at(0, c.look(0, side * .6, .5, True))
    for k, h in enumerate((58, -58, 54, -44, 0)):     # "não, não, não"
        c.at(.30 + .14 * k, c.look(h, w=30))
    yield from c.stand(1.22)
    c.look(-20, 1, -.6, False)()
    yield from c.hop(tuple(c.foot), face(-side), 12)
    c.lid.to(.42)
    c.head.to(-30, 30)
    c.pitch.to(-6, 16, .7)
    c.at(.16, c.wag(420))
    c.at(.42, c.wag(420))
    yield from c.stand(c.about(.95))
    away = lambda: (c.look(-30, 1, -.6, False)(), c.lid.to(.42, 50))  # noqa: E731
    c.at(0, c.look(4, side * 1.7, .3, True))          # espia… e disfarça
    c.at(0, lambda: c.lid.to(.85, 40))
    c.at(.34, away)
    yield from c.stand(c.about(.86, .2))
    c.at(0, c.look(4, side * 1.7, .3, True))
    c.at(0, lambda: c.lid.to(1, 40))
    c.at(.44, c.wink)
    c.at(.72, away)
    yield from c.stand(1.05)
    c.at(0, c.caw)                                    # "hunf"
    c.at(.05, lambda: setattr(c.dy, "v", 130))
    yield from c.stand(.50)
    c.lid.to(1, 12)
    c.pitch.to(0, 16, .7)
    yield from c.hop(tuple(c.foot), face(side), 10)
    c.head.to(-10)
    yield from c.stand(.3)


def stomp(c, high=5.0, dur=.13):
    """Bate o pé: um pulinho seco, no lugar, que cai com força."""
    yield from c.hop(tuple(c.foot), c.yaw, high, 2600, deep=3, lean=4, prep=.04, wing=.16, end=3)
    c.dy.v = 210.0
    c.at(.0, c.wag(-260))
    yield from c.stand(dur)


def tantrum(c, room=1e9):
    """Bate o pé, xinga, senta e fecha os olhos: você não existe."""
    yield from turn_to_mouse(c)
    side = c.side()
    c.follow = 1
    c.lid.to(.55, 18)
    c.pitch.to(6, 18, .7)
    yield from c.stand(.35)
    for k in range(c.pick(4, 3, 5)):                  # toc, toc, toc, toc
        yield from stomp(c, 5.0 + k * .8, .10)
    c.pitch.to(13, 20, .55)                           # inclina e xinga
    c.neck.to(6)
    c.dx.to(4, 20, .7)
    c.ext.to(.30, 24)
    c.at(.06, c.caw)
    c.at(.28, c.caw)
    c.at(.50, c.caw)
    yield from c.stand(.78)
    c.follow = 0
    c.neck.to(0)
    c.dx.to(0, 14, .8)
    c.ext.to(0, 18)
    c.pitch.to(-9, 12, .8)                            # senta e empina o bico
    c.dy.to(11, 12, .75)
    c.look(-30, 1, -.5, False)()
    c.lid.to(.07, 14)
    c.at(.40, c.wag(260))
    yield from c.stand(c.about(1.30))
    c.lid.to(.45, 22)                                 # um olho só para conferir
    c.px.to(1.6)
    c.head.to(-16, 26)
    yield from c.stand(.40)
    c.lid.to(.07, 40)
    c.head.to(-34, 34)
    c.at(.10, c.wag(320))
    yield from c.stand(c.about(.95))
    c.lid.to(1, 14)
    c.pitch.to(0, 15, .6)
    c.dy.to(0, 17, .5)
    c.head.to(-12, 30)
    yield from c.stand(.32)
    c.ruffle()
    yield from c.stand(.50)


def lecture(c, room=1e9):
    """Passa sermão: anda de um lado para o outro resmungando e para para apontar a asa."""
    yield from turn_to_mouse(c)
    side = c.side()
    dist = max(0, min(26, _reach(c, 26, 112), room))
    c.follow = 0
    c.lid.to(.58, 18)
    c.look(-6, side * 1.2, .3, True)()
    yield from c.stand(.44)

    def grumble(k):
        if k % 2:
            c.caw()
    for way in (1, -1):
        c.look(-4, 1, .8, False)()
        c.lid.to(.55)
        yield from c.walk(dist, 4, .15, lift=3.6, sway=4, lean=9, beat=grumble)
        c.pitch.to(4, 18, .7)
        if way > 0:
            yield from c.stand(.10)
            yield from c.hop(tuple(c.foot), face(-side), 8, prep=.05)
    yield from c.hop(tuple(c.foot), face(side), 8, prep=.05)
    c.face_you()                                      # "e tem mais uma coisa:"
    c.look(0, side * 1.0, .2, True)()
    c.lid.to(.60)
    c.pitch.to(-13, 18, .7)                           # peito para cima: as asas aparecem inteiras
    c.ext.to(.80, 20)
    c.mid.to(8, 20)
    yield from c.stand(.30)
    for k in range(c.pick(3, 4)):                     # tá! tá! tá!
        c.mid.to(52, 40)
        c.dy.v = 120.0
        c.head.to(16 if k % 2 else -16, 40)
        c.at(.03, c.caw)
        yield from c.stand(.15)
        c.mid.to(14, 34)
        yield from c.stand(.13)
    c.ext.to(0, 18)
    c.mid.to(20)
    c.head.to(0, 30)
    yield from c.stand(.24)
    c.face_side()
    c.look(-30, 1, -.6, False)()                      # "hunf"
    c.pitch.to(-8, 18, .6)
    c.at(.16, c.wag(380))
    yield from c.stand(c.about(.62))
    c.pitch.to(0, 16, .7)
    c.lid.to(1, 16)
    c.head.to(-12, 26)
    yield from c.stand(.30)


def tug(c, room=1e9):
    """Desconta no papel: agarra com o bico, puxa, puxa… escapa, e ele cai sentado."""
    yield from turn_to_mouse(c)
    side = c.side()
    c.follow = 1
    c.lid.to(.5, 18)
    yield from c.stand(.40)
    c.follow = 0
    yield from c.peck((30, 23, 5, 4), .20, True, .05, "papel")
    c.head.v = c.pitch.v = c.dx.v = c.dy.v = 0.0      # não solta
    c.lid.to(.34, 30)
    c.ext.to(.22, 24)
    for k in range(c.pick(3, 4)):
        c.pitch.to(24 - 1.5 * k, 26, .55)             # puxa com o corpo todo, cada vez mais
        c.dx.to(-1 - 2 * k, 26, .55)
        c.dy.to(7 + k, 26, .6)
        c.head.to(33 + 2 * k, 30)
        c.ext.to(.30 + .10 * k, 30)
        c.mid.to(42, 30)
        c.at(0, c.wag(-420))
        yield from c.stand(.17)
        c.pitch.to(29, 18, .8)
        c.dx.to(4, 18, .8)
        c.dy.to(4, 18, .8)
        c.head.to(24, 24)
        c.mid.to(18, 24)
        yield from c.stand(.17)
    c.lid.to(.12, 30)                                 # a última, com tudo
    c.pitch.to(17, 22, .7)
    c.dx.to(-8, 22, .7)
    c.dy.to(10, 22, .7)
    c.head.to(40, 26)
    yield from c.stand(.40)
    c.wide.to(1, 90)                                  # escapou!
    c.lid.to(1, 90)
    c.beat(9, 40, 30)()
    c.head.to(-30, 60)
    yield from c.hop((c.foot[0] - side * min(24, room), c.foot[1]), face(side), 15, 1700, deep=9, lean=-12, prep=.02,
                     wing=.9, end=-9)
    c.rate = 0.0
    c.amp.to(0, 24)
    c.pitch.to(-9, 20, .6)                            # sentado, sem entender
    c.dy.to(12, 22, .5)
    c.ext.to(.20, 16)
    c.mid.to(-8, 14)
    c.look(-4, side * .3, 0, True)()
    c.at(.34, c.wink)
    c.at(.62, c.wink)
    yield from c.stand(1.00)
    c.wide.to(0, 24)
    c.look(-2, 1.4, 1.2, False)()                     # encara o papel, ofendido
    c.lid.to(.5, 20)
    c.at(.22, c.caw)
    yield from c.stand(.56)
    c.pitch.to(0, 15, .6)
    c.dy.to(0, 17, .5)
    c.ext.to(0, 20)
    c.mid.to(20)
    c.lid.to(1, 18)
    c.head.to(-14, 30)
    yield from c.stand(.30)
    c.ruffle()
    yield from c.stand(.66)


# ---- 5. a tarefa foi concluída -----------------------------------------------------
def celebrate(c):
    """Pula de um lado para o outro, dá uma pirueta, canta e agradece."""
    side = c.side()
    c.follow = 0
    c.wide.to(1)
    c.look(-10, 0, 0, True)()
    c.pitch.to(-6, 20, .6)
    yield from c.stand(.42)
    c.look(-18, 1, -.5, False)()
    f = side
    for _ in range(3):
        f = -f
        c.beat(6.5, 26, 34)()
        c.at(.12, c.caw)
        yield from c.hop((c.foot[0] + f * 13, c.foot[1]), face(f), 19, 1750, deep=8, lean=6, prep=.08, wing=.95)
        c.rate = 0.0
        c.amp.to(0, 30)
        yield from c.stand(.07)
    x = c.foot[0] + (side * 13 if f == -side else 0)
    y0 = c.yaw                                        # pirueta de volta inteira
    c.beat(7, 30, 40)()
    yield from c.hop((x, c.foot[1]), 360 if y0 == 0 else 540, 44, 1750, deep=12, lean=8, prep=.14, wing=1.)
    c.yaw = y0 % 360 if y0 % 360 in (0, 180) else 0
    c.rate = 0.0
    c.amp.to(0, 30)
    yield from c.stand(.16)
    if c.side() != side:
        yield from c.hop(tuple(c.foot), face(side), 10, prep=.05)
        yield from c.stand(.05)
    c.wide.to(0)                                      # peito erguido, asas abertas
    c.pitch.to(-15, 16, .6)
    c.dy.to(-2, 18, .7)
    c.head.to(-26, 30)
    c.ext.to(.82, 18)
    c.beat(6.5, 17, 40)()
    c.at(.16, c.caw)
    c.at(.44, c.caw)
    yield from c.stand(.92)
    c.pitch.to(25, 15, .8)                            # reverência
    c.dy.to(6, 15, .8)
    c.head.to(24, 26)
    c.beat(0, 0, 26)()
    c.ext.to(.55, 14)
    yield from c.stand(.50)
    c.pitch.to(0, 14, .7)
    c.dy.to(0, 18, .6)
    c.head.to(-14, 24)
    c.fold()
    yield from c.stand(.70)


def victory(c, away=None, radius=44.0):
    """Festeja com um looping no ar e sai planando para o lado `away` (1 = direita). No fim
    ainda está voando: quem chama continua com vanish()."""
    side = c.side()
    away = away or side
    c.follow = 0
    c.wide.to(1)
    c.look(-10, 0, 0, True)()
    yield from c.stand(.26)
    for k in range(2):                                # dois pulinhos de alegria, no lugar
        c.at(.10, c.caw)
        yield from c.hop(tuple(c.foot), c.yaw, 15 + 5 * k, 1750, deep=8, lean=4, prep=.07, wing=.8)
    c.wide.to(0, 20)
    c.look(-14, 1, -.3, False)()
    if c.side() != away:
        yield from c.hop(tuple(c.foot), face(away), 12, prep=.06, wing=.5)
    side = away
    c.at(0, c.wings_up)
    yield from c.crouch(11, 6, .15, .03)
    c.beat(5.4, 57, 8)()
    x, y = c.foot
    # o looping cabe acima do poleiro? senão, sai descendo antes de subir
    low = max(y - 30, c.ceiling + 2 * radius + 6)
    v = (side * 230, -240 if low < y - 10 else -90)
    b = yield from c.push(v, .08, (5, -18))
    x1 = b[0] + side * 105
    speed = 300.0
    c.leg.to(1)
    c.shadow.to(0)
    dur = .42
    c.pitch.to(6, 14, .9)
    for i in range(1, round(dur * FS) + 1):           # embala na horizontal
        t = i / FS
        u = t / dur
        q, k = u * u, u * u * u
        p = [(2 * k - 3 * q + 1) * b[j] + (k - 2 * q + u) * dur * v[j] + (3 * q - 2 * k) * (x1, low)[j]
             + (k - q) * dur * (side * speed, 0)[j] for j in (0, 1)]
        c.air = smooth(t / .12)
        c.pitch.step()
        yield c.tick(p, False)
    # volta completa: mais rápido embaixo, mais lento em cima, como manda a energia
    phi, drift = 0.0, 0.0
    c.beat(6.2, 40, 12)()
    c.pitch.to(0, 16, .9)
    g = 620.0
    while phi < 2 * math.pi:
        vel = math.sqrt(max(130.0 ** 2, speed * speed - 2 * g * radius * (1 - math.cos(phi))))
        phi += vel / radius * DT
        f = min(phi, 2 * math.pi)
        drift += side * 34 * DT
        c.spin = -math.degrees(f)
        if f > 2.6:
            c.beat(0, 0, 14)()                        # desce planando
        c.pitch.step()
        yield c.tick((x1 + drift + side * radius * math.sin(f), low - radius * (1 - math.cos(f))), False)
    c.spin = 0.0
    c.air = 1.0


def somersault(c, turns=-1, up=52.0, step=0.0):
    """Mortal no lugar: agacha, salta encolhido, gira e abre as asas para pousar."""
    side = c.side()
    x, y = c.foot
    g = 1500
    up = min(up, c.head_room() + 14)
    v = math.sqrt(2 * g * up)
    yield from c.crouch(12, 5, .13, .02)
    c.ext.to(.30, 40)
    c.mid.to(44, 34)
    c.pitch.to(0, 26, .9)
    c.dx.to(0)
    yield from c.push((0, -v), .06, (0, -8))
    ax, ay = c.H
    ex, ey = x + step - 3 * side, y - 17.5
    dur = (v + math.sqrt(v * v + 2 * g * (ey - ay))) / g
    n = round(dur * FS)
    c.leg.to(1, 40)
    c.shadow.to(.25)
    for i in range(1, n + 1):
        t, u = i * dur / n, i / n
        c.spin = 360 * turns * smooth(u * 1.10 - .03)
        if u > .72:
            c.ext.to(.95, 45)
            c.leg.to(0, 45)
        c.pitch.step()
        yield c.tick((mix(ax, ex, u), ay - v * t + g * t * t / 2), False)
    c.spin = 0.0
    c.foot = [x + step, y]
    c.touch_down((0, v * .7))


def flips(c):
    """Um mortal para trás, outro para a frente, um duplo se couber… e "tã-dã!"."""
    side = c.side()
    c.follow = 0
    c.wide.to(1)
    c.look(-12, 0, 0, True)()
    c.at(.10, c.caw)
    yield from c.stand(.34)
    c.look(-18, 1, -.3, False)()
    c.wide.to(.3, 20)
    for turns in (-1, 1):
        yield from somersault(c, turns, 48, side * 10 * turns)
        c.ext.to(.35, 26)
        c.at(.03, c.caw)
        yield from c.stand(.13)
    tall = c.head_room() > 62
    yield from somersault(c, -2 if tall else -1, 82 if tall else 56)
    c.face_you()                                      # tã-dã!
    c.look(0, side * .4, -.2, True)()
    c.wide.to(0, 20)
    c.ext.to(1, 34)
    c.mid.to(50, 26)
    c.dy.to(-3, 20, .5)
    c.pitch.to(-12, 18, .6)
    c.at(.12, c.caw)
    c.at(.40, c.caw)
    c.at(.62, c.wink)
    yield from c.stand(1.00)
    c.face_side()
    c.look(-14, 1, 0, False)()
    c.pitch.to(0, 16, .7)
    c.dy.to(0, 18, .6)
    c.fold()
    yield from c.stand(.56)


def groove(c):
    """Dança no ritmo, de frente para você, rodopia e dá tchau com a asa."""
    side = c.side()
    c.follow = 0
    c.look(-6, side * .4, 0, True)()
    c.face_you()
    c.pitch.to(-13, 18, .8)
    c.ext.to(.55, 20)
    c.mid.to(16, 18)
    yield from c.stand(.36)
    beat = .20                                        # meio tempo a ~150 batidas por minuto
    for k in range(12):
        s = 1 if k // 2 % 2 else -1                   # dois tempos para cada lado
        down = k % 2 == 0
        if k == 8:                                    # rodopio no meio do refrão
            c.ext.to(.85, 30)
            c.mid.to(34, 24)
            yield from c.twirl(side, 2 * beat)
            continue
        if k == 9:
            continue
        c.dx.to(7 * s, 24, .62)
        c.dy.to(5 if down else -2, 30, .55)
        c.head.to(26 * s if down else 12 * s, 34)
        c.pitch.to(-13 + 3.5 * s, 22, .6)
        c.ext.to(.85 if down else .60, 34)
        c.mid.to(46 if down else 4, 34)
        c.feet[1 if s > 0 else 3].to(0 if down else -4)
        c.feet[3 if s > 0 else 1].to(0)
        if k % 4 == 2:
            c.at(.02, c.caw)
        c.px.to(1.2 * s)
        yield from c.stand(beat)
    for q in (c.feet[1], c.feet[3], c.dx):
        q.to(0)
    c.pitch.to(-13)
    c.dy.to(0, 20, .6)
    c.head.to(0, 30)
    c.px.to(side * .4)
    c.ext.to(1, 26)                                   # tchau, tchau
    c.mid.to(46, 24)
    c.beat(3.4, 17, 46)()
    c.at(.30, c.wink)
    yield from c.stand(.90)
    c.beat(0, 0, 20)()
    c.pitch.to(0, 14, .8)
    c.face_side()
    c.look(-14, 1, 0, False)()
    c.fold()
    yield from c.stand(.50)


# ---- 6. perdeu a paciência ---------------------------------------------------------------
LEASH = 135.0         # até onde ele se afasta do poleiro atrás do ponteiro
BEAK_ANGLE = math.degrees(math.atan2(BEAK[1] - NECK[1], BEAK[0] - NECK[0]))
NEAREST = 50.0        # o corpo não chega mais perto que isto do ponteiro: só o bico


def _wings_high(c, want):
    """O ângulo das asas erguidas que ainda cabe embaixo do alto da janela."""
    if c.ceiling < -1e8:
        return want
    y = (c.H or c.rest())[1]
    return min(want, math.degrees(math.asin(max(.35, min(1.0, (y - 26) / 81)))))


def attack(c, hurry=False, n=None):
    """Fecha a cara, abre as duas asas para o alto e parte para cima do ponteiro: duas ou três
    bicadas nele. Quem tira o ponteiro do lugar escapa: ele mira e dispara. Só o bico chega lá;
    o corpo mantém distância e, encurralado, larga tudo. Termina no ar: quem chama continua com
    fly_off().
    hurry: o ponteiro já está em cima, não dá tempo de ameaçar. Devolve quantas bicadas deu."""
    last = [c.mouse() if c.mouse else None]
    last[0] = last[0] or (c.foot[0] + 150 * c.side(), c.foot[1] - 30)

    def mouse():
        last[0] = (c.mouse() if c.mouse else None) or last[0]
        return last[0]

    seen = [mouse()] * 6

    def left(ahead, vel=(0.0, 0.0)):
        """A que distância do corpo o ponteiro estará daqui a `ahead` segundos, se continuar vindo."""
        x, y = c.H or c.rest()
        m, q = seen[-1], seen[0]
        ux, uy = x - m[0], y - 14 - m[1]
        d = math.hypot(ux, uy) or 1.0
        rush = ((m[0] - q[0]) * ux + (m[1] - q[1]) * uy) / d / (5 * DT) - max(0.0, vel[0] * ux + vel[1] * uy) / d
        return d - ahead * max(0.0, rush)

    def threaten(dur):                                # no chão, até o ponteiro chegar perto demais
        for _ in range(round(dur * FS)):
            seen.append(mouse())
            del seen[0]
            if left(.24) < 84:
                return
            yield from c.stand(DT)

    home = c.rest()
    c.anger.to(1, 30)
    c.follow = 1
    hurry = hurry or left(.24) < 84
    if not hurry:
        if left(.24) > 110:
            yield from turn_to_mouse(c)
        c.pitch.to(12, 20, .8)                        # abaixa a cabeça e encara
        c.dy.to(4, 20, .8)
        c.neck.to(6, 30)
        yield from threaten(c.about(.34))
    c.heading = 32.0 if c.side() > 0 else 148.0       # meio de lado: aparecem as duas asas
    c.ext.to(1, 40)
    c.mid.to(_wings_high(c, 62), 24, .7)
    c.amp.to(7, 20)
    c.rate = 9.0                                      # tremem de raiva
    c.pitch.to(-15, 22, .6)
    c.dy.to(-5, 22, .6)
    c.neck.to(0)
    if not hurry:
        c.at(.10, lambda: c.beak.to(19, 60))
        c.at(.44, lambda: c.beak.to(5, 60))
        yield from threaten(c.about(.52, .12))
    c.dy.to(5, 34, .9)
    yield from c.stand(.03 if hurry else .07)
    m, (x, y) = mouse(), c.H or c.rest()
    side = 1 if m[0] > x else -1                      # de que lado está o ponteiro
    d = math.hypot(x - m[0], y - 14 - m[1]) or 1.0
    k = 150 + max(0.0, d - left(.3))                  # quanto mais depressa ele vem, mais forte o salto
    v = (k * (x - m[0]) / d, -150 + .5 * k * (y - 14 - m[1]) / d)
    b = yield from c.push(v, .05, (-2, -min(14, 17.5 + c.head_room())))
    c.heading = None
    c.leg.to(.15, 30)                                 # as garras para a frente
    c.shadow.to(0)

    # no ar: `at` é onde o corpo ficaria com o bico no ponteiro; `off` é o recuo entre as bicadas
    at, vel, off = list(b), list(v), [Spring(0, 17, .8), Spring(0, 17, .8)]
    cornered = False

    def pose(p, h):
        q, w = rot((NECK[0] - HIP[0], NECK[1] - HIP[1]), p), rot((BEAK[0] - NECK[0], BEAK[1] - NECK[1]), h)
        return (q[0] + w[0]) * .88, q[1] + w[1]

    def aim(m):
        """A cabeça aponta o bico para o ponteiro."""
        x, y = c.H
        a = math.degrees(math.atan2(m[1] - y + 22, max(34, (m[0] - x) * side)))
        return max(-48, min(46, a - BEAK_ANGLE))

    def step(m, cap):
        nonlocal side, cornered
        x, y = c.H
        seen.append(mouse())
        del seen[0]
        # nem recuando escapa, ou já o empurraram para longe: larga tudo e voa
        cornered = left(.05, vel) < NEAREST - 14 or math.dist(home, c.H) > 2 * LEASH
        if (m[0] - x) * side < -8:                    # passou por cima: vira junto
            side = -side
        tip = pose(18, aim(m))
        goal = [m[0] - side * tip[0], m[1] - tip[1]]
        dx, dy = goal[0] - home[0], goal[1] - home[1]
        k = min(1.0, LEASH / (math.hypot(dx, dy) or 1))
        goal = (max(c.walls[0], min(c.walls[1], home[0] + dx * k)), max(c.ceiling, home[1] + dy * k))
        for i in (0, 1):
            vel[i] += DT * (16 * 16 * (goal[i] - at[i]) - 1.8 * 16 * vel[i])
        fast = math.hypot(*vel)
        if fast > cap:
            vel[0], vel[1] = vel[0] * cap / fast, vel[1] * cap / fast
        at[0], at[1] = at[0] + vel[0] * DT, at[1] + vel[1] * DT
        hx, hy = at[0] - side * off[0].x, at[1] - off[1].x
        ex, ey = hx - seen[-1][0], hy - 14 - seen[-1][1]       # o corpo não encosta no ponteiro
        d = math.hypot(ex, ey)
        if d < NEAREST:
            push = min(NEAREST - d, 8.0)
            ux, uy = (ex / d, ey / d) if d > 1 else (-side, 0.0)
            if uy < 0 and hy - 8 < c.ceiling:         # sem céu para subir: escapa pelo lado
                ux, uy = (math.copysign(1, ux) if abs(ux) > .1 else -side), 0.0
            at[0], at[1] = at[0] + ux * push, at[1] + uy * push
            hx, hy = hx + ux * push, hy + uy * push
        goal_yaw = 32.0 if side > 0 else 148.0
        c.yaw += (goal_yaw - c.yaw) * min(1.0, 14 * DT)
        c.mid.target = min(c.mid.target, _wings_high(c, 90))
        c.air = min(1.0, c.air + DT / .12)
        c.pitch.step()
        hy = max(c.ceiling, hy)
        c.foot = [hx + 3 * side, hy + 16]             # onde ele está, para quem perguntar
        return c.tick((hx, hy), False)

    c.follow = 0
    n = n or c.pick(3, 2)
    for k in range(n):
        c.pitch.to(-20, 24, .75)                      # recua, asas para o alto, bico aberto
        c.mid.to(_wings_high(c, 60), 30, .8)
        c.amp.to(13, 20)
        c.rate = 7.0
        c.beak.to(20, 60)
        c.leg.to(.15, 30)
        off[0].to(c.about(36, .15), 19, .85)
        off[1].to(c.about(13, .3), 19, .85)
        for _ in range(round(c.about(.33 if k == 0 else .25, .15) * FS)):
            m = mouse()
            c.head.to(aim(m) - 16, 34, .85)
            c.px.to(1.7)
            c.py.to(max(-1.2, min(1.4, (m[1] - c.H[1] + 22) / 50)))
            off[0].step()
            off[1].step()
            yield step(m, 640)
            if cornered:
                c.air = 0.0
                return k
        m = mouse()                                   # mirou: daqui não corrige mais
        a = (off[0].x, off[1].x, c.pitch.x, c.head.x)
        h = aim(m)
        c.mid.to(_wings_high(c, 36), 46, .9)          # as asas descem um pouco e empurram
        c.beak.to(3, 95)
        s = round(.085 * FS)
        for i in range(1, s + 1):
            u = (i / s) ** 1.7
            off[0].x, off[1].x = mix(a[0], 0, u), mix(a[1], 0, u)
            c.pitch.x, c.pitch.v = mix(a[2], 18, u), 0.0
            c.head.x = c.head.target = mix(a[3], h, u)
            c.head.v = 0.0
            yield step(m, 330)
        c.mark("ponteiro")
        for q, back in ((off[0], 260.0), (off[1], 60.0)):
            q.target, q.v = q.x, back
        c.pitch.v, c.head.v = -170.0, -380.0          # o tranco
        for _ in range(round(.05 * FS)):
            off[0].step()
            off[1].step()
            yield step(m, 330)
        if cornered:
            c.air = 0.0
            return k + 1
    c.beak.to(17, 60)                                 # a última palavra é dele
    c.at(.16, lambda: c.beak.to(0, 60))
    c.mid.to(_wings_high(c, 40), 24)
    c.pitch.to(-6, 18, .8)
    off[0].to(34, 15, .9)
    off[1].to(22, 15, .9)
    for i in range(round(.26 * FS)):
        off[0].step()
        off[1].step()
        c.air = min(c.air, 1 - i / (.24 * FS)) if i < .24 * FS else 0.0
        yield step(mouse(), 400)
        if cornered:
            break
    c.air = 0.0
    return n


def fly_off(c, to, reach=430):
    """Já no ar, segue até `to` sem encostar no chão; a raiva passa no caminho."""
    x, y = c.H
    c.yaw %= 360
    c.kick = 0.0
    for q in c._off:                                  # o desvio que vinha fazendo já está em H
        q.x = q.v = q.target = 0.0
    side = 1 if to[0] > x else -1
    far, dy = abs(to[0] - x), to[1] - 16 - y
    dur = .85 + far / reach + max(0, abs(dy) - 200) / (reach * 2.1)
    up = c.about(34 + .16 * far, .12)
    c.follow = 0
    c.at(0, c.look(-18, 1, -.4, False))
    c.at(.30 * dur, lambda: c.anger.to(0, 7))
    c.beat(5.2, 57, 8)()
    c.ext.to(1, 30)
    way = lambda f, h: (x + (to[0] - x) * f, y + dy * f - up * h)  # noqa: E731
    m = c.mouse() if c.mouse else None
    ex, ey = (x - m[0], y - 14 - m[1]) if m else (0.0, 0.0)
    d = math.hypot(ex, ey)
    k = max(0.0, min(1.0, (200 - d) / 120)) * 330 if d > 1 else 0.0       # sai para longe do ponteiro
    yield from c.fly((x, y), (side * 60 + k * ex / (d or 1), -90 + k * ey / (d or 1)),
                     [(.28 * dur, *way(.17, .75)), (.55 * dur, *way(.52, 1.)), (.80 * dur, *way(.82, .52)), (dur, 0, 0)],
                     to, (side * 150, 155), face(side), (.02, .36),
                     [(.10 * dur, c.lean(8)), (.34 * dur, c.lean(22)), (.36 * dur, c.beat(4.3, 42, 11)),
                      (.56 * dur, c.beat(0, 0, 15)), (.60 * dur, c.lean(25)), (.60 * dur, c.look(-4, 1, 1)),
                      (.78 * dur, c.lean(4, 15)), (.79 * dur, c.beat(5.4, 46, 20)), (.84 * dur, c.lean(-15, 17)),
                      (.88 * dur, lambda: c.leg.to(0, 24))], .03)
    yield from settle(c, .58)


# ---- voar de um poleiro a outro -------------------------------------------------------
def settle(c, dur=.62):
    """Acabou de pousar: recolhe as asas e olha em volta."""
    c.fold()
    c.at(.03, c.look(-6, .6, .6))
    c.at(.22, c.look(-14, 1, 0))
    yield from c.stand(dur)


def fly_to(c, to, hurry=False, reach=430):
    """Voa até `to`, virando no ar se precisar. hurry: 0 = com calma, 1 = depressa, 2 = já.
    reach: unidades por segundo na travessia (maior indo mostrar a tarefa: há quem espere)."""
    side = 1 if to[0] > c.foot[0] else -1
    x, y = c.foot
    far = abs(to[0] - x)
    dy = to[1] - y
    dur = .95 + far / reach + max(0, abs(dy) - 200) / (reach * 2.1)
    up = c.about(46 + .16 * far, .12)
    turns = side != c.side()
    head_room = c.head_room()
    c.follow = 0
    c.at(0, c.look(-22, 1, -.4, False))
    c.at(0 if hurry else .06, c.wings_up)
    yield from c.crouch(*((10, 5, .13, .03), (7, 4, .075, .0), (5, 4, .035, .0))[int(hurry)])
    c.beat(5.2, 57, 8)()
    v = (side * (90 + min(190, far * .45)), -min(300, 60 + 5 * head_room))
    b = yield from c.push(v, .05 if hurry == 2 else .08, (4 * side * c.side(), -min(20, 17.5 + head_room)))

    def way(f, h):
        return x + (to[0] - x) * f - 3 * side, y + dy * f - 16 - up * h

    yield from c.fly(b, v, [(.28 * dur, *way(.20, .80)), (.55 * dur, *way(.53, 1.)), (.80 * dur, *way(.82, .52)),
                            (dur, 0, 0)], to, (side * 150, 155), face(side), (.04, .34) if turns else None,
                     [(.18 * dur, c.lean(13)), (.36 * dur, c.lean(22)), (.36 * dur, c.beat(4.3, 42, 11)),
                      (.56 * dur, c.beat(0, 0, 15)), (.60 * dur, c.lean(25)), (.60 * dur, c.look(-4, 1, 1)),
                      (.78 * dur, c.lean(4, 15)), (.79 * dur, c.beat(5.4, 46, 20)), (.84 * dur, c.lean(-15, 17)),
                      (.88 * dur, lambda: c.leg.to(0, 24))])
    yield from settle(c, .58)


def arrive(c, start, to):
    """Chega de longe: pequeno e apagado, cresce no caminho e pousa."""
    side = 1 if to[0] > start[0] else -1
    dur = c.about(1.45, .1)
    c.yaw = float(face(side))
    c.H = start
    c.grounded = False
    c.wings_up()
    c.ext.x = 1.0
    c.leg.x, c.shadow.x = 1.0, 0.0
    c.beat(5.0, 50, 10)()
    c.pitch.x = 14.0
    c.pitch.to(16, 14, .9)
    end = (to[0] - 3 * side, to[1] - 17.5)
    way = lambda f, h: (mix(start[0], end[0], f), mix(start[1], end[1], f) - h)  # noqa: E731
    flight = c.fly(start, (side * 160, 0), [(.35 * dur, *way(.33, 26)), (.72 * dur, *way(.76, 30)), (dur, 0, 0)],
                   to, (side * 140, 160), face(side), None,
                   [(.50 * dur, c.beat(0, 0, 15)), (.52 * dur, c.lean(22)), (.60 * dur, c.look(-4, 1, 1)),
                    (.74 * dur, c.beat(5.4, 46, 20)), (.80 * dur, c.lean(-15, 17)), (.88 * dur, lambda: c.leg.to(0, 24))])
    t = 0.0
    for _ in flight:
        t += DT
        c.size = mix(.30, 1.0, smooth(t / (.72 * dur)))
        c.fade = min(1.0, t / .28)
        yield
    c.size = c.fade = 1.0
    yield from settle(c)


def vanish(c, to, v=None):
    """Vai embora: já no ar, sobe para o fundo, ficando pequeno, e some."""
    b = c.H
    side = 1 if to[0] > b[0] else -1
    dur = 1.05 + math.hypot(to[0] - b[0], to[1] - b[1]) / 900
    v = v or (side * 200, -120)
    fx = [b[0], mix(b[0], to[0], .45), to[0]]
    fy = [b[1], mix(b[1], to[1], .55) - 18, to[1]]
    sx = spline([0, .5 * dur, dur], fx, v[0], (to[0] - b[0]) / dur * .7)
    sy = spline([0, .5 * dur, dur], fy, v[1], (to[1] - b[1]) / dur * .5)
    c.beat(4.8, 48, 10)()
    c.pitch.to(10, 13, .9)
    c.leg.to(1)
    c.shadow.to(0)
    for i in range(1, round(dur * FS) + 1):
        t = i / FS
        c.air = 1.0
        c.size = mix(1.0, .28, smooth(t / dur))
        c.fade = 1 - smooth((t - .62 * dur) / (.36 * dur))
        c.pitch.step()
        yield c.tick((sx(t), sy(t)), False)
    c.fade = 0.0


def leave(c, to):
    """Levanta voo do poleiro e vai embora."""
    side = 1 if to[0] > c.foot[0] else -1
    if side != c.side():
        yield from c.hop(tuple(c.foot), face(side), 9, prep=.05)
    head_room = c.head_room()
    c.follow = 0
    c.at(.05, c.wings_up)
    yield from c.crouch(10, 5, .13, .02)
    c.beat(5.2, 57, 8)()
    v = (side * 190, -min(260, 40 + 5 * head_room))
    yield from c.push(v, .08, (4, -min(20, 17.5 + head_room)))
    yield from vanish(c, to, v)


# ---- a tarefa: bica a caixa e olha para você ----------------------------------------------
def pecks(c):
    """Duas bicadas, um olhar ("e aí?") e a última, mais forte. Quanto mais atrasada a tarefa,
    menos paciência: mais bicadas e um grito no fim."""
    c.at(0, c.look(4, 1, 1.4, False))
    yield from c.stand(.42)
    n = 2 + (c.pick(1, 2) if c.mood > .55 else 0)
    for k in range(n):
        yield from c.peck(back=.20 if k == 0 else .13, first=k == 0)
        if k < n - 1:
            c.pitch.to(9, 20, .6)
            c.dx.to(2, 20, .6)
            c.dy.to(1, 20, .6)
            c.head.to(-6, 30, .6)
            yield from c.stand(.10)
    c.pitch.to(0, 17, .5)
    c.dx.to(0, 17, .6)
    c.dy.to(0, 20, .5)
    c.head.to(-10, 30, .6)
    yield from c.stand(.34)
    if c.mood > .55:
        c.lid.to(.62, 24)
    c.at(0, c.look(-4, 0, 0, True))                   # olha para você: "e aí?"
    c.at(.34, c.wink)
    c.at(.62, c.look(10, 0, 0, True))
    yield from c.stand(.98)
    c.at(0, c.look(6, 1, 1.4, False))
    yield from c.stand(.26)
    yield from c.peck(back=.27, hold=.05, name="forte")
    c.pitch.to(0, 16, .45)
    c.dx.to(0, 16, .6)
    c.dy.to(0, 20, .45)
    c.head.to(-16, 26, .6)
    if c.mood > .8:
        c.at(.22, c.caw)
        c.at(.46, c.caw)
        yield from c.stand(.28)
    c.lid.to(1, 20)
    yield from c.stand(.50)


def knock(c):
    """A bicada de quem veio com o bando: duas, a segunda forte, e já dá lugar ao próximo."""
    c.at(0, c.look(4, 1, 1.4, False))
    yield from c.stand(c.about(.16, .3))
    yield from c.peck(back=.18)
    c.pitch.to(9, 20, .6)
    c.dx.to(2, 20, .6)
    c.dy.to(1, 20, .6)
    c.head.to(-6, 30, .6)
    yield from c.stand(.10)
    yield from c.peck(back=.22, first=False, hold=.05, name="forte")
    c.pitch.to(0, 17, .5)
    c.dx.to(0, 17, .6)
    c.dy.to(0, 20, .5)
    c.head.to(-12, 28, .6)
    yield from c.stand(.30)


# ---- a tarefa, sem pousar: para no ar por cima dela e bica ------------------------------------
HOVER = (20.0, 40.0)            # a inclinação (corpo, cabeça) de quem bica no ar, de cima para baixo
RECOIL = (15.0, 30.0)           # entre uma bicada e outra ele recua: para trás e para cima
CROWDED = 118.0                 # o ponteiro mais perto que isto: larga a tarefa e segue voando


def _over(mark, side):
    """Onde fica o quadril com a ponta do bico em `mark`, no ar e meio de lado."""
    a = rot((NECK[0] - HIP[0], NECK[1] - HIP[1]), HOVER[0])
    b = rot((BEAK[0] - NECK[0], BEAK[1] - NECK[1]), HOVER[1])
    return mark[0] - side * (a[0] + b[0]) * .88, mark[1] - a[1] - b[1]


def fly_over(c, mark, side, hurry=False, air=False, reach=430):
    """Voa até ficar batendo asas por cima de `mark`, olhando para ela de `side`, sem pousar.
    air: já está voando. Continua com air_pecks()."""
    goal = _over(mark, side)
    to = (goal[0] - side * RECOIL[0], max(c.ceiling, goal[1] - RECOIL[1]))
    x, y = c.H if air else c.rest()
    way = 1 if to[0] > x else -1                      # para que lado atravessa
    far, dy = abs(to[0] - x), to[1] - y
    dur = .70 + far / reach + max(0, abs(dy) - 160) / (reach * 1.9)
    up = c.about(20 + .11 * far, .12)
    c.follow = 0
    c.at(0, c.look(-18, 1, -.4, False))
    turn = None
    if air:
        c.yaw %= 360
        c.kick = 0.0
        for q in c._off:
            q.x = q.v = q.target = 0.0
        c.at(.30 * dur, lambda: c.anger.to(0, 7))
        c.ext.to(1, 30)
        c.beat(5.2, 57, 8)()
        b, v = (x, y), (way * 60, -90)
    else:
        head_room = c.head_room()
        if way != c.side():
            turn = (.04, .30)
        c.at(0 if hurry else .06, c.wings_up)
        yield from c.crouch(*((10, 5, .13, .03), (7, 4, .075, .0), (5, 4, .035, .0))[int(hurry)])
        c.beat(5.2, 57, 8)()
        v = (way * (90 + min(190, far * .45)), -min(300, 60 + 5 * head_room))
        b = yield from c.push(v, .05 if hurry == 2 else .08, (4 * way * c.side(), -min(20, 17.5 + head_room)))

    def at(f, h):
        return x + (to[0] - x) * f, y + dy * f - up * h

    yield from c.fly(b, v, [(.30 * dur, *at(.22, .8)), (.62 * dur, *at(.66, 1.)), (dur, 0, 0)], to, (way * 30, 40), face(side), turn,
                     [(.18 * dur, c.lean(13)), (.34 * dur, c.lean(20)), (.70 * dur, c.lean(-8, 15)),
                      (.64 * dur, c.beat(6.0, 48, 18)), (.72 * dur, c.look(16, 1.2, 1.2)), (.80 * dur, lambda: c.leg.to(.35, 24))],
                     .03 if air else .20, True, (.60 * dur, .60 * dur + .24) if way != side else None)


def air_pecks(c, marks, side, names=("bate", "forte")):
    """Parado no ar por cima da tarefa, uma bicada em cada ponto de `marks`, a última mais forte; aí olha para
    você e reclama. Com o ponteiro chegando perto, larga no meio. Termina no ar: quem chama continua
    com fly_off(). names: como anota cada bicada e a última. Devolve quantas deu."""
    off = [Spring(RECOIL[0], 19, .85), Spring(RECOIL[1], 19, .85)]
    at, vel = [c.H[0] + side * off[0].x, c.H[1] + off[1].x], [0.0, 0.0]
    goal = at

    def crowded():
        m = c.mouse() if c.mouse else None
        return m is not None and math.hypot(c.H[0] - m[0], c.H[1] - 14 - m[1]) < CROWDED

    def step(cap=620.0):
        for i in (0, 1):
            vel[i] += DT * (15 * 15 * (goal[i] - at[i]) - 1.8 * 15 * vel[i])
        fast = math.hypot(*vel)
        if fast > cap:
            vel[0], vel[1] = vel[0] * cap / fast, vel[1] * cap / fast
        at[0], at[1] = at[0] + vel[0] * DT, at[1] + vel[1] * DT
        off[0].step()
        off[1].step()
        c.yaw += ((28.0 if side > 0 else 152.0) - c.yaw) * min(1.0, 12 * DT)       # meio de lado: as duas asas
        c.air = min(1.0, c.air + DT / .12)
        c.pitch.step()
        hx, hy = at[0] - side * off[0].x, max(c.ceiling, at[1] - off[1].x)
        c.foot = [hx + 3 * side, hy + 16]
        return c.tick((hx, hy), False)

    c.follow = 0
    given = 0
    for k, mark in enumerate(marks):
        goal = _over(mark, side)
        last = k == len(marks) - 1
        c.beat(6.4, 40, _wings_high(c, 26))()
        c.pitch.to(-10 if last else -4, 22, .8)       # recua e mira
        c.head.to(2, 30, .85)
        c.beak.to(9 if last else 5, 60)
        off[0].to(RECOIL[0] * (1.5 if last else 1), 21, .85)
        off[1].to(RECOIL[1] * (1.35 if last else 1), 21, .85)
        n, aim = 0, round(c.about(.25 if last else .15, .15) * FS)
        while n < aim or n < FS and math.dist(at, goal) > 5:
            yield step()
            n += 1
            if crowded():
                c.air = 0.0
                return given
        a = (off[0].x, off[1].x, c.pitch.x, c.head.x)
        c.beak.to(2, 95)
        s = round((.10 if last else .07) * FS)
        for i in range(1, s + 1):
            u = (i / s) ** 1.6
            off[0].x = off[0].target = mix(a[0], 0, u)
            off[1].x = off[1].target = mix(a[1], 0, u)
            c.pitch.x, c.pitch.v = mix(a[2], HOVER[0], u), 0.0
            c.head.x = c.head.target = mix(a[3], HOVER[1], u)
            c.head.v = 0.0
            yield step()
        given += 1
        c.mark(names[last])
        for _ in range(round((.05 if last else .025) * FS)):
            c.head.v = 0.0
            yield step()
        off[0].v, off[1].v = 120.0, 240.0             # o tranco
        c.pitch.v, c.head.v = -170.0, -380.0
    # "tira logo isso daqui": olha para você e reclama
    c.beat(5.4, 44, _wings_high(c, 24))()
    c.pitch.to(-10, 16, .8)
    c.head.to(-6, 30, .7)
    off[0].to(RECOIL[0] * 1.6, 13, .9)
    off[1].to(RECOIL[1] * 1.5, 13, .9)
    c.at(.12, c.look(-4, 0, 0, True))
    c.at(.22, c.caw)
    c.at(.44, c.caw)
    n = round(c.about(.72, .12) * FS)
    for i in range(n):
        if crowded():
            break
        yield step(300)
    c.look(-12, 1, 0, False)()
    for i in range(round(.10 * FS)):
        c.air = min(c.air, 1 - i / (.10 * FS))
        yield step(300)
        c.air = min(c.air, 1 - i / (.10 * FS))
    c.air = 0.0
    return given


# ---- parado: quase sempre quieto -------------------------------------------------------------
def little_hops(c, way, n, step):
    """Dois ou três pulinhos seguidos, para a frente (way = 1) ou para trás (-1)."""
    side = c.side()
    for k in range(n):
        yield from c.hop((c.foot[0] + way * side * step, c.foot[1]), face(side), c.about(8, .25), deep=5,
                         lean=6 if way > 0 else -4, prep=.06, wing=.18, end=3 * way)
        yield from c.stand(c.about(.09, .5))
    c.at(.04, c.wag(220))
    c.at(.10, c.look(c.pick(-18, -6, -12), 1, 0))
    yield from c.stand(.45)


HOP = 14.0            # o menor pulinho que ainda parece um


def idle(c, rnd, room=(0, 0)):
    """Um gesto pequeno de quem está esperando; quanto mais atraso, mais impaciente.
    room: quanto dá para andar para trás e para a frente sem sair do poleiro."""
    c.follow = 0
    side = c.side()
    ways = [(w, r) for w, r in ((-1, room[0]), (1, room[1])) if r >= 2 * HOP]
    if ways and rnd.random() < .45:                   # passeia aos pulinhos
        way, r = rnd.choice(ways)
        n = 3 if r >= 3 * HOP and rnd.random() < .5 else 2
        yield from little_hops(c, way, n, min(r / n, rnd.uniform(17, 26)))
        return
    if rnd.random() < c.mood * .55:                   # sem paciência
        k = rnd.random()
        if k < .45:                                   # bate o pezinho
            c.lid.to(.62, 20)
            for _ in range(rnd.choice((2, 3))):
                yield from stomp(c, 3.0, .14)
            c.lid.to(1, 14)
            c.pitch.to(0, 16, .7)
        elif k < .75:                                 # chama
            c.pitch.to(7, 18, .6)
            c.at(.10, c.caw)
            c.at(.34, c.caw)
            yield from c.stand(.55)
            c.pitch.to(0, 16, .7)
        else:                                         # encara
            c.look(-2, 0, 0, True)()
            c.lid.to(.55, 18)
            c.at(1.0, c.wink)
            yield from c.stand(1.7)
            c.look(-14, 1, 0, False)()
            c.lid.to(1, 16)
        yield from c.stand(.5)
        return
    k = rnd.random()
    if k < .32:                                       # olha em volta
        c.at(0, c.look(rnd.choice((-22, -4, 8)), 1, rnd.choice((-1, 0, 1))))
        c.at(.6, c.wink)
        yield from c.stand(1.2)
    elif k < .52:                                     # olha para você
        c.at(0, c.look(-6, 0, 0, True))
        c.at(.35, c.wink)
        c.at(1.1, c.look(-14, 1, 0, False))
        yield from c.stand(1.4)
    elif k < .64:                                     # mexe a cauda
        c.at(0, c.wag(320))
        c.at(.5, c.look(-12, 1, 0))
        yield from c.stand(.9)
    elif k < .74:                                     # arrepia e ajeita as penas
        c.at(0, c.ruffle)
        c.at(0, lambda: c.ext.to(.16, 40))
        c.at(.25, lambda: c.ext.to(0, 24))
        yield from c.stand(1.0)
    elif k < .84:                                     # coça o peito com o bico
        c.at(0, lambda: (c.head.to(58, 24), c.pitch.to(-4, 16), c.lid.to(.45, 20)))
        for j in range(3):
            c.at(.34 + .12 * j, lambda j=j: c.head.to(64 if j % 2 else 50, 60))
        c.at(.80, lambda: (c.head.to(-14, 30), c.pitch.to(0, 16), c.lid.to(1, 20)))
        yield from c.stand(1.2)
    elif k < .92:                                     # vira para o outro lado
        yield from c.hop(tuple(c.foot), face(-side), 8, prep=.06, wing=.2)
        yield from c.stand(.4)
    else:
        c.wink()
        yield from c.stand(.4)
