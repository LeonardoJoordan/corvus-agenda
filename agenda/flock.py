"""O bando: um corvo para cada tarefa que passou da hora na página aberta (ideia do usuário,
2026-12-29; os dias anteriores entraram em 2026-12-30).

Aqui se decide quais tarefas têm corvo, onde cada um pousa, quem vai mostrar a tarefa e quando
as letras dela acendem. Como um corvo se mexe e reage fica em agenda/paperkit/crow/.

Regras:
- os corvos são da página que está aberta. Hoje: tarefa não concluída cujo fim já passou (sem
  fim: 30 min depois do início). Dia anterior: tudo o que ficou por fazer. Dia que ainda não
  chegou: nenhum. Eventos do Google não contam;
- a página apareceu (abrir a agenda, mudar de dia, uma tarefa passar da hora): cada corvo vai
  até a tarefa dele, bica, as letras acendem, e volta para o lugar. Vão vários juntos; em tarefas
  vizinhas um bica pela caixa e o outro pelo fim do texto, e quem não couber espera a vez;
- espantar o corvo não adianta: ele voa, bica a tarefa dele (muitas vezes no ar, sem pousar) e pousa
  em outro lugar. Só vai embora com a tarefa concluída (festeja), adiada ou apagada, ou se a página
  mudar;
- **tudo é motivo para bicar** (pedido do usuário, 2026-12-30): espantado, vai na hora, quantos forem;
  o ponteiro passou perto, a pessoa clicou, salvou, rolou a pauta, parou de escrever, voltou para a
  agenda (`stir`), ou nada (mind.URGE): vai um, e o bando dá um tempo (`stirGapMs`), com cada corvo
  descansando o dele (mind.AGAIN_S). O motivo que chega nesse meio-tempo se perde, não faz fila;
- a tarefa está fora da parte à vista da pauta: ele bica a beira do lado em que ela está;
- o ponteiro nunca alcança um corvo; quem é espantado vezes demais (sorteado: mind.PATIENCE) perde a
  paciência e bica o ponteiro antes de voar. Um de cada vez, e não com a pessoa escrevendo;
- ninguém bica com a pessoa escrevendo, nem uma tarefa em que o ponteiro está em cima: vai depois;
- quieto, não gasta nada: o relógio dos quadros (`awake`) só anda com alguém se mexendo.
"""
from __future__ import annotations

import math
import random
import time
from datetime import date, datetime

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from .layout import MIN_PER_LINE, span
from .paperkit.crow.mind import AGAIN_S, NEAR, Mind, Styles, Visit
from .paperkit.crow.motion import PECK_POSE, Crow, beak_tip

REFRESH_MS = 60_000                # o humor muda com o atraso; também cobre relógio acertado
POINTER_IDLE_S = 12.0              # ponteiro parado por mais que isto: ninguém liga mais
CLEAR = 190.0                      # ponteiro mais perto que isto da tarefa: não pousa nela agora
CLEAR_AIR = 150.0                  # e mais perto que isto do ponto a bicar, nem no ar
ALONE_S = 60.0                     # sem ponteiro na agenda por mais que isto: o bando sossega


def task_key(it: dict) -> str:
    """A tarefa, mesmo que mude de id: um dia de série vira item ao ser gravado."""
    return f"{it['series_id']}@{it.get('series_date') or it['date']}" if it.get("series_id") else it["id"]


class CrowActor(QObject):
    """Um lugar no palco. PaperCrow (QML) desenha `state` e segue `moved`."""
    moved = Signal()

    def __init__(self, unit: float, parent=None):
        super().__init__(parent)
        self.unit = unit              # px lógicos por unidade do desenho
        self.mind: Mind | None = None
        self.state = None
        self.key = ""
        self.item_id = ""
        self.late = 0                 # minutos de atraso
        self.start = ""               # HH:MM: a ordem em que aparecem na página

    def refresh(self) -> None:
        m = self.mind
        self.state = m.c.state() if m is not None and not m.gone and m.c.H is not None else None
        self.moved.emit()


class Flock(QObject):
    awakeChanged = Signal()
    maskChanged = Signal()
    glowsChanged = Signal()
    quietChanged = Signal()
    pausedChanged = Signal()
    targetAsked = Signal(str)         # o QML responde na hora com setTarget (se estiver à vista)

    def __init__(self, service, prefs, cfg: dict, canvas: tuple[float, float], *, clock=datetime.now,
                 rnd: random.Random | None = None, parent=None):
        super().__init__(parent)
        self._svc, self._prefs, self._cfg, self._clock = service, prefs, cfg, clock
        self._rnd = rnd or random.Random()
        self._styles = Styles(self._rnd)
        self._unit = float(cfg["size"]) / 120
        u = self._unit
        self._canvas = (canvas[0] / u, canvas[1] / u)
        self._perches = [(a / u, b / u, y / u) for a, b, y in cfg["perches"]]
        self._gap = float(cfg["spacing"]) / u
        self._actors = [CrowActor(u, self) for _ in range(int(cfg["max"]))]
        self._waiting: list[dict] = []          # tarefas atrasadas à espera de o corvo chegar
        self._delay = 0.0
        self._awake = False
        self._quiet = self._paused = False
        self._loose = False
        self._loose_left = 0.0
        self._rects: list[tuple] = []
        self._pointer = None
        self._pointer_at = time.monotonic()
        self._slept_at = time.monotonic()
        self._hush = -99.0                      # alguém acabou de bicar: até quando os outros motivos não valem
        self._stir_later = False                # aconteceu algo enquanto não dava
        self._touched = False                   # a pessoa mudou uma tarefa: motivo, depois de reler
        self._time = 0.0
        self._target = self._target_end = self._hidden = None
        self._lights: dict[str, list] = {}      # tarefa -> [quando bicou, com que força, brilho]
        self._glows: dict[str, float] = {}
        self._show: dict[str, float] = {}       # quem falta mostrar a tarefa -> quanto ainda espera
        self._stagger = 0.0
        self._day = self._seen = ""             # a página aberta (vazio = hoje)
        self._still = False                     # foto: ninguém sai do lugar
        self._wake = QTimer(self)
        self._wake.setSingleShot(True)
        self._wake.timeout.connect(self._wake_up)
        self._next = QTimer(self)               # a próxima tarefa a passar da hora
        self._next.setSingleShot(True)
        self._next.timeout.connect(self.reload)
        self._soon = QTimer(self)               # várias mudanças seguidas = uma releitura
        self._soon.setSingleShot(True)
        self._soon.setInterval(0)
        self._soon.timeout.connect(self.reload)
        self._page = QTimer(self)               # folheando depressa, só a página em que parou
        self._page.setSingleShot(True)
        self._page.setInterval(int(cfg["pageAfterMs"]))
        self._page.timeout.connect(self.reload)
        self._call = QTimer(self)               # a janela aparece primeiro; os corvos, em seguida
        self._call.setSingleShot(True)
        self._call.setInterval(int(cfg["showAfterMs"]))
        self._call.timeout.connect(self._begin)
        prefs.crowsChanged.connect(self._soon.start)

    # ---- propriedades ------------------------------------------------------------
    def _set(self, name, value, signal):
        if getattr(self, name) != value:
            setattr(self, name, value)
            signal.emit()
            return True
        return False

    def _set_quiet(self, on):
        if self._set("_quiet", bool(on), self.quietChanged) and not on:
            if self._show:
                self._wake_up()                 # parou de escrever: quem faltava vai agora
            self.stir()

    def _set_paused(self, on):
        if self._set("_paused", bool(on), self.pausedChanged):
            self._slept_at = time.monotonic()
            self._settle()
            if not on and self._stir_later:
                self.stir()

    actors = Property("QVariantList", lambda self: self._actors, constant=True)
    awake = Property(bool, lambda self: self._awake, notify=awakeChanged)
    # escrevendo, arrastando, com ficha ou menu aberto: ninguém vai bicar
    quiet = Property(bool, lambda self: self._quiet, _set_quiet, notify=quietChanged)
    # janela escondida, preferências ou post-it por cima: tudo para onde está
    paused = Property(bool, lambda self: self._paused, _set_paused, notify=pausedChanged)
    # alguém voando: a máscara da janela abre inteira, para ele não sumir entre as folhas
    loose = Property(bool, lambda self: self._loose, notify=maskChanged)
    # as letras das tarefas bicadas ({id: 0–1}): vermelho com brilho de neon
    glows = Property("QVariantMap", lambda self: self._glows, notify=glowsChanged)

    @Slot(result="QVariantList")
    def maskRects(self) -> list:
        """[x, y, largura, altura] (canvas) em volta de cada corvo pousado."""
        return [list(r) for r in self._crow_rects()]

    # ---- quais tarefas têm corvo -----------------------------------------------------
    def _on_page(self, day: str) -> dict[str, dict]:
        items = [it for it in self._svc.day_items(day, google=False) if it.get("start_time")]
        return {task_key(it): it for it in items}

    @staticmethod
    def _end(it) -> int:
        s, e = span(it["start_time"], it.get("end_time")) or (0, MIN_PER_LINE)
        return e

    def _late(self, it, day: str) -> int:
        """Minutos desde que a tarefa acabou; negativo = ainda não passou da hora."""
        now = self._clock()
        return (now.date() - date.fromisoformat(day)).days * 1440 + now.hour * 60 + now.minute - self._end(it)

    @Slot(str)
    def showDay(self, iso: str) -> None:
        """A página aberta. Também é chamado quando só mudou algo nela."""
        if iso != self._day:
            self._day = iso
            self._soon.stop()
            self._page.start()

    @Slot()
    def reload(self) -> None:
        """Relê as tarefas: quem chega, quem festeja, quem vai embora."""
        if self._page.isActive():
            return                             # a página está virando: relê uma vez só, quando parar
        on = bool(self._prefs.get("crows"))
        day = self._day or self._clock().date().isoformat()
        turned, self._seen = bool(self._seen) and day != self._seen, day
        page = self._on_page(day) if on else {}
        late = {k: it for k, it in page.items() if not it["done"] and self._late(it, day) >= 0}
        idle = []
        for a in self._actors:
            if a.mind is None:
                continue
            if a.key in late:
                self._give(a, late[a.key], day)
                a.mind.stay()
            elif turned and not a.mind.leaving:
                idle.append(a)
            elif not a.mind.leaving:
                done = a.key in page and page[a.key]["done"]
                # muitas de uma vez: um festeja, os outros só vão embora
                party = done and not any(b.mind and b.mind.leaving for b in self._actors)
                (a.mind.finish if party else a.mind.dismiss)()
                if a.item_id in self._lights:
                    self._lights[a.item_id][0] = None              # apaga
        here = {a.key for a in self._actors if a.mind is not None and not a.mind.leaving}
        self._waiting = sorted((it for k, it in late.items() if k not in here), key=self._end)
        for a in idle:                         # mudou a página: quem já está aqui pega as tarefas dela
            if self._waiting:
                self._give(a, self._waiting.pop(0), day)
                self._show[a.key] = self._cfg["patienceS"]
            else:
                a.mind.dismiss()
        # acorda quando a próxima tarefa passar da hora (e, de vez em quando, pelo humor)
        ahead = [-self._late(it, day) for it in page.values() if not it["done"] and self._late(it, day) < 0]
        wait = REFRESH_MS * (5 if late else 60)
        if ahead:
            wait = min(wait, min(ahead) * 60_000 - self._clock().second * 1000 + 500)
        if on:
            self._next.start(max(1000, wait))
        else:
            self._next.stop()
        self._wake_up()
        if self._touched:
            self._touched = False
            self.stir()

    def _give(self, a, it, day):
        """Esta é a tarefa deste corvo."""
        a.key, a.item_id, a.start = task_key(it), it["id"], it["start_time"]
        a.late = self._late(it, day)
        a.mind.c.mood = self._mood(a.late)

    @Slot()
    def changed(self) -> None:
        """Algo mudou na agenda: relê uma vez só, depois do que estiver acontecendo."""
        self._soon.start()

    @Slot()
    def touched(self) -> None:
        """A pessoa mudou alguma coisa: relê e, com a lista já certa, é motivo para bicar."""
        self._touched = True
        self._soon.start()

    def _mood(self, late: int) -> float:
        a, b = self._cfg["moodMin"]
        return max(0.0, min(1.0, (late - a) / (b - a)))

    # ---- mostrar as tarefas atrasadas ---------------------------------------------------
    @Slot()
    def call(self) -> None:
        """A agenda acabou de aparecer: é quando a pessoa está olhando. Todos vão mostrar."""
        if self._prefs.get("crows") and not self._still:
            self._call.start()

    @Slot()
    def _begin(self):
        if self._show or self._page.isActive():          # já estão nisso
            return
        self.reload()
        for a in self._actors:
            if a.mind is not None and not a.mind.leaving:
                self._show[a.key] = self._cfg["patienceS"]
        self._wake_up()

    def _brisk(self) -> bool:
        """Muita gente: cada um bica depressa e dá lugar ao próximo."""
        return sum(a.mind is not None for a in self._actors) + len(self._waiting) > self._cfg["briskOver"]

    def _busy_at_tasks(self) -> list:
        return [a.mind.task for a in self._actors if a.mind is not None and a.mind.task is not None]

    def _place(self, a, pointer, air=False):
        """Onde este corvo pisa para bicar: ((x, y), lado). Vizinhos alternam: um pela caixa,
        outro pelo fim do texto. None = agora não dá; False = a tarefa não está à vista.
        air: vai bicar sem pousar, então o ponteiro pode estar mais perto."""
        box = self._box(a)
        if box is None:
            return False
        rows = sorted((b for b in self._actors if b.mind is not None and not b.mind.leaving),
                      key=lambda b: (b.start, b.key))
        sides = [(box, 1), (self._target_end, -1)]
        if a in rows and rows.index(a) % 2:
            sides.reverse()
        dx, dy = self._cfg["showApart"]
        taken = self._busy_at_tasks()
        for p, side in sides:
            tip = beak_tip((0, 0), side=side)
            x, y = p[0] - tip[0], p[1] - tip[1]
            near = p if air else (x, y - 30)
            if pointer and math.dist(pointer, near) < (CLEAR_AIR if air else CLEAR):
                continue
            if all(abs(x - q[0]) >= dx or abs(y - q[1]) >= dy for q in taken):
                return (x, y), side
        return None

    def _send(self, dt):
        """Quem ainda não mostrou a tarefa vai, um logo depois do outro."""
        self._stagger = max(0.0, self._stagger - dt)
        if not self._show or self._quiet or self._stagger > 0:
            return
        step = self._stagger = self._cfg["showStaggerMs"] / 1000
        who = {a.key: a for a in self._actors if a.mind is not None and not a.mind.leaving}
        self._show = {k: v for k, v in self._show.items() if k in who and v > 0}
        pointer, going = self._pointer_now(), len(self._busy_at_tasks())
        for a in sorted((who[k] for k in self._show), key=lambda a: (a.start, a.key)):
            m = a.mind
            if m.task is not None or m.order or not m.calm:          # já está indo, ou ocupado
                continue
            place = self._place(a, pointer)
            if not place:
                # não está à vista: desiste logo. O ponteiro ou outro corvo está ali: espera mais
                self._show[a.key] -= step * (6 if place is False else 0 if going else 1)
            elif going < self._cfg["showTogether"]:
                m.show(*place, m.c.foot, self._brisk())
                return

    def may_show(self) -> bool:
        return not self._quiet

    def may_attack(self, mind) -> bool:
        return not self._quiet and not any(
            a.mind is not None and a.mind is not mind and a.mind.name == "attack" for a in self._actors)

    def back(self, mind):
        """Depois de mostrar, volta para o mesmo lugar, se ainda estiver livre."""
        to, mind.back = mind.back, None
        m = self._pointer_now()
        if to and (m is None or math.hypot(m[0] - to[0], m[1] - to[1] + 30) > NEAR) and not any(
                abs(x - to[0]) < self._gap * .9 and abs(y - to[1]) < 60 for x, y in self._others(mind)):
            mind.spot = to
            return to
        return self.perch(mind, m)

    # ---- o ponteiro -------------------------------------------------------------------
    @Slot(float, float)
    def pointerMoved(self, x: float, y: float) -> None:
        """x, y no canvas (px lógicos)."""
        back, came = self._alone(), self._pointer is None
        self._pointer = (x / self._unit, y / self._unit)
        self._pointer_at = time.monotonic()
        if back:                                   # alguém voltou: o bando se anima de novo
            for a in self._actors:
                if a.mind is not None and a.mind.rest > 0:
                    a.mind.rest = min(a.mind.rest, self._rnd.uniform(1, 12))
            self._wake.stop()
            self._settle()
        if came:                                   # o ponteiro entrou na agenda
            self.stir()
        if self._awake or self._paused:
            return
        near = [a.mind for a in self._actors if a.mind is not None and a.mind.noticed(self._pointer)]
        if near:
            self._wake_up()
            for m in near:                         # acabou o descanso, faltasse quanto faltasse
                m.rest = 0.0
            self._settle()

    @Slot()
    def pointerLeft(self) -> None:
        self._pointer = None

    def _alone(self) -> bool:
        return time.monotonic() - self._pointer_at > ALONE_S

    def _pointer_now(self):
        if self._pointer is not None and time.monotonic() - self._pointer_at > POINTER_IDLE_S:
            return None
        return self._pointer

    # ---- os quadros --------------------------------------------------------------------
    @Slot(float)
    def frame(self, dt: float) -> None:
        dt = max(0.0, min(.05, dt))
        self._time += dt
        pointer = self._pointer_now()
        self._bring(dt)
        self._send(dt)
        for a in self._actors:
            m = a.mind
            if m is None:
                continue
            if m.advance(dt, pointer):
                self._listen(a)
                a.refresh()
            if m.gone:
                a.mind, a.key = None, ""
                a.refresh()
        self._shine()
        self._update_mask(dt)
        self._settle()

    def _bring(self, dt):
        """Os que faltam chegam um a um."""
        self._delay = max(0.0, self._delay - dt)
        if not self._waiting or self._delay > 0:
            return
        a = next((a for a in self._actors if a.mind is None), None)
        if a is None:                              # palco cheio: espera alguém ir embora
            return
        it = self._waiting.pop(0)
        rnd = random.Random(self._rnd.random())
        crow = Crow((0, 0), 0, rnd)
        crow.ceiling = float(self._cfg["ceiling"]) / self._unit
        crow.walls = (60.0, self._canvas[0] - 60)
        brisk = self._brisk()
        a.mind = Mind(crow, self, rnd, self._styles)
        self._give(a, it, self._seen)
        pointer = self._pointer_now()
        home = self.perch(a.mind, pointer)
        # quem chega passa primeiro na tarefa; se não couber agora, pousa e vai depois
        self._show[a.key] = self._cfg["patienceS"]
        free = not self._quiet and len(self._busy_at_tasks()) < self._cfg["showTogether"]
        place = self._place(a, pointer) if free else None
        if place:
            a.mind.show(*place, home, brisk, start=self._edge(place[0], coming=True))
        else:
            a.mind.arrive(self._edge(home, coming=True), home)
        self._delay = float(self._cfg["arriveGapMs"]) / 1000

    def still_life(self, peck: bool = False) -> None:
        """Para as fotos (--snapshot): todos já pousados e parados; com `peck`, quem tem a tarefa
        à vista (e cabe) está bicando, com as letras acesas."""
        self.reload()
        self._still = True
        self._call.stop()
        while self._waiting and any(a.mind is None for a in self._actors):
            self._delay = 0.0
            quiet, self._quiet = self._quiet, True          # direto para o poleiro
            self._bring(0)
            self._quiet = quiet
        self._show.clear()
        for a in self._actors:
            if a.mind is None:
                continue
            c = a.mind.c
            place = self._place(a, None) if peck else None
            foot = a.mind.spot
            if place:
                foot, side = place
                a.mind.task = foot
                c.pitch.x, c.head.x, c.dx.x, c.dy.x = PECK_POSE
                c.yaw = 0.0 if side > 0 else 180.0
                self._lights[a.item_id] = [math.inf, "forte", 1.0]     # acesas para sempre
            else:
                c.head.x = float(self._rnd.choice((-20, -14, -4)))
                c.front = self._rnd.random() < .25
                c.yaw = 0.0 if self._rnd.random() < .5 else 180.0
            c.foot = list(foot)
            r = c.rest()
            c.H, c.grounded = (r[0] + c.dx.x * c.side(), r[1] + c.dy.x), True
            a.mind.name, a.mind.rest, a.mind._gen = "idle", 1e9, None
            a.refresh()
        self._shine()
        self._loose = False
        self.maskChanged.emit()

    def _settle(self):
        """Alguém ainda se mexe? Senão, dorme até o próximo gesto."""
        minds = [a.mind for a in self._actors if a.mind is not None]
        busy = (any(m.rest <= 0 or m.order for m in minds) or bool(self._lights)
                or (bool(self._show) and not self._quiet and bool(minds))
                or self._loose_left > 0 or (bool(self._waiting) and any(a.mind is None for a in self._actors)))
        awake = busy and not self._paused
        if awake != self._awake:
            self._awake = awake
            if not awake:
                self._slept_at = time.monotonic()
            self.awakeChanged.emit()
        if awake or self._paused or not minds:
            self._wake.stop()
        elif not self._wake.isActive():
            self._wake.start(int(1000 * max(.05, min(3600, *(m.rest for m in minds)))))

    @Slot()
    def _wake_up(self):
        if self._paused or self._awake:
            return
        self._wake.stop()
        slept = time.monotonic() - self._slept_at
        self._slept_at = time.monotonic()
        self._time += slept
        for a in self._actors:
            if a.mind is not None:
                a.mind.clock += slept
                a.mind.rest -= slept
        self._settle()

    # ---- as letras acesas ----------------------------------------------------------------
    def _listen(self, a):
        """Cada bicada acende a tarefa dele."""
        ev = a.mind.c.events
        for name, _ in ev:
            if name in ("bate", "forte"):
                q = self._lights.setdefault(a.item_id, [0.0, "", 0.0])
                q[0], q[1] = self._time, name
                self._show.pop(a.key, None)
        ev.clear()

    def _shine(self):
        # com o bando mostrando as tarefas, as que já acenderam esperam as outras: no fim estão
        # todas acesas juntas. Começou a escrever, apagam no tempo normal
        together = not self._quiet and any(a.mind is not None and a.mind.task and a.mind.back for a in self._actors)
        for key, q in list(self._lights.items()):
            t0, name, v = q
            if t0 is None:                         # concluída com as letras acesas
                v = v - .1
            else:
                if together and name == "forte":
                    q[0] = t0 = max(t0, self._time)
                t = self._time - t0
                hold, fade = (self._cfg["neonHoldMs"] / 1000, self._cfg["neonFadeMs"] / 1000) if name == "forte" \
                    else (.45, .30)
                # a bicada fraca acende e baixa, sem apagar: nada pisca de todo aceso a apagado
                v = 1.0 if name == "forte" else .45 + .55 * max(0.0, 1 - max(0.0, t) / .22)
                if t > hold:
                    v *= 1 - (t - hold) / fade
            if v <= .02:
                del self._lights[key]
            else:
                q[2] = v
        self._set("_glows", {k: round(q[2] * 24) / 24 for k, q in self._lights.items()}, self.glowsChanged)

    # ---- a máscara da janela --------------------------------------------------------------
    def _crow_rects(self) -> list[tuple]:
        u = self._unit
        out = []
        for a in self._actors:
            if a.mind is not None and a.state is not None:
                x, y = a.mind.c.foot
                out.append((round((x - 84) * u), round((y - 104) * u), round(168 * u), round(122 * u)))
        return out

    def _update_mask(self, dt):
        loose = any(a.mind is not None and a.mind.name in (
            "fly", "swoop", "arrive", "party", "leave", "startle", "attack") for a in self._actors)
        self._loose_left = .3 if loose else max(0.0, self._loose_left - dt)
        loose = self._loose_left > 0
        rects = [] if loose else self._crow_rects()
        far = len(rects) != len(self._rects) or any(
            abs(p[0] - q[0]) > 10 or abs(p[1] - q[1]) > 10 for p, q in zip(rects, self._rects))
        if loose != self._loose or (not loose and far):
            self._loose, self._rects = loose, rects
            self.maskChanged.emit()

    # ---- o que cada corvo pergunta (Mind.world) ---------------------------------------------
    def _others(self, mind):
        for a in self._actors:
            m = a.mind
            if m is not None and m is not mind and not m.gone and not m.leaving:
                # quem foi mostrar a tarefa guarda o lugar; quem está voando conta onde vai pousar
                yield m.back or (m.spot if m.spot and m.name in ("fly", "arrive") else tuple(m.c.foot))

    def room(self, mind):
        x, y = mind.c.foot
        for x0, x1, py in self._perches:
            if abs(py - y) < 1 and x0 - 1 <= x <= x1 + 1:
                for ox, oy in self._others(mind):
                    if abs(oy - y) < 40:
                        if ox < x:
                            x0 = max(x0, min(x, ox + self._gap))
                        else:
                            x1 = min(x1, max(x, ox - self._gap))
                return x0, x1
        return x, x                    # na tarefa, ou num lugar que não existe mais

    def perch(self, mind, mouse):
        """Um lugar livre e longe do ponteiro; entre os bons, qualquer um."""
        others = list(self._others(mind))
        here = [q for q in (mind.c.foot if mind.c.H is not None else None, mind.home) if q]
        best = []
        for x0, x1, y in self._perches:
            n = max(1, int((x1 - x0) / 24))
            for i in range(n + 1):
                x = x0 + (x1 - x0) * i / n
                near = min((abs(ox - x) if abs(oy - y) < 60 else 999 for ox, oy in others), default=999)
                if near < self._gap:
                    continue
                away = ((x - mouse[0]) ** 2 + (y - 30 - mouse[1]) ** 2) ** .5 if mouse else 600
                if any((x - q[0]) ** 2 + (y - q[1]) ** 2 < 110 ** 2 for q in here):   # sempre outro lugar
                    continue
                best.append((min(away, 600) + self._rnd.uniform(0, 260), away, x, y))
        safe = [q for q in best if q[1] > 260] or best
        if not safe:                    # tudo ocupado: aperta com alguém, mas longe do ponteiro
            x0, x1, y = self._rnd.choice(self._perches)
            spot = (self._rnd.uniform(x0, x1), y)
        else:
            q = max(safe)
            spot = (q[2], q[3])
        mind.spot = spot
        return spot

    def _box(self, a):
        self._target = self._hidden = None
        self.targetAsked.emit(a.item_id)
        return self._target

    @Slot(float, float, float, float)
    def setTarget(self, x: float, y: float, end_x: float, end_y: float) -> None:
        """O meio da caixa da tarefa e o fim do texto dela (canvas)."""
        self._target = (x / self._unit, y / self._unit)
        self._target_end = (end_x / self._unit + self._cfg["endGap"], end_y / self._unit)

    @Slot(float, float)
    def setHidden(self, x: float, y: float) -> None:
        """A tarefa está fora da parte à vista: o ponto da beira da pauta do lado dela (canvas)."""
        self._hidden = (x / self._unit, y / self._unit)

    def target(self, mind, urgent):
        """O que ele vai bicar (Visit). None = agora não dá; False = não há o que mostrar."""
        a = next((a for a in self._actors if a.mind is mind), None)
        if a is None:
            return False
        if self._quiet or not urgent and len(self._busy_at_tasks()) >= self._cfg["stirTogether"]:
            return None
        if not urgent and self._time < self._hush:      # agora não, e nem depois: motivo velho não é motivo
            return False
        found = self._look_for(a, mind)
        if found:
            self._hush = self._time + self._cfg["stirGapMs"] / 1000 * self._rnd.uniform(.7, 1.3)
        return found

    def _look_for(self, a, mind):
        pointer = self._pointer_now()
        for air in (False, True):
            place = self._place(a, pointer, air)
            if place:
                (x, y), side = place
                tip = beak_tip((0, 0), side=side)
                mind.spot = None
                return Visit((x + tip[0], y + tip[1]), side, (x, y), abs(self._target_end[0] - self._target[0]),
                             air=air)
        return self._at_the_edge(mind, pointer) if place is False else None

    def _at_the_edge(self, mind, pointer):
        """Rolada para fora: ele bica a beira da pauta, em cima ou embaixo, onde a tarefa está."""
        if self._hidden is None:
            return False
        x0, y0 = self._hidden
        dx, dy = self._cfg["showApart"]
        taken = self._busy_at_tasks()
        for k in (0, 1, -1, 2, -2):
            x = x0 + k * dx * 1.5
            side = 1 if mind.c.foot[0] < x else -1
            tip = beak_tip((0, 0), side=side)
            foot = x - tip[0], y0 - tip[1]
            if pointer and math.dist(pointer, (x, y0)) < CLEAR_AIR:
                continue
            if all(abs(foot[0] - q[0]) >= dx or abs(foot[1] - q[1]) >= dy for q in taken):
                mind.spot = None
                return Visit((x, y0), side, foot, seen=False, air=True)
        return None

    @Slot()
    def stir(self) -> None:
        """Aconteceu alguma coisa na agenda (clicou, salvou, rolou, voltou): é motivo para um deles
        ir lembrar da tarefa. Vai quem está há mais tempo sem bicar."""
        self._stir_later = self._quiet or self._paused
        if self._stir_later or self._still or self._show or self._call.isActive():
            return
        self._wake_up()                             # acerta o relógio de quem dormia
        if self._time < self._hush:
            return
        ready = [m for m in (a.mind for a in self._actors if a.mind is not None)
                 if m.calm and not m.order and m.task is None and m.since("peck") > AGAIN_S]
        if ready:
            max(ready, key=lambda m: m.since("peck")).visit()
            self._settle()

    def pace(self) -> float:
        """Os gestos de espera são divididos: sete corvos juntos se mexem pouco mais que um. Sem
        ninguém por perto, quase param (cada gesto liga o relógio dos quadros)."""
        n = sum(a.mind is not None for a in self._actors)
        return (1 + .9 * max(0, n - 1)) * (6 if self._alone() else 1)

    def way_out(self, mind):
        return self._edge(mind.c.foot)

    def _edge(self, at, coming=False):
        """Um ponto no ar, na beira da janela ou no vão entre as folhas, para sumir ou surgir."""
        w, h = self._canvas
        xs = [q for q in (x * w for x in self._cfg["exits"]) if abs(q - at[0]) > 190]
        x = self._rnd.choice(xs) if coming else min(xs, key=lambda q: abs(q - at[0]))
        y = at[1] - self._rnd.uniform(90, 190)
        return x, max(self._cfg["ceiling"] / self._unit + 20, min(h * .85, y))
