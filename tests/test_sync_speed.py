"""A sincronização não pode ser lenta à toa (queixa do usuário, 2026-12-30): conexão reaproveitada,
endereço mudo, login destravado, fila que não espera a pessoa parar, ciclo de rotina que não aparece.
Sem internet: um servidor local e o Google simulado (fakegoogle.py)."""
import http.client
import json
import logging
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

os.environ.setdefault("AGENDA_GOOGLE_CLIENT", "")
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fakegoogle import FakeGoogle  # noqa: E402
from agenda import gcal, gsync, gtwoway  # noqa: E402
from agenda.data import Repository  # noqa: E402
from agenda.service import AgendaService  # noqa: E402

TODAY = date.today().isoformat()


class Server:
    """Um "Google" local. slam: desliga sem avisar depois de cada resposta."""

    def __init__(self, slam=False, body=b'{"ok": 1}'):
        srv = self
        self.seen = []

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def answer(self):
                srv.seen.append(self.command)
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                self.close_connection = slam
            do_GET = do_POST = do_PATCH = answer

            def log_message(self, *a):
                pass
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.http.daemon_threads = True
        self.url = f"https://127.0.0.1:{self.http.server_port}/x"
        threading.Thread(target=self.http.serve_forever, args=(0.05,), daemon=True).start()

    def close(self):
        self.http.shutdown()
        self.http.server_close()


class HttpTest(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(urllib.request, "getproxies", lambda: {})
        p.start()
        self.addCleanup(p.stop)

    def server(self, **k):
        s = Server(**k)
        self.addCleanup(s.close)
        h = gcal.Http(lambda host, port: http.client.HTTPConnection(host, port, timeout=5))
        self.addCleanup(h.close)
        return s, h

    def test_keeps_the_connection(self):
        s, h = self.server()
        for _ in range(4):
            self.assertEqual(h("GET", s.url), (200, {"ok": 1}))
        self.assertEqual((h.requests, h.connections), (4, 1))
        with mock.patch.object(gcal, "IDLE_S", -1):          # parada há muito tempo: não confia nela
            h("GET", s.url)
        self.assertEqual(h.connections, 2)

    def test_other_side_hung_up(self):
        s, h = self.server(slam=True)
        for i in range(3):
            self.assertEqual(h("GET", s.url)[0], 200)
            time.sleep(0.05)
        self.assertEqual(h.connections, 3)
        self.assertEqual(h("POST", s.url, {"id": "a"})[0], 200)      # com id, repetir não cria outro
        time.sleep(0.05)
        with self.assertRaises(gcal.Offline):                        # sem id, poderia criar dois
            h("POST", s.url, {"summary": "x"})

    def test_not_google(self):
        s, h = self.server(body=b"<html>entre na rede do hotel</html>")
        with self.assertRaises(gcal.Offline):
            h("GET", s.url)

    def test_dead_address_in_front(self):
        s, _ = self.server()
        port = s.http.server_port

        def info(addr):
            return (socket.AF_INET, socket.SOCK_STREAM, 6, "", (addr, port))
        with mock.patch.object(socket, "getaddrinfo", lambda *a, **k: [info("10.255.255.1"), info("127.0.0.1")]):
            t0 = time.monotonic()
            gcal.open_socket("google", port).close()
            self.assertLess(time.monotonic() - t0, 2)
        s2 = socket.socket()
        s2.bind(("127.0.0.1", 0))                            # ninguém ouvindo
        with mock.patch.object(socket, "getaddrinfo", lambda *a, **k: [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", s2.getsockname())]), self.assertRaises(OSError):
            gcal.open_socket("google", 1, timeout=3)
        s2.close()

    def test_backoff(self):
        slow = (403, {"error": {"code": 403, "errors": [{"reason": "rateLimitExceeded"}], "message": "devagar"}})

        def api(*answers):
            left, slept = list(answers), []
            auth = mock.Mock(access_token=lambda *a, **k: "t")
            return gcal.GoogleCalendarApi(auth, http=lambda *a, **k: left.pop(0), sleep=slept.append), slept
        a, slept = api((429, {"error": {"message": "x"}}), slow, (200, {"id": "e"}))
        self.assertEqual(a.get_event("c", "e"), {"id": "e"})
        self.assertEqual(slept, [1, 2])
        a, slept = api((403, {"error": {"errors": [{"reason": "forbidden"}], "message": "não pode"}}))
        with self.assertRaises(gcal.ApiError):
            a.get_event("c", "e")
        self.assertEqual(slept, [], "proibido não é pressa: não adianta esperar")


class LoginTest(unittest.TestCase):
    def test_spare_connection_does_not_hold_it(self):
        """O navegador abre conexões de reserva e não manda nada por elas: a volta do login esperava
        cada uma desistir."""
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / gcal.CLIENT_FILE).write_text(json.dumps({"installed": {"client_id": "a", "client_secret": "b"}}))
            auth = gcal.GoogleAuth(Path(tmp), http=lambda *a, **k: (
                200, {"access_token": "x", "refresh_token": "y", "expires_in": 3600, "scope": gcal.SCOPE}))
            spare = []

            def browser(url):
                q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
                back = q["redirect_uri"][0]
                spare.append(socket.create_connection(("127.0.0.1", int(back.rsplit(":", 1)[1]))))
                time.sleep(0.1)
                threading.Thread(target=lambda: urllib.request.urlopen(back + "/?" + urllib.parse.urlencode(
                    {"code": "c", "state": q["state"][0]}), timeout=20).read(), daemon=True).start()
            t0 = time.monotonic()
            auth.authorize(open_browser=browser, timeout=20)
            self.assertLess(time.monotonic() - t0, 3)
            self.assertTrue(auth.connected())
            spare[0].close()


class Auth:
    """Uma conta que conecta na hora."""
    http = None

    def __init__(self, tmp, ok=True):
        self.dir, self.ok, self.has_client = Path(tmp), ok, True
        self.token_path = self.dir / gcal.TOKEN_FILE

    def configured(self): return self.has_client
    def client_source(self): return "own"
    def token(self): return {"refresh_token": "x"} if self.ok else None
    def connected(self): return self.ok
    def can_write(self): return self.ok
    def authorize(self, cancel=None): self.ok = True
    def disconnect(self): self.ok = False
    revoke = disconnect


class LoopTest(unittest.TestCase):
    """O objeto `google` da tela (agenda/gsync.py) com um Google simulado e lento."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QCoreApplication
        cls.app = QCoreApplication.instance() or QCoreApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.g, self.delay, self.fail_with, self.calls = FakeGoogle(), 0.02, None, []
        test, real = self, self.g.api()

        class Slow:
            def __init__(self, *a, **k): pass

            def __getattr__(self, name):
                f = getattr(real, name)

                def w(*a, **k):
                    test.calls.append(name)
                    time.sleep(test.delay)
                    if test.fail_with:
                        raise test.fail_with
                    return f(*a, **k)
                return w
        p = mock.patch.object(gcal, "GoogleCalendarApi", Slow)
        p.start()
        self.addCleanup(p.stop)
        self.db = str(Path(tmp.name) / "a.db")
        self.repo = Repository(self.db)
        self.addCleanup(self.repo.cx.close)
        self.svc = AgendaService(self.repo)
        self.auth = Auth(tmp.name)
        self.changes, self.cycles, self.shown = 0, [], []
        self.gs = gsync.GoogleSync(self.repo, self.db, self.auth.dir, on_change=self.on_change, auth=self.auth)
        self.gs._push.setInterval(150)
        self.gs._finished.connect(lambda k, e, lost: self.cycles.append(e))
        self.gs.stateChanged.connect(lambda: self.shown.append(self.gs.busy))

    def on_change(self):
        self.changes += 1
        self.gs.externalChanged()                # como o main.py: a tela recarregou

    def spin(self, until=None, s=10.0):
        end = time.monotonic() + s
        while time.monotonic() < end:
            self.app.processEvents()
            if until and until():
                return True
            time.sleep(0.005)
        return False

    def settle(self):
        self.assertTrue(self.spin(lambda: not self.gs._busy and not self.gs._push.isActive()), "não terminou")

    def add(self, text):
        self.svc.add(TODAY, text)
        self.gs.localChanged()

    def online(self):
        return len(self.g.live(self.g.own_id())) if self.g.own_id() else 0

    def connect(self):
        self.gs._sync(slow=True)
        self.settle()
        self.assertEqual(self.gs.twoWay, "on")
        self.calls.clear(), self.cycles.clear(), self.shown.clear()
        self.changes = 0

    def test_does_not_wait_for_the_person_to_stop(self):
        self.connect()
        most = 0
        for i in range(12):                      # uma mudança a cada 0,1 s; o envio sai em 0,15 s
            self.add(f"{8 + i}:00 tarefa {i}")
            self.spin(s=0.1)
            most = max(most, self.repo.g_dirty_count())
        self.assertLess(most, 7, "a fila só crescia enquanto a pessoa mexia")
        self.settle()
        self.assertEqual((self.online(), self.repo.g_dirty_count()), (12, 0))

    def test_written_during_the_first_connection(self):
        for i in range(6):
            self.svc.add(TODAY, f"{7 + i}:00 antiga {i}")
        self.auth.ok, self.delay = False, 0.08
        self.gs.reload()
        steps = []
        self.gs.progressChanged.connect(lambda: steps.append(self.gs.progress))
        self.gs.connectAccount()
        self.assertTrue(self.spin(lambda: self.gs.progress != ""))
        self.assertEqual(self.gs.busy, "sync", "o navegador já respondeu: agora está trazendo as tarefas")
        self.assertTrue(self.gs.connected)
        self.add("20:00 escrita agora")
        self.settle()
        self.assertEqual((self.online(), self.repo.g_dirty_count()), (7, 0))
        self.assertEqual(steps[:6], [f"enviando {i} de 6" for i in range(1, 7)])
        self.assertEqual(self.gs.progress, "")

    def test_quiet_when_nothing_changed(self):
        self.connect()
        before = self.repo.cx.execute("PRAGMA data_version").fetchone()[0]
        with self.assertNoLogs("agenda.gsync", logging.INFO):
            self.gs._tick()
            self.settle()
        self.assertEqual(len(self.calls), 1, self.calls)
        self.assertEqual(self.repo.cx.execute("PRAGMA data_version").fetchone()[0], before, "gravou à toa")
        self.assertEqual((self.changes, self.shown), (0, []), "a tela não é redesenhada nem avisa")
        self.assertTrue(self.gs.lastSync.startswith("hoje"))

    def test_quiet_with_news(self):
        self.connect()
        phone_dir = tempfile.TemporaryDirectory()
        self.addCleanup(phone_dir.cleanup)
        phone = Repository(str(Path(phone_dir.name) / "p.db"))
        self.addCleanup(phone.cx.close)
        AgendaService(phone).add(TODAY, "10:00 do celular")
        tw = gtwoway.TwoWay(phone, self.g.api(), date.today())
        tw.start("merge")
        tw.sync()
        self.gs._tick()
        self.settle()
        self.assertEqual(self.changes, 1)
        self.assertIn("do celular", [i["title"] for i in self.svc.day_items(TODAY)])

    def test_offline_waits_for_the_next_round(self):
        self.connect()
        self.fail_with = gcal.Offline("Sem conexão com o Google.")
        self.add("9:00 sem rede")
        self.settle()
        for _ in range(8):                       # o vigia do banco e a tela seguem chamando
            self.gs.externalChanged()
            self.spin(s=0.05)
        self.assertEqual(len(self.cycles), 1, "tentava de novo a cada 3 s, sem parar")
        with self.assertNoLogs("agenda.gsync", logging.INFO):    # já disse uma vez
            self.gs._tick()
            self.settle()
        self.fail_with = None
        self.gs._tick()
        self.settle()
        self.assertEqual((self.online(), self.repo.g_dirty_count(), self.gs.error), (1, 0, ""))

    def test_refused_task_is_not_named_in_the_log(self):
        self.connect()
        self.fail_with = gcal.ApiError(400, "não gostei")
        with mock.patch.object(gtwoway.TwoWay, "pull", lambda self, own: 0), \
                self.assertLogs("agenda.gsync", logging.INFO) as seen:
            self.add("9:00 consulta sigilosa")
            self.settle()
        self.assertIn("consulta sigilosa", self.gs.error)
        self.assertNotIn("sigilosa", " ".join(seen.output))
        self.assertIn("1 com erro", " ".join(seen.output))
        self.assertEqual(len(self.cycles), 1)

    def test_log_says_how_long(self):
        with self.assertLogs("agenda.gsync", logging.INFO) as seen:
            self.svc.add(TODAY, "9:00 consulta sigilosa")
            self.connect()
        line = " ".join(seen.output)
        self.assertRegex(line, r"primeira sincronização em \d+\.\d s .*1 enviadas, 0 na fila")
        self.assertNotIn("sigilosa", line)

    def test_button_during_a_quiet_round(self):
        self.connect()
        self.delay = 0.2
        self.gs._tick()
        self.assertEqual((self.gs._busy, self.gs.busy), ("sync", ""))
        self.gs.syncNow()
        self.assertEqual(self.gs.busy, "sync", "a pessoa apertou: aparece já")
        self.settle()
        self.assertEqual(len(self.cycles), 2)
        self.assertGreater(len(self.calls), 2, "a segunda leu também as outras agendas")

    def test_disconnect_during_a_quiet_round(self):
        self.connect()
        self.delay = 0.2
        self.gs._tick()
        with mock.patch.object(gcal, "disconnect", lambda repo, auth: auth.disconnect()):
            self.gs.disconnectAccount()
            self.assertTrue(self.auth.ok, "espera o ciclo largar o banco")
            self.assertTrue(self.spin(lambda: not self.auth.ok))
        self.assertFalse(self.gs.connected)

    def test_nothing_to_ask_while_the_person_decides(self):
        self.connect()
        for state in ("choice", "reconnect", "off"):
            self.gs._state["two_way"] = state
            self.gs._tick()
            self.assertEqual(self.gs._busy, "", state)

    def test_window_rhythm(self):
        self.assertEqual(self.gs._timer.interval(), 20000)
        self.gs.setSeen(False)
        self.assertEqual(self.gs._timer.interval(), 120000)
        self.gs.setSeen(True)
        self.assertEqual(self.gs._timer.interval(), 20000)

    # ---- o convite para entrar na conta
    def test_invite(self):
        asked = []
        self.gs.inviteRequested.connect(lambda: asked.append(1))
        self.auth.ok = False
        self.gs.reload()
        self.gs.invite()
        self.assertEqual(asked, [], "o app ainda não começou")
        self.gs._timer.start()
        self.addCleanup(self.gs._timer.stop)
        self.gs.invite(), self.gs.invite()
        self.assertEqual(len(asked), 2, "fechar sem responder não é resposta")
        self.auth.has_client = False
        self.gs.invite()
        self.auth.has_client, self.gs.invites = True, False
        self.gs.invite()
        self.gs.invites, self.auth.ok = True, True
        self.gs.invite()
        self.assertEqual(len(asked), 2, "sem cliente, na demonstração ou já conectado: não pergunta")
        self.auth.ok = False
        self.repo.g_set_meta("last_own", "minha@group.calendar.google.com")
        self.gs.reload()
        self.gs.invite()
        self.assertEqual((self.gs.alarm, len(asked)), ("off", 2), "quem já conectou tem o marcador laranja")
        self.repo.g_set_meta("last_own", None)
        self.gs.reload()
        self.gs.declineInvite()
        self.gs.invite()
        self.assertEqual(len(asked), 2, "agora não é agora não")


class WindowTest(unittest.TestCase):
    def test_window(self):
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("connect_check.py"))],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out)
        for bad in ("Internal error", "TypeError", "ReferenceError", "Binding loop"):
            self.assertNotIn(bad, out)


if __name__ == "__main__":
    unittest.main()
