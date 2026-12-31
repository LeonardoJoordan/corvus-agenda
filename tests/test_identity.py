"""O nome é Corvus Agenda, e o que segura os dados de quem usava a Agenda Insistente (até a
1.3.0) não mudou: docs/IDENTIDADE.md. Um destes testes falhou? Leia a tabela de lá antes."""
import re
import unittest
from datetime import date
from pathlib import Path

import agenda
from agenda import about, autostart, gtwoway, ipc, paths, uninstall
from agenda.paperkit import brand

ROOT = Path(__file__).resolve().parent.parent
ISS = (ROOT / "packaging" / "windows" / "corvus-agenda.iss").read_text(encoding="utf-8-sig")


class NameTest(unittest.TestCase):
    def test_visible_name(self):
        self.assertEqual(agenda.APP_NAME, "Corvus Agenda")
        self.assertEqual(gtwoway.OWN_NAME, agenda.APP_NAME)
        self.assertIn('#define AppName "Corvus Agenda"', ISS)
        entry = (ROOT / "packaging" / "linux" / "corvus-agenda.desktop").read_text(encoding="utf-8")
        self.assertIn("\nName=Corvus Agenda\n", entry)
        self.assertIn("Name=Corvus Agenda\n", autostart.desktop_entry(["/opt/CorvusAgenda"]))

    def test_name_and_surname_on_the_page(self):
        """No topo, a marca e o subtítulo; no "Psiu!", a assinatura (pedido do usuário)."""
        header = (ROOT / "qml" / "PageHeader.qml").read_text(encoding="utf-8")
        self.assertIn("BrandMark {", header)             # "Corvus Agenda", um desenho só
        self.assertEqual(agenda.TAGLINE, "Insistentemente eficiente!")
        self.assertIn('part: "lema"', header)            # o lema também é desenho; o texto dele está no <title>
        self.assertIn(f"<title>{agenda.TAGLINE}</title>", (brand.DATA / "lema.svg").read_text(encoding="utf-8"))
        for path in ("README.md", "docs/index.md", "packaging/linux/corvus-agenda.desktop"):
            self.assertIn(agenda.TAGLINE, (ROOT / path).read_text(encoding="utf-8"))
        self.assertIn(agenda.TAGLINE, ISS)
        self.assertIn('text: "— sua agenda insistente"', (ROOT / "qml" / "NudgeNote.qml").read_text(encoding="utf-8"))

    def test_brand_drawing(self):
        """data/marca.svg e data/lema.svg usam só o que agenda/paperkit/brand.py sabe ler."""
        boxes = {}
        for drawing, parts in (("marca", {"nome", "risco"}), ("lema", {"lema"})):
            box, paths = brand.strokes(drawing)
            boxes[drawing] = box
            self.assertEqual(set(paths), parts)
            svg = (brand.DATA / f"{drawing}.svg").read_text(encoding="utf-8")
            for name, d in re.findall(r'<path id="(\w+)".*? d="([^"]+)"', svg):
                self.assertFalse(re.sub(r"[MLCZ]|-?\d+(\.\d+)?|\s", "", d), name)
                self.assertTrue(box.adjusted(-0.1, -0.1, 0.1, 0.1).contains(paths[name].boundingRect()), name)
        self.assertEqual(boxes["marca"].width(), boxes["lema"].width())      # um embaixo do outro, na mesma largura
        build = (ROOT / "build.py").read_text(encoding="utf-8")
        self.assertIn(f'"{brand.DATA.name}"', build.split("DATA_DIRS")[1].split(")")[0])

    def test_story(self):
        """A história da aba Sobre (data/historia.json): três partes, o nome inteiro e nada de particular."""
        story = about.About().story
        self.assertEqual([p["titulo"] for p in story], ["O nome", "Por que ela insiste", "A lenda dos corvos"])
        self.assertEqual(story[-1]["fim"], "Faça suas tarefas. Liberte os corvos.")
        text = " ".join(t for p in story for t in p["paragrafos"])
        self.assertIn("Corvus Agenda", text)
        self.assertNotRegex(text, r"Agenda Corvus|CORVUS|\d|<")

    def test_same_executable_everywhere(self):
        build = (ROOT / "build.py").read_text(encoding="utf-8")
        exe = re.search(r'EXE_NAME = "(\w+)"', build).group(1)
        self.assertIn(f'#define AppExeName "{exe}.exe"', ISS)
        self.assertIn(f"{exe}.exe", (ROOT / "packaging/windows/agendactl.cmd").read_text(encoding="utf-8"))
        self.assertIn(f"EXE={exe}\n", (ROOT / "packaging/linux/build_appimage.sh").read_text(encoding="utf-8"))
        self.assertIn(f"\nExec={exe}\n", (ROOT / "packaging/linux/corvus-agenda.desktop").read_text(encoding="utf-8"))

    def test_packaged_files_exist(self):
        build = (ROOT / "build.py").read_text(encoding="utf-8")
        files = re.findall(r'"((?:docs|assets)/[^"]+|[A-Z]+(?:\.md)?)"', build.split("DATA_FILES")[1].split(")")[0])
        self.assertGreater(len(files), 6)
        for f in files:
            self.assertTrue((ROOT / f).is_file(), f)


class ContinuityTest(unittest.TestCase):
    def test_kept_identifiers(self):
        self.assertEqual(paths.ORG, "AgendaInsistente")
        self.assertEqual(gtwoway.OWN_MARK, "agenda-insistente/v1")
        self.assertIn(gtwoway.OWN_MARK, gtwoway.OWN_DESCRIPTION)
        self.assertEqual(autostart.RUN_VALUE, "Agenda Insistente")
        self.assertEqual(autostart.DESKTOP_NAME, "agenda-insistente.desktop")
        self.assertTrue(Path(ipc.server_name("/x/agenda.db")).name.startswith("agenda-insistente-"))

    def test_installer_matches_the_program(self):
        self.assertIn("AppId={" + uninstall.WIN_APP_ID, ISS)
        self.assertEqual(uninstall.WIN_APP_ID, "{39775DF0-6C81-4C8B-BCB6-489198C043EE}")
        self.assertIn(f'#define RunValue "{autostart.RUN_VALUE}"', ISS)

    def test_installer_closes_and_removes_the_old_program(self):
        self.assertIn('#define OldAppExeName "AgendaInsistente.exe"', ISS)
        prepare = ISS.split("function PrepareToInstall")[1].split("end;")[0]
        self.assertIn("{#OldAppExeName}", prepare)
        removed = ISS.split("\n[InstallDelete]\n")[1].split("\n[Icons]\n")[0]
        self.assertIn('"{app}\\{#OldAppExeName}"', removed)
        self.assertIn('"{autodesktop}\\{#OldAppName}.lnk"', removed)

    def test_calendar_created_with_the_old_name_is_found(self):
        class Api:
            def calendars(self):
                return [{"id": "outra", "summary": "Corvus Agenda", "description": ""},
                        {"id": "minha", "summary": "Agenda Insistente",
                         "description": "Tarefas da Agenda Insistente. Não apague esta marca: agenda-insistente/v1"}]
        self.assertEqual(gtwoway.TwoWay(None, Api(), date(2026, 12, 29)).find_own(), "minha")


if __name__ == "__main__":
    unittest.main()
