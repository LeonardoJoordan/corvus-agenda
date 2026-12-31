"""Quando a agenda avisa que parou de sincronizar (gcal.sync_alarm) e o marcador na tela
(sync_check.py, num processo próprio)."""
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

os.environ["AGENDA_GOOGLE_CLIENT"] = ""
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agenda import gcal                    # noqa: E402
from agenda.data import Repository         # noqa: E402
from agenda.session import pc_session      # noqa: E402

NOW = datetime(2026, 12, 29, 14, 0)


class AlarmTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Repository(os.path.join(self.tmp.name, "t.db"))
        self.auth = gcal.GoogleAuth(Path(self.tmp.name), http=lambda *a, **k: (200, {}))

    def tearDown(self):
        self.repo.cx.close()
        self.tmp.cleanup()

    def token(self, scope=gcal.SCOPE):
        self.auth._save({"access_token": "x", "refresh_token": "y", "expires_in": 3600, "scope": scope})

    def used(self, hours):
        self.repo.g_set_meta("own_calendar", "c")
        self.repo.g_set_meta("last_two_way", (NOW - timedelta(hours=hours)).isoformat())

    def alarm(self, failing=False):
        return gcal.sync_alarm(self.repo, self.auth, failing, NOW)

    def test_never_connected(self):
        self.assertEqual(self.alarm(), "")

    def test_authorization_lost(self):
        self.used(1)
        self.assertEqual(self.alarm(), "login")
        self.assertEqual(gcal.status(self.repo, self.auth)["sync_alarm"], "login")

    def test_disconnected_on_purpose(self):
        self.used(1)
        self.repo.g_set_meta("last_own", "c")
        gcal.disconnect(self.repo, self.auth)
        self.assertEqual(self.alarm(), "off")
        self.assertTrue(gcal.alarm_muted(self.repo), "acabou de desconectar: já sabe, não pisca")
        with mock.patch.object(gcal, "pc_session", lambda: "outra"):
            self.assertFalse(gcal.alarm_muted(self.repo), "ligou o PC de novo: pisca")

    def test_pc_session(self):
        """A mesma em outro processo (fechar e abrir a agenda), e não a reserva por processo."""
        code = "from agenda.session import pc_session; print(pc_session())"
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             cwd=Path(__file__).resolve().parent.parent).stdout.strip()
        self.assertEqual(out, pc_session())
        self.assertFalse(out.startswith("app-"), out)

    def test_cannot_write(self):
        self.token("https://www.googleapis.com/auth/calendar.readonly")
        self.assertEqual(self.alarm(), "login")

    def test_network_failure(self):
        self.token()
        self.used(2)
        self.assertEqual(self.alarm(failing=True), "", "uma falha de poucas horas não acende nada")
        self.used(25)
        self.assertEqual(self.alarm(failing=True), "stale")
        self.assertEqual(self.alarm(failing=False), "", "dias desligado, mas a última tentativa deu certo")

    def test_cli_says_it_dropped(self):
        from agenda.commands import fmt_google_status
        self.used(1)
        r = gcal.status(self.repo, self.auth)
        self.assertIn("caiu", fmt_google_status({**r, "configured": True}))


class SyncFlagTest(unittest.TestCase):
    def test_window(self):
        r = subprocess.run([sys.executable, str(Path(__file__).with_name("sync_check.py"))],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        out = r.stdout + r.stderr
        self.assertEqual(r.returncode, 0, out)
        for bad in ("Internal error", "TypeError", "ReferenceError", "Binding loop"):
            self.assertNotIn(bad, out)


if __name__ == "__main__":
    unittest.main()
