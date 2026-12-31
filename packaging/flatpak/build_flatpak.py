"""Monta o Flatpak do Corvus Agenda (Linux). O passo a passo está em docs/COMPILAR.md.

    python packaging/flatpak/build_flatpak.py [--sem-google]

Não usa o Nuitka: o programa vai como está, com o Python do runtime do GNOME. Precisa do
flatpak-builder e, do Flathub, org.gnome.Platform//50 e org.gnome.Sdk//50.
Saída: build/CorvusAgenda-<versão>-x86_64.flatpak (+ .sha256).
"""
from __future__ import annotations

import argparse
import hashlib
import platform
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
import build  # noqa: E402  (as mesmas listas de arquivos do AppImage)

APP_ID = "com.leobelisario.CorvusAgenda"
WORK = ROOT / "build" / "flatpak"
FLATHUB = "https://dl.flathub.org/repo/flathub.flatpakrepo"


def stage(with_google: bool) -> None:
    """build/flatpak/app: só o que o programa usa, sem testes, notas nem bancos."""
    app = WORK / "app"
    shutil.rmtree(app, ignore_errors=True)
    junk = shutil.ignore_patterns("__pycache__", "*.pyc", "google_client*.json", "google_token*.json", "*.db*")
    for d in ("agenda", *build.DATA_DIRS):
        shutil.copytree(ROOT / d, app / d, ignore=junk)
    for f in ("main.py", *build.DATA_FILES):
        (app / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, app / f)
    if with_google:
        shutil.copy2(build.CLIENT, app / "agenda" / "google_client.json")
        (app / "agenda" / "google_client.json").chmod(0o644)     # dentro do pacote é de quem instala


def fetch_wheels() -> None:
    """O PySide6 de requirements.txt, para o Python do runtime (3.13)."""
    pin = re.search(r"^PySide6-Essentials==(\S+)", (ROOT / "requirements.txt").read_text(encoding="utf-8"),
                    re.M).group(1)
    wheels = WORK / "wheels"
    have = [w.name.split("-")[1] for w in wheels.glob("*.whl")]
    if have == [pin, pin]:
        return
    shutil.rmtree(wheels, ignore_errors=True)
    subprocess.run([sys.executable, "-m", "pip", "download", "--only-binary=:all:", "--python-version", "3.13",
                    "--platform", "manylinux_2_34_x86_64", "-d", str(wheels), f"PySide6-Essentials=={pin}"],
                   check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sem-google", action="store_true", help="não embutir o cliente OAuth do Google")
    a = ap.parse_args()
    for tool in ("flatpak", "flatpak-builder"):
        if not shutil.which(tool):
            build.fail(f"falta o {tool} (sudo apt install flatpak flatpak-builder)")
    if not a.sem_google and not build.CLIENT.is_file():
        build.fail(f"falta {build.CLIENT.relative_to(ROOT)}; rode com --sem-google ou copie o arquivo")
    version = build.version()
    WORK.mkdir(parents=True, exist_ok=True)
    stage(not a.sem_google)
    fetch_wheels()
    # manifesto e metadados com a versão, ao lado do original (os caminhos são relativos a ele)
    meta = (HERE / f"{APP_ID}.metainfo.xml").read_text(encoding="utf-8")
    meta = meta.replace("@VERSION@", version.replace("-", "~")).replace("@DATE@", date.today().isoformat())
    (WORK / f"{APP_ID}.metainfo.xml").write_text(meta, encoding="utf-8")
    text = (HERE / f"{APP_ID}.yaml").read_text(encoding="utf-8")
    text = text.replace(f"path: {APP_ID}.metainfo.xml", f"path: ../../build/flatpak/{APP_ID}.metainfo.xml")
    manifest = HERE / f".{APP_ID}.yaml"
    manifest.write_text(text, encoding="utf-8")
    try:
        subprocess.run(["flatpak-builder", "--force-clean", f"--state-dir={WORK / 'state'}",
                        f"--repo={WORK / 'repo'}", str(WORK / "dir"), str(manifest)], check=True, cwd=WORK)
    finally:
        manifest.unlink()
    out = ROOT / "build" / f"{build.EXE_NAME}-{version}-{platform.machine()}.flatpak"
    out.unlink(missing_ok=True)
    subprocess.run(["flatpak", "build-bundle", f"--runtime-repo={FLATHUB}", str(WORK / "repo"), str(out),
                    APP_ID, "stable"], check=True)
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    out.with_name(out.name + ".sha256").write_text(f"{digest}  {out.name}\n", encoding="utf-8")
    print(f"\nFlatpak: {out} ({out.stat().st_size / 2**20:.0f} MB)")
    print(f"instalar: flatpak install --user {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
