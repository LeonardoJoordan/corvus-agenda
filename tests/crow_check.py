"""Os corvos na janela de verdade (offscreen), com mouse simulado. Roda num processo próprio
(test_crow.py). Com CROW_SHOTS=<pasta>, grava uma folha de fotos de cada cena."""
import os
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = tempfile.TemporaryDirectory()
os.environ.update(AGENDA_HOME=tmp.name, AGENDA_GOOGLE_CLIENT="", QT_QPA_PLATFORM="offscreen")

from PySide6.QtCore import Q_ARG, QMetaObject, QObject, QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtQml import QQmlEngine  # noqa: E402
from PySide6.QtQuick import QQuickItem  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from agenda.data import Repository  # noqa: E402
from agenda.paperkit.crow import mind, moves  # noqa: E402
from agenda.service import AgendaService  # noqa: E402

DB = str(Path(tmp.name) / "t.db")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
DAY = date.today().isoformat()
BEFORE = (date.today() - timedelta(days=1)).isoformat()
AFTER = (date.today() + timedelta(days=1)).isoformat()
SHOTS = os.environ.get("CROW_SHOTS")
SPEED = 6
PECKS = {"peck", "swoop"}                    # pousado na tarefa ou no ar, por cima dela
fails = []


def check(name, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FALHA"), name, "" if ok else f": {got!r} != {want!r}", flush=True)
    if not ok:
        fails.append(name)
        why()


def why():
    """O estado do bando, para entender uma falha."""
    crows = context(next(w for w in QGuiApplication.topLevelWindows() if w.title() == "Corvus Agenda"), "crows")
    print("    ", {"quiet": crows.quiet, "paused": crows.paused, "awake": crows.awake, "loose": crows.loose, "show": crows._show})
    for a in crows._actors:
        if a.mind is not None:
            m = a.mind
            print("    ", a.item_id[:6], m.name, m.order, "task" if m.task else "", round(m.rest, 1), round(m.clock, 1), m.log[-5:])


def seed():
    svc = AgendaService(Repository(DB))
    return {"fotos": svc.add(DAY, "Enviar as fotos do jogo", "10:00"),
            "aula": svc.add(DAY, "Estudar para a prova", "11:00", "12:30"),
            "agora": svc.add(DAY, "Já começou, ainda não acabou", "13:50"),
            "depois": svc.add(DAY, "Mais tarde", "18:00"),
            "ontem": svc.add(BEFORE, "Levar o carro na oficina", "09:00"),
            "ontem2": svc.add(BEFORE, "Pagar o boleto", "09:30")}


def context(win, name):
    return QQmlEngine.contextForObject(win).contextProperty(name)


def script():
    win = next(w for w in QGuiApplication.topLevelWindows() if w.title() == "Corvus Agenda")
    svc = AgendaService(Repository(DB))
    crows, agenda, shell = (context(win, n) for n in ("crows", "agenda", "shell"))
    page = win.findChild(QQuickItem, "agendaPage")
    now = [14, 0]
    crows._clock = lambda: datetime.combine(date.today(), datetime.min.time()).replace(hour=now[0], minute=now[1])
    crows.reload()
    s = shell.scale
    here = lambda: [a for a in crows._actors if a.mind is not None]  # noqa: E731
    calm = lambda: bool(here()) and all(a.mind.calm for a in here()) and not crows.loose  # noqa: E731
    wait = QTest.qWait

    def until(cond, ms=12000, each=None):
        """Espera até 2,5 × `ms` do tempo dos corvos, que aqui corre SPEED vezes mais depressa. A folga:
        por qualquer motivo eles saem para bicar, e só depois fazem o que se espera aqui."""
        for _ in range(ms * 5 // (2 * 16 * SPEED)):
            if cond():
                return True
            wait(4)
            for _ in range(SPEED):
                if crows.awake:
                    crows.frame(.016)
                if each:
                    each()
            if not crows.awake:
                crows._slept_at -= .016 * SPEED          # o sono também corre
                if crows._wake.isActive() and any(a.mind.rest < time.monotonic() - crows._slept_at for a in here()):
                    crows._wake_up()
        return bool(cond())

    def spot(a):
        """Onde o corvo está, em pixels da janela."""
        x, y = a.mind.c.foot
        return QPointF(x * a.unit * s, (y - 30) * a.unit * s)

    def go(p):
        QTest.mouseMove(win, QPoint(round(p.x()), round(p.y())))

    def film(name, cond, ms=9000, every=6, box=None, cols=8, each=None):
        """Fotos de `box` enquanto a cena corre."""
        shots, n = [], [0]

        def snap():
            if each:
                each()
            n[0] += 1
            if SHOTS and n[0] % every == 0 and len(shots) < 64:
                shots.append(win.grabWindow().copy(*(box or (0, 0, win.width(), win.height()))))
        ok = until(cond, ms, snap)
        if shots:
            w, h = shots[0].width(), shots[0].height()
            sheet = QImage(w * cols, h * -(-len(shots) // cols), QImage.Format_RGB32)
            sheet.fill(0xFF6B7A86)
            p = QPainter(sheet)
            for i, im in enumerate(shots):
                p.drawImage(i % cols * w, i // cols * h, im)
            p.end()
            sheet.save(str(Path(SHOTS) / f"{name}.png"))
        return ok

    shown = []                                  # quem bicou a tarefa, e se era a dele

    def pecking():
        for b in here():
            if b.mind.name in PECKS and b.item_id not in shown:
                shown.append(b.item_id)

    # 1. um corvo por tarefa que passou da hora (a de 13:50 vale até 14:20); chegam já bicando
    check("chegam voando", until(lambda: crows.loose, 3000))
    check("dois corvos, pousados", film("chegada", lambda: len(here()) == 2 and calm() and not crows._show, 20000, 14,
                                        cols=6, each=pecking))
    check("passaram antes nas tarefas", set(shown), {ids["fotos"], ids["aula"]})
    check("são das duas atrasadas", {a.item_id for a in here()}, {ids["fotos"], ids["aula"]})
    check("quieto, o relógio dos quadros para", until(lambda: not crows.awake, 9000))

    # 2. o mouse chega perto: ele voa, bica a tarefa dele e as letras acendem
    a = here()[0]
    p = spot(a)
    home = tuple(a.mind.c.foot)
    seen = {"lit": "", "glow": 0.0, "near": 1e9, "names": set()}

    def watch():
        for b in here():
            q = spot(b)
            m = crows._pointer
            if m:
                seen["near"] = min(seen["near"], ((q.x() - m[0] * b.unit * s) ** 2
                                                  + (q.y() - m[1] * b.unit * s) ** 2) ** .5)
            seen["names"].add(b.mind.name)
        for key, v in crows.glows.items():
            if v > seen["glow"]:
                seen["glow"], seen["lit"] = v, key

    start = QPointF(p.x() + (150 if p.x() < 600 * s else -150) * s, p.y() + 150 * s)
    go(start)
    wait(60)
    for i in range(1, 9):                       # rápido, direto para ele
        go(QPointF(start.x() + (p.x() - start.x()) * i / 9, start.y() + (p.y() - start.y()) * i / 9))
        wait(12)
        watch()
    away = [False]

    def leave_it():                             # voou: o mouse sai (podia estar ao lado da tarefa)
        watch()
        if not away[0] and a.mind.name == "fly" and not a.mind.c.grounded:
            away[0] = True
            go(QPointF(640 * s, 930 * s))
    ok = film("bicada", lambda: PECKS & seen["names"] and calm() and tuple(a.mind.c.foot) != home, 26000, 16,
              cols=6, each=leave_it)
    if not ok:
        print("  ", a.item_id, a.mind.name, home, a.mind.c.foot, seen, [(x.item_id[:4], x.mind.name, x.mind.log) for x in here()])
    check("voou, bicou e pousou em outro lugar", ok)
    check("as letras acenderam", (seen["lit"] in (ids["fotos"], ids["aula"]), seen["glow"]), (True, 1.0))
    check("o mouse não alcançou nenhum", seen["near"] > 20 * s)
    check("as letras apagam sozinhas", until(lambda: not crows.glows, 6000))

    # 3. espantar não resolve; concluir, sim: festeja e vai embora
    go(QPointF(620 * s, 600 * s))
    b = next(x for x in here() if x.item_id == ids["fotos"])
    agenda.setDone(ids["fotos"], True)
    check("festeja", until(lambda: b.mind is not None and b.mind.name == "party", 9000))
    check("e vai embora", film("festa", lambda: b.mind is None, 12000, 16, cols=6))
    check("sobrou o da outra", [x.item_id for x in here()], [ids["aula"]])
    agenda.setDone(ids["fotos"], False)
    check("desmarcou: volta", until(lambda: len(here()) == 2 and calm() and not crows._show, 20000))

    # 4. adiar ou apagar: vai embora sem festa
    c = next(x for x in here() if x.item_id == ids["aula"])
    names = set()
    agenda.setItemTimes(ids["aula"], 15 * 60, 16 * 60)
    until(lambda: c.mind is None, 9000, lambda: c.mind and names.add(c.mind.name))
    check("adiada: vai embora sem festa", (c.mind is None, "party" in names), (True, False))

    # 5. o tempo passa: a próxima tarefa ganha o seu
    now[:] = [14, 21]
    crows.reload()
    check("a das 13:50 passou da hora", until(lambda: {x.item_id for x in here()} == {ids["fotos"], ids["agora"]}, 6000))
    until(calm, 6000)

    # 6. escrevendo, ninguém bica; nas preferências, somem; desligado, vão embora
    go(QPointF(620 * s, 600 * s))
    page.setProperty("settingsOpen", True)
    wait(400)
    flock = win.findChild(QQuickItem, "flock")
    check("nas preferências, somem e param", (flock.isVisible(), crows.awake), (False, False))
    page.setProperty("settingsOpen", False)
    wait(300)
    check("voltam", flock.isVisible())
    # fechar e abrir: todos vão mostrar a tarefa e voltam para o mesmo lugar
    hop, moves.HOP, urge, mind.URGE = moves.HOP, 1e9, mind.URGE, 0       # sem os gestos de quem espera
    until(lambda: calm() and not crows._show and all(x.mind.rest > 0 for x in here()), 30000)
    homes = {x.key: tuple(x.mind.c.foot) for x in here()}
    shell.toggleVisible()
    wait(300)
    check("escondida, param", crows.awake, False)
    shell.toggleVisible()
    wait(int(crows._cfg["showAfterMs"]) + 150)             # este relógio é o de verdade
    shown.clear()
    check("abriu: todos vão", film("abriu", lambda: len(shown) == 2, 20000, 10, cols=4, each=pecking))
    check("são os das atrasadas", set(shown), {ids["fotos"], ids["agora"]})
    check("acabou", until(lambda: calm() and not crows._show, 20000))
    check("e voltam para o lugar", {x.key: tuple(x.mind.c.foot) for x in here()}, homes)
    moves.HOP, mind.URGE = hop, urge

    # anotou algo e fechou com o cursor na linha: ao abrir, isso não é estar escrevendo
    field = lambda: win.activeFocusItem() is not None and win.activeFocusItem().property("cursorPosition") is not None  # noqa: E731
    line = page.property("firstLineY") + 30.5 * page.property("pitch")         # 21:00, livre
    at = page.mapToScene(QPointF(400, line))
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, QPoint(round(at.x()), round(at.y())))
    wait(100)
    check("com o cursor numa linha, contam como escrevendo", (field(), crows.quiet), (True, True))
    shell.toggleVisible()
    wait(300)
    shell.toggleVisible()
    wait(int(crows._cfg["showAfterMs"]) + 150)
    shown.clear()
    check("abriu com o cursor esquecido: vão do mesmo jeito",
          (until(lambda: len(shown) == 2, 20000, pecking), field()), (True, True))
    check("acabou de novo", until(lambda: calm() and not crows._show, 20000))
    QTest.keyClick(win, Qt.Key_L)
    check("digitou: ninguém bica", crows.quiet)
    wait(4300)                                             # theme crow.writeIdleMs
    check("parou de digitar: já podem", (crows.quiet, field()), (False, True))
    QTest.keyClick(win, Qt.Key_Backspace)
    QTest.keyClick(win, Qt.Key_Escape)
    wait(200)

    # espantado vezes demais: fica bravo, bica o ponteiro e só então voa
    go(QPointF(620 * s, 900 * s))
    until(lambda: calm() and not crows.glows and not crows.quiet, 40000)
    a = here()[0]
    a.mind._bothers, a.mind._bothered = 9, a.mind.clock
    pecks, seen = [], {"anger": 0.0, "lit": False, "names": []}
    listen = crows._listen

    def hear(b):
        pecks.extend(n for n, _ in b.mind.c.events if n == "ponteiro")
        listen(b)
    crows._listen = hear

    def angry():
        if a.mind.name == "attack":
            seen["anger"] = max(seen["anger"], a.state.anger)
            seen["lit"] |= bool(crows.glows)
        if not seen["names"] or seen["names"][-1] != a.mind.name:
            seen["names"].append(a.mind.name)
    q = spot(a)
    side = 1 if q.x() < 600 * s else -1
    go(QPointF(q.x() + side * 52 * s, q.y() + 4 * s))
    x0, y0 = max(0, round(q.x() - 170 * s)), max(0, round(q.y() - 150 * s))
    check("espantado demais, ataca", film("ataque", lambda: "attack" in seen["names"] and a.mind.name != "attack", 9000, 3,
                                          box=(x0, y0, round(340 * s), round(300 * s)), each=angry))
    check("bravo, com 2 ou 3 bicadas no ponteiro", (seen["anger"] > .95, len(pecks) in (2, 3)), (True, True))
    check("isso não acende tarefa nenhuma", seen["lit"], False)
    go(QPointF(620 * s, 900 * s))
    # com o ponteiro perto da tarefa, ele foge primeiro e bica depois (~21 s); quieto, dá pulinhos
    ok = until(lambda: calm() and a.mind.c.grounded, 40000)
    check("depois voa e pousa", (ok, a.mind.c.grounded, "fly" in [n for _, n in a.mind.log[-3:]] or a.mind.log[-3:]), (True,) * 3)
    crows._listen = listen

    # cada página com os seus: ontem, o que ficou por fazer; amanhã, ninguém
    agenda.selectDate(BEFORE)
    wait(int(crows._cfg["pageAfterMs"]) + 100)
    shown.clear()
    check("ontem: os corvos vão para as tarefas de lá",
          film("ontem", lambda: len(shown) == 2 and calm() and not crows._show, 25000, 12, cols=6, each=pecking))
    check("as duas que ficaram", set(shown), {ids["ontem"], ids["ontem2"]})
    agenda.selectDate(AFTER)
    wait(int(crows._cfg["pageAfterMs"]) + 100)
    check("amanhã: nenhum corvo", until(lambda: not here(), 12000))
    agenda.goToday()
    wait(int(crows._cfg["pageAfterMs"]) + 100)
    check("de volta a hoje, eles voltam", until(lambda: len(here()) == 2 and calm() and not crows._show, 25000))

    # com um post-it aberto, embranquecem com as folhas e param
    veils = lambda: {round(c.property("veil"), 2) for c in flock.childItems() if c.property("veil") is not None}  # noqa: E731
    nudge = win.findChild(QObject, "nudge")
    QMetaObject.invokeMethod(nudge, "open", Q_ARG("QVariant", "Psiu"))
    wait(400)
    check("post-it aberto: embranquecem e param", (veils(), crows.awake), ({.5}, False))
    QMetaObject.invokeMethod(nudge, "close")
    wait(400)
    check("fechado, voltam à cor", veils(), {0.0})
    prefs = context(win, "prefs")
    prefs.crows = False
    check("desligados nas preferências, vão embora", until(lambda: not here(), 9000))
    prefs.crows = True
    check("ligados, voltam", until(lambda: len(here()) == 2 and calm() and not crows._show, 20000))

    # 7. a máscara: aberta com alguém voando, justa com todos pousados
    until(calm, 9000)
    region = shell.mask_region()
    check("o vão entre as folhas deixa o clique passar", region.contains(QPoint(round(800 * s), round(600 * s))), False)
    for x in here():
        q = spot(x)
        check("o corvo pousado cabe na máscara", region.contains(QPoint(round(q.x()), round(q.y()))))
    # 8. rolada para fora da pauta: ele vai bicar a beira do lado dela, sem acender nada
    prefs.fontSize = 24
    wait(300)
    page.setProperty("scrollY", page.property("maxScroll"))
    wait(500)
    x = next(x for x in here() if x.item_id == ids["fotos"])
    check("a tarefa rolou para fora, por cima", (page.property("maxScroll") > 0, crows._box(x), crows._hidden is not None
          and round(crows._hidden[1] * x.unit)), (True, None, round(page.mapToScene(QPointF(0, page.property("firstLineY"))).y() / s)))
    until(lambda: calm() and not crows.glows and x.mind.since("peck") > 7, 20000)
    x.mind.visit()
    check("bica a beira da pauta", until(lambda: x.mind.name == "swoop", 9000))
    check("sem acender letras", (until(calm, 9000), crows.glows), (True, {}))
    if fails:
        for x in here():
            print(x.item_id, x.mind.name, x.mind.log[-12:])
        print("falhas:", fails)
    return 1 if fails else 0


ids = seed()
sys.argv = ["main.py", "--db", DB, "--scale", "0.8"]
import main as app_main  # noqa: E402

code = [1]
QApplication.exec = staticmethod(lambda *a: code.__setitem__(0, script()) or code[0])
app_main.main()
sys.stdout.flush()
os._exit(code[0])
