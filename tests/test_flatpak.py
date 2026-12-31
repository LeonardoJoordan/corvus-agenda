"""O programa dentro do Flatpak: o que muda no sandbox (agenda/flatpak.py) e o pacote."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PySide6.QtCore import QCoreApplication, QElapsedTimer

from agenda import apps, autostart, blockers, flatpak, ipc

ROOT = Path(__file__).resolve().parent.parent
PACK = ROOT / "packaging" / "flatpak"
INSIDE = {"FLATPAK_ID": flatpak.APP_ID}


@unittest.skipUnless(sys.platform.startswith("linux"), "Flatpak é do Linux")
class SandboxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="cv")
        self.env = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self.tmp.name,
                                                "XDG_CONFIG_HOME": self.tmp.name})
        self.env.start()
        for k in ("APPIMAGE", "FLATPAK_ID"):
            os.environ.pop(k, None)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_autostart_goes_through_flatpak(self):
        with mock.patch.dict(os.environ, INSIDE):
            self.assertEqual(autostart.app_command(), ["corvus-agenda"])        # de dentro
            autostart.set_enabled(True)
        text = (Path(self.tmp.name) / "autostart" / autostart.DESKTOP_NAME).read_text()
        self.assertIn(f"\nExec=flatpak run {flatpak.APP_ID}\n", text)
        self.assertIn(f"\nIcon={flatpak.APP_ID}\n", text)

    def test_flatpak_takes_over_the_appimage_autostart(self):
        with mock.patch.dict(os.environ, {"APPIMAGE": "/home/x/CorvusAgenda.AppImage"}):
            autostart.set_enabled(True)
        with mock.patch.dict(os.environ, INSIDE):
            autostart.refresh_path()
        text = (Path(self.tmp.name) / "autostart" / autostart.DESKTOP_NAME).read_text()
        self.assertIn(f"Exec=flatpak run {flatpak.APP_ID}\n", text)

    def _talk(self, server_env: dict, client_env: dict):
        """Abre o canal de um lado e chama do outro. Devolve a resposta."""
        app = QCoreApplication.instance() or QCoreApplication([])
        with mock.patch.dict(os.environ, server_env):
            server = ipc.IpcServer(ipc.server_name("/x/agenda.db"), lambda cmd, args: {"ok": True, "cmd": cmd})
            self.assertTrue(server.listen())
        import subprocess
        code = ("from agenda import ipc; import json;"
                "print(json.dumps(ipc.call(ipc.server_name('/x/agenda.db'), 'show', timeout_ms=2000)))")
        env = {**os.environ, **client_env, "PYTHONPATH": str(ROOT)}
        p = subprocess.Popen([sys.executable, "-c", code], env=env, stdout=subprocess.PIPE, text=True)
        clock = QElapsedTimer()
        clock.start()
        while p.poll() is None and clock.elapsed() < 15000:
            app.processEvents()
        out = p.communicate(timeout=5)[0]
        server._server.close()
        return out.strip()

    def test_one_agenda_between_appimage_and_flatpak(self):
        self.assertIn('"cmd": "show"', self._talk({}, INSIDE))          # AppImage aberto, abre o Flatpak
        self.assertIn('"cmd": "show"', self._talk(INSIDE, {}))          # e o contrário
        self.assertIn('"cmd": "show"', self._talk(INSIDE, INSIDE))      # duas aberturas do Flatpak

    def test_nobody_open(self):
        for env in ({}, INSIDE):
            with mock.patch.dict(os.environ, env):
                self.assertIsNone(ipc.call(ipc.server_name("/x/agenda.db"), "status", timeout_ms=300))

    def test_programs_come_from_the_system_side(self):
        self.assertEqual(flatpak.on_host(Path("/usr/share/applications")), Path("/usr/share/applications"))
        with mock.patch.dict(os.environ, INSIDE):
            self.assertEqual(flatpak.on_host(Path("/usr/share/applications")),
                             Path("/run/host/usr/share/applications"))
            self.assertEqual(flatpak.on_host(Path("/var/lib/flatpak")), Path("/var/lib/flatpak"))

    def test_open_programs_by_window(self):
        def fake(cmd, **kw):
            if "-root" in cmd:
                out = "_NET_CLIENT_LIST(WINDOW): window id # 0x1, 0x2\n"
            elif "0x1" in cmd:
                out = '_NET_WM_PID(CARDINAL) = 1\nWM_CLASS(STRING) = "Navigator", "firefox"\n'
            else:
                out = '_NET_WM_PID:  not found.\nWM_CLASS(STRING) = "gimp", "Gimp"\n'
            return mock.Mock(stdout=out)
        with mock.patch.dict(os.environ, INSIDE), mock.patch.object(blockers.subprocess, "run", fake), \
                mock.patch.object(blockers.shutil, "which", return_value="/app/bin/xprop"):
            # o pid 1 daqui de dentro não é o do Firefox: só vale a classe da janela
            self.assertEqual(blockers.running_process_names(), {"navigator", "firefox", "gimp"})

    def test_window_class_is_often_the_launcher_name(self):
        f = Path(self.tmp.name) / "google-chrome.desktop"
        f.write_text("[Desktop Entry]\nType=Application\nName=Chrome\nExec=/usr/bin/google-chrome-stable %U\n")
        self.assertEqual(apps._desktop_entry(f, set())["keys"], ["google-chrome", "google-chrome-stable"])


class PackageTest(unittest.TestCase):
    def test_same_id_everywhere(self):
        text = (PACK / f"{flatpak.APP_ID}.yaml").read_text(encoding="utf-8")
        self.assertIn(f"\nid: {flatpak.APP_ID}\n", text)
        self.assertIn(f"\ncommand: {flatpak.LAUNCHER}\n", text)
        self.assertIn(f"/app/bin/{flatpak.LAUNCHER}", text)
        meta = (PACK / f"{flatpak.APP_ID}.metainfo.xml").read_text(encoding="utf-8")
        self.assertIn(f"<id>{flatpak.APP_ID}</id>", meta)
        self.assertIn(f"{flatpak.APP_ID}.desktop</launchable>", meta)

    def test_data_folders_are_the_ones_the_program_uses(self):
        from agenda.paths import ORG
        text = (PACK / f"{flatpak.APP_ID}.yaml").read_text(encoding="utf-8")
        for base in ("xdg-data", "xdg-config"):
            self.assertIn(f"--filesystem={base}/{ORG}:create", text)
        self.assertNotRegex(text, r"--filesystem=(home|host)\b(?!-os)")     # nada além do necessário


if __name__ == "__main__":
    unittest.main()
