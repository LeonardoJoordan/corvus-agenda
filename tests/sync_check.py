"""O marcador "sem sincronizar" (neon), a pergunta dele e a sincronização ao abrir, na janela
de verdade (offscreen), com mouse simulado e sem rede. Num processo próprio (test_sync_alarm.py),
como o drag_check.py. SYNC_SHOTS=<pasta> grava fotos."""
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

from PySide6.QtCore import QObject, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import qmlContext  # noqa: E402
from PySide6.QtQuick import QQuickItem  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from agenda import gcal  # noqa: E402
from agenda.data import Repository  # noqa: E402
from agenda.gsync import GoogleSync  # noqa: E402
from agenda.paperkit import items as kit  # noqa: E402
from agenda.service import AgendaService  # noqa: E402

DB = str(Path(tmp.name) / "t.db")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
fails = []
painted = []
_draw = kit.NeonGlyph.draw
kit.NeonGlyph.draw = lambda self, p, t: (painted.append(1), _draw(self, p, t))[1]


def check(name, got, want=True):
    ok = got == want
    print(("ok   " if ok else "FALHA"), name, "" if ok else f": {got!r} != {want!r}", flush=True)
    if not ok:
        fails.append(name)


repo = Repository(DB)
svc = AgendaService(repo)
DAY = date.today()
svc.add(DAY.isoformat(), "Café", "07:00")
svc.add((DAY - timedelta(days=1)).isoformat(), "Ligar para o encanador", "10:00")
# como fica o banco de quem estava sincronizando e perdeu a autorização (o app apaga o token)
repo.g_set_meta("own_calendar", "minha@group.calendar.google.com")
repo.g_set_meta("last_own", "minha@group.calendar.google.com")
repo.g_set_meta("last_two_way", (datetime.now() - timedelta(days=3)).isoformat(timespec="seconds"))


def script():
    win = next(w for w in QGuiApplication.topLevelWindows() if w.title() == "Corvus Agenda")
    wait = lambda ms=80: QTest.qWait(ms)  # noqa: E731
    wait(300)
    page = win.findChild(QQuickItem, "agendaPage")
    flag, lit = win.findChild(QQuickItem, "syncFlag"), win.findChild(QQuickItem, "syncLit")
    timer = win.findChild(QObject, "syncBlinkTimer")
    ask, card = win.findChild(QQuickItem, "syncAsk"), win.findChild(QQuickItem, "syncAskCard")
    settings = win.findChild(QQuickItem, "settingsPage")
    ctx, found = qmlContext(win), {}
    while ctx:
        for n in ("google", "shell"):
            found[n] = found.get(n) or ctx.contextProperty(n)
        ctx = ctx.parentContext()
    google, shell = found["google"], found["shell"]

    def item(name):
        def walk(it):
            yield it
            for c in it.childItems():
                yield from walk(c)
        return next(i for i in walk(win.contentItem()) if i.objectName() == name and i.isVisible())

    def click(it, dx=None, dy=None):
        p = it.mapToScene(QPointF(it.width() / 2 if dx is None else dx, it.height() / 2 if dy is None else dy)).toPoint()
        QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, p); wait()
        QTest.mouseMove(win, page.mapToScene(QPointF(300, 700)).toPoint()); wait(120)

    def settle():                    # a thread da sincronização terminou
        t0 = time.monotonic()
        while google.property("busy") and time.monotonic() - t0 < 15:
            wait(30)
        wait(150)

    def shot(name):
        if os.environ.get("SYNC_SHOTS"):
            wait(250)
            win.grabWindow().save(str(Path(os.environ["SYNC_SHOTS"]) / name))

    def in_mask(it):
        r = shell.mask_region()
        return r.contains(it.mapToScene(QPointF(2, 2)).toPoint())

    # 1. caiu: aparece do outro lado, dentro da máscara, e pisca sem repintar
    check("caiu: o marcador aparece", (google.property("alarm"), flag.isVisible()), ("login", True))
    pend = win.findChild(QQuickItem, "pendingFlag")
    check("espelhado com o das pendentes", (pend.isVisible(), pend.x(), pend.y()),
          (True, page.width() - flag.x() - flag.width(), flag.y()))
    check("entra na máscara (metade fica fora da folha)", in_mask(flag))
    check("pisca", timer.property("running"))
    win.grabWindow()
    seen, n = [], None
    t0 = time.monotonic()
    while time.monotonic() - t0 < 6:
        wait(15)
        if not seen or seen[-1][1] != lit.isVisible():
            seen.append((time.monotonic(), lit.isVisible()))
        if n is None and len(seen) > 6:                    # já deu uma volta inteira
            win.grabWindow(); n = len(painted)
    check("liga e desliga", len(seen) >= 8)
    ups = [t for t, on in seen if on]
    check("no máximo 3 piscadas por segundo", max(sum(1 for u in ups if t <= u < t + 1) for t in ups) <= 3)
    check("piscar não repinta", len(painted), n)
    while not lit.isVisible() or timer.property("interval") < 1000:
        wait(10)
    shot("aceso.png")
    # 2. escondida não pisca; reaparecer sincroniza (só com a conta conectada: aqui conta os pedidos)
    calls = []
    google._sync = lambda slow, quiet=False: calls.append((slow, quiet))
    win.hide(); wait()
    check("escondida: não pisca", timer.property("running"), False)
    check("escondida, pergunta a cada 2 min", google._timer.interval(), 120000)
    win.show(); wait(200)
    check("abriu a janela: sincroniza tudo", calls, [(True, False)])
    google._last_try = time.monotonic()
    win.showMinimized(); wait(); win.showNormal(); wait(200)
    check("logo em seguida: só a consulta pequena, sem aparecer", calls[1:], [(False, True)])
    check("à vista, pergunta a cada 20 s", google._timer.interval(), 20000)
    google._last_try = float("-inf")
    shell.popUp("teste"); wait(200)
    check("um lembrete trouxe a agenda: sincroniza tudo", calls[-1], (True, False))
    # 3. a pergunta
    click(flag)
    check("clicar pergunta", (ask.property("shown"), card.isVisible(), page.property("veil") > 0), (True, True, True))
    check("fala do login", "entre na conta" in item("syncAskText").property("text"))
    check("a pergunta cabe na janela", 0 <= card.x() and card.x() + card.width() <= win.width())
    check("com a pergunta aberta, não pisca", timer.property("running"), False)
    shot("pergunta.png")
    QTest.keyClick(win, Qt.Key_Escape); wait(300)
    check("Esc: nada muda", (ask.property("shown"), google.property("alarmMuted"), timer.property("running")), (False, False, True))
    click(flag); click(page, 200, 800); wait(300)
    check("clicar fora: nada muda", (ask.property("shown"), google.property("alarmMuted")), (False, False))
    # 4. manter sem sincronia: para de piscar e fica ali com a mesma cor, até o PC ser desligado
    halo = win.findChild(QQuickItem, "syncHalo")
    quiet = lambda: (flag.isVisible(), lit.isVisible(), halo.isVisible(), timer.property("running"))  # noqa: E731
    still, blinks = (True, True, False, False), (True, True, True, True)
    check("antes de decidir: pisca", (timer.property("running"), halo.property("visible") or not lit.isVisible()), (True, True))
    click(flag); click(item("syncAsk.mute")); wait(300)
    check("manter sem sincronia: fica ali, sem piscar", quiet(), still)
    shot("parado.png")
    again = GoogleSync(Repository(DB), DB, Path(tmp.name))
    check("fechar e abrir a agenda: como estava", (again.property("alarm"), again.property("alarmMuted")), ("login", True))
    here = gcal.pc_session
    gcal.pc_session = lambda: "outra ligada"
    google.reload(); wait()
    check("desligou e ligou o PC: pisca de novo", quiet(), blinks)
    gcal.pc_session = here
    google.reload(); wait()
    # 5. sincronizar: a aba, com o que aconteceu e o botão de conectar
    click(flag); QTest.keyClick(win, Qt.Key_Return); wait(300)
    check("sincronizar (já marcado): abre a aba", (page.property("settingsOpen"), settings.property("tab")), (True, 3))
    check("a aba diz que caiu", "caiu" in item("googleDropped").property("text"))
    check("e tem o botão de conectar", item("googleConnect").isVisible())
    check("nas preferências o marcador sai", flag.isVisible(), False)
    shot("aba.png")
    page.setProperty("settingsOpen", False); wait()
    # 6. a conta está boa, mas há dias não se consegue falar com o Google
    del google._sync

    def no_network(*a, **k):
        raise gcal.GoogleError("Sem conexão com o Google.")
    google._auth.http = no_network
    google._auth._save({"access_token": "x", "refresh_token": "y", "expires_in": 3600, "scope": gcal.SCOPE})
    google.reload(); wait()
    check("reconectou: o marcador some", (google.property("alarm"), flag.isVisible()), ("", False))
    google.syncNow(); settle()
    check("3 dias sem conseguir: aparece, calado (já decidiu antes de desligar o PC)", (google.property("alarm"), quiet()), ("stale", still))
    google.muteAlarm(False); wait()
    check("sem ter decidido: pisca", quiet(), blinks)
    click(flag)
    check("fala da rede, não do login", "falar com o Google" in item("syncAskText").property("text"))
    tries = []
    google._auth.http = lambda *a, **k: (tries.append(1), no_network())
    click(item("syncAsk.sync")); settle()
    check("sincronizar: tenta na hora e mostra a aba", (len(tries) > 0, page.property("settingsOpen"), settings.property("tab")), (True, True, 3))
    page.setProperty("settingsOpen", False); wait()
    # 7. funcionou: some, e o próximo aviso volta aceso
    google.muteAlarm(True); check("parado", google.property("alarmMuted"))
    google._cycle = lambda r, slow, choice=None: r.g_set_meta("last_two_way", datetime.now().isoformat(timespec="seconds")) or {}
    google.syncNow(); settle()
    check("sincronizou: some", (google.property("alarm"), flag.isVisible(), Repository(DB).g_meta("alarm_muted")), ("", False, None))
    # 8. desconectar a conta nas preferências: a aba diz; na agenda ele fica, sem piscar
    page.setProperty("settingsOpen", True); wait()
    google._auth.http = lambda *a, **k: (200, {})
    google.disconnectAccount(); wait()
    check("desconectou: a aba avisa", (google.property("alarm"), "desconectada" in item("googleDropped").property("text")), ("off", True))
    page.setProperty("settingsOpen", False); wait()
    check("desconectou: o marcador fica, sem piscar", quiet(), still)
    win.hide(); wait(); win.show(); wait(200)
    check("esconder e mostrar: continua sem piscar", quiet(), still)
    click(flag)
    check("a pergunta fala da conta", "desconectada" in item("syncAskText").property("text"))
    shot("desconectada.png")
    click(item("syncAsk.mute")); wait(300)
    check("manter sem sincronia: segue sem piscar", quiet(), still)
    gcal.pc_session = lambda: "outra ligada"
    google.reload(); wait()
    check("ligou o PC no dia seguinte: pisca", quiet(), blinks)
    click(flag); click(item("syncAsk.mute")); wait(300)
    check("até decidir de novo", quiet(), still)
    click(flag); click(item("syncAsk.sync")); wait(300)
    check("parado também leva à aba", (page.property("settingsOpen"), settings.property("tab")), (True, 3))
    # a engrenagem, no marcador dela: o mesmo que abre fecha, sempre no mesmo lugar e sem tocar no vermelho
    gear, red = win.findChild(QQuickItem, "gearFlag"), win.findChild(QQuickItem, "pendingFlag")
    at = (gear.x(), gear.y())
    click(gear); shut = page.property("settingsOpen")
    click(gear); opened = page.property("settingsOpen")
    click(gear, dy=3); tip = page.property("settingsOpen")          # a ponta, para fora da folha
    check("a engrenagem fecha, abre e fecha pela ponta", (shut, opened, tip), (False, True, False))
    check("sem sair do lugar", (gear.isVisible(), (gear.x(), gear.y()), gear.y() < 0), (True, at, True))
    check("entre a espiral e as pendentes", (gear.x() > 23, gear.x() + gear.width() < red.x() - 8), (True, True))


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

sys.argv = ["main.py", "--db", DB, "--scale", os.environ.get("SYNC_SCALE", "1.0"), "--software"]
code = main.main()
sys.stdout.flush(); sys.stderr.flush()
os._exit(1 if fails or code else 0)
