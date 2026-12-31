"""O post-it "Quer suas tarefas em todo lugar?" (primeira vez) na janela de verdade (offscreen), com
mouse e teclado simulados e sem rede. Num processo próprio (test_sync_speed.py), como o sync_check.py.
CONNECT_SHOTS=<pasta> grava fotos."""
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
tmp = tempfile.TemporaryDirectory()
os.environ.update(AGENDA_HOME=tmp.name, AGENDA_GOOGLE_CLIENT="", QT_QPA_PLATFORM="offscreen")

from datetime import date, datetime  # noqa: E402

from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import qmlContext  # noqa: E402
from PySide6.QtQuick import QQuickItem  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from agenda import gcal  # noqa: E402
from agenda.data import Repository  # noqa: E402
from agenda.service import AgendaService  # noqa: E402

DB = str(Path(tmp.name) / "t.db")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
fails = []


def check(name, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FALHA"), name, "" if ok else f": {got!r} != {want!r}", flush=True)
    if not ok:
        fails.append(name)


AgendaService(Repository(DB)).add(date.today().isoformat(), "Café", "07:00")


def script():
    win = next(w for w in QGuiApplication.topLevelWindows() if w.title() == "Corvus Agenda")
    wait = lambda ms=80: QTest.qWait(ms)  # noqa: E731
    page, note = win.findChild(QQuickItem, "agendaPage"), win.findChild(QQuickItem, "connectNote")
    card = win.findChild(QQuickItem, "connectNoteCard")
    settings = win.findChild(QQuickItem, "settingsPage")
    ctx, found = qmlContext(win), {}
    while ctx:
        for n in ("google", "shell"):
            found[n] = found.get(n) or ctx.contextProperty(n)
        ctx = ctx.parentContext()
    google, shell = found["google"], found["shell"]
    google.invites = True                    # com --db fica desligado
    auth, repo = google._auth, google._repo
    auth.configured = lambda: True

    # um login e um ciclo de mentira, que esperam o teste mandar
    gate, back = threading.Event(), {"login": "", "sync": ""}

    def authorize(cancel=None, **_):
        while not gate.wait(0.02):
            if cancel and cancel.is_set():
                raise gcal.GoogleError("Autorização cancelada.")
        gate.clear()
        if back["login"]:
            raise gcal.GoogleError(back["login"])
        auth._save({"access_token": "x", "refresh_token": "y", "expires_in": 3600,
                    "scope": back.get("scope", gcal.SCOPE)})

    def cycle(r, slow, choice=None):
        google._sending.emit(11, 45)
        gate.wait(10); gate.clear()
        if back["sync"]:
            raise gcal.Offline(back["sync"])
        if back.get("choice") and not choice:
            r.g_set_meta("needs_choice", "3")
        else:
            r.g_set_meta("needs_choice", None)
            r.g_set_meta("own_calendar", "minha@group.calendar.google.com")
            r.g_set_meta("last_two_way", datetime.now().isoformat(timespec="seconds"))
        google._changed_data = True
        return {}
    auth.authorize, google._cycle = authorize, cycle

    def item(name):
        def walk(it):
            yield it
            for c in it.childItems():
                yield from walk(c)
        t0 = time.monotonic()                # com a máquina ocupada, a peça pode demorar a aparecer
        while True:
            found = next((i for i in walk(win.contentItem()) if i.objectName() == name and i.isVisible()), None)
            if found or time.monotonic() - t0 > 4:
                assert found, name
                return found
            wait(20)

    def click(it, dx=None, dy=None):
        p = it.mapToScene(QPointF(it.width() / 2 if dx is None else dx, it.height() / 2 if dy is None else dy)).toPoint()
        QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, p); wait(120)

    def until(step):
        t0 = time.monotonic()
        while note.property("step") != step and time.monotonic() - t0 < 6:
            wait(20)
        wait(120)
        return note.property("step")

    def state():
        return note.property("shown"), note.property("step")

    def text():
        return item("connectText").property("text")

    def fits():                              # cabe na janela e entra na máscara
        a, b = card.mapToScene(QPointF(4, 4)).toPoint(), card.mapToScene(QPointF(card.width() - 4, card.height() - 4)).toPoint()
        r = shell.mask_region()
        return r.contains(a) and r.contains(b) and win.width() >= b.x() and win.height() >= b.y()

    def shot(name):
        if os.environ.get("CONNECT_SHOTS"):
            wait(250)
            win.grabWindow().save(str(Path(os.environ["CONNECT_SHOTS"]) / name))

    def reopen():
        win.hide(); wait(); win.show(); wait(200)

    # 1. abriu sem conta: pergunta sozinha
    wait(1300)
    check("abriu sem conta: pergunta", state(), (True, "ask"))
    check("diz que fica só aqui", "só neste computador" in text())
    check("cabe na janela e na máscara", fits())
    check("a folha embranquece", page.property("veil") > 0)
    shot("pergunta.png")
    QTest.keyClick(win, Qt.Key_Escape); wait(200)
    check("Esc fecha, e não é resposta", (state()[0], repo.g_meta("invite_answered")), (False, None))
    reopen()
    check("na próxima abertura, pergunta de novo", state(), (True, "ask"))
    # 2. conectar, desistir no navegador
    click(item("connect.connect"))
    check("abriu o navegador", (until("browser"), google.property("busy")), ("browser", "connect"))
    click(page, 60, 900)
    check("esperando o navegador, clicar fora não fecha", state(), (True, "browser"))
    shot("navegador.png")
    click(item("connect.cancel"))
    check("cancelou: volta à pergunta, sem falar em erro", until("ask"), "ask")
    # 3. deu errado
    back["login"] = "O Google recusou a autorização."
    click(item("connect.connect")); gate.set()
    check("deu errado: diz o que foi", (until("failed"), "recusou" in text()), ("failed", True))
    check("e oferece tentar de novo", item("connect.connect").property("text"), "tentar de novo")
    check("continua cabendo", fits())
    shot("falhou.png")
    # 4. deu certo
    back["login"] = ""
    click(item("connect.connect")); gate.set()
    check("conta conectada, trazendo as tarefas", until("loading"), "loading")
    check("com a conta do envio", "enviando 12 de 45" in text())
    shot("trazendo.png")
    gate.set()
    check("pronto", until("done"), "done")
    shot("pronto.png")
    QTest.keyClick(win, Qt.Key_Return); wait(200)
    check("começar fecha", state()[0], False)
    reopen()
    gate.set(); wait(300)
    check("conectado: não pergunta mais", state()[0], False)
    # 5. fechou enquanto trazia: volta sozinho se faltar uma decisão

    def fresh():                             # como quem nunca conectou
        gate.set(); wait(200); gate.clear()
        auth.token_path.unlink(missing_ok=True)
        for k in ("own_calendar", "last_own", "last_two_way", "needs_choice", "invite_answered"):
            repo.g_set_meta(k, None)
        google._error = ""
        google.reload(); wait(); reopen()
    fresh()
    check("de novo do começo", state(), (True, "ask"))
    back["choice"] = True
    click(item("connect.connect")); gate.set(); until("loading")
    click(item("connect.close"))
    check("usar a agenda enquanto isso", state()[0], False)
    gate.set(); until("choice")
    check("falta decidir: volta", (state(), "3 tarefas que não estão" in text()), ((True, "choice"), True))
    shot("decidir.png")
    click(item("connect.settings")); wait(300)
    check("escolher leva à aba", (page.property("settingsOpen"), settings.property("tab"), state()[0]), (True, 3, False))
    check("com os dois botões", item("googleMerge").isVisible() and item("googleDiscard").isVisible())
    page.setProperty("settingsOpen", False); wait(200)
    back["choice"] = False
    # 6. só deixou ler
    fresh()
    back["scope"] = gcal.READ_SCOPE
    click(item("connect.connect")); gate.set(); until("loading"); gate.set()
    check("faltou uma permissão: pede de novo", (until("readonly"), item("connect.connect").property("text")),
          ("readonly", "conectar de novo"))
    shot("permissao.png")
    back.pop("scope")
    # 7. conectou e a rede caiu
    fresh()
    back["sync"] = "Sem conexão com o Google."
    click(item("connect.connect")); gate.set(); until("loading"); gate.set()
    check("conectou sem sincronizar: não diz que está pronto", (until("trouble"), "fica guardado aqui" in text()),
          ("trouble", True))
    shot("sem_rede.png")
    back["sync"] = ""
    click(item("connect.sync")); gate.set()
    check("tentar de novo resolve", until("done"), "done")
    click(item("connect.close"))
    # 8. agora não é agora não
    fresh()
    click(item("connect.later"))
    check("agora não: fecha e lembra", (state()[0], repo.g_meta("invite_answered")), (False, "1"))
    reopen()
    check("não insiste", state()[0], False)
    # 9. não atropela quem está fazendo outra coisa
    repo.g_set_meta("invite_answered", None)
    page.setProperty("settingsOpen", True); wait(); google.invite(); wait()
    check("nas preferências não abre", state()[0], False)
    page.setProperty("settingsOpen", False); wait()


def fake_exec(*_):
    try:
        script()
    except Exception:
        import traceback
        traceback.print_exc()
        fails.append("exceção")
    return 1 if fails else 0


QApplication.exec = fake_exec
import main  # noqa: E402

sys.argv = ["main.py", "--db", DB, "--scale", os.environ.get("CONNECT_SCALE", "1.0"), "--software"]
code = main.main()
sys.stdout.flush(); sys.stderr.flush()
os._exit(1 if fails or code else 0)
