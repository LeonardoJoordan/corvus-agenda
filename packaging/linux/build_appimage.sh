#!/bin/bash
# Monta o AppImage a partir da pasta compilada pelo Nuitka (build.py chama este script).
#
#   bash packaging/linux/build_appimage.sh [build/main.dist] [versão]
#
# appimagetool: variável APPIMAGETOOL, ./appimagetool na raiz do projeto ou no PATH
# (https://github.com/AppImage/appimagetool/releases). Sem internet, passe o runtime em
# APPIMAGE_RUNTIME (o appimagetool baixa o runtime se não receber um).
set -euo pipefail

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$HERE/../.." && pwd)"
DIST="${1:-$ROOT/build/main.dist}"
VERSION="${2:-$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/agenda/__init__.py")}"
ARCH="${ARCH:-$(uname -m)}"
EXE=CorvusAgenda
APPDIR="$ROOT/build/CorvusAgenda.AppDir"
OUT="$ROOT/build/CorvusAgenda-$VERSION-$ARCH.AppImage"

[[ -x "$DIST/$EXE" ]] || { echo "Compile antes: python build.py --sem-pacote ($DIST/$EXE não existe)" >&2; exit 1; }

TOOL="${APPIMAGETOOL:-}"
if [[ -z "$TOOL" ]]; then
    if [[ -x "$ROOT/appimagetool" ]]; then TOOL="$ROOT/appimagetool"
    else TOOL="$(command -v appimagetool || command -v appimagetool-x86_64.AppImage || true)"; fi
fi
[[ -n "$TOOL" && -x "$TOOL" ]] || {
    echo "appimagetool não encontrado. Baixe de https://github.com/AppImage/appimagetool/releases," >&2
    echo "salve como ./appimagetool (chmod +x) ou aponte APPIMAGETOOL para ele." >&2
    exit 1
}

echo "Montando $APPDIR ..."
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/512x512/apps" "$APPDIR/usr/share/icons/hicolor/256x256/apps" \
         "$APPDIR/usr/share/icons/hicolor/scalable/apps" \
         "$APPDIR/usr/share/doc/corvus-agenda"
cp -a "$DIST"/. "$APPDIR/usr/bin/"

# AppRun: sem LD_LIBRARY_PATH nem QT_PLUGIN_PATH (o Nuitka usa rpath $ORIGIN e acha os
# plugins sozinho); variáveis assim vazariam para o navegador aberto pelo login do Google.
cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/CorvusAgenda" "$@"
EOF
chmod +x "$APPDIR/AppRun"

cp "$HERE/corvus-agenda.desktop" "$APPDIR/corvus-agenda.desktop"
cp "$HERE/corvus-agenda.desktop" "$APPDIR/usr/share/applications/"
cp "$ROOT/assets/icons/corvus-agenda.png" "$APPDIR/corvus-agenda.png"
cp "$ROOT/assets/icons/corvus-agenda.png" "$APPDIR/usr/share/icons/hicolor/512x512/apps/"
cp "$ROOT/assets/icons/corvus-agenda-256.png" \
   "$APPDIR/usr/share/icons/hicolor/256x256/apps/corvus-agenda.png"
cp "$ROOT/assets/icons/corvus-agenda.svg" "$APPDIR/usr/share/icons/hicolor/scalable/apps/"
ln -sf corvus-agenda.png "$APPDIR/.DirIcon"
for f in LICENSE NOTICE AUTHORS.md TRADEMARKS.md SECURITY.md CHANGELOG.md; do
    cp "$ROOT/$f" "$APPDIR/usr/share/doc/corvus-agenda/"
done

echo "AppDir: $(du -sh "$APPDIR" | cut -f1)"
runtime=()
if [[ -n "${APPIMAGE_RUNTIME:-}" ]]; then runtime=(--runtime-file "$APPIMAGE_RUNTIME"); fi
rm -f "$OUT"
ARCH="$ARCH" "$TOOL" --no-appstream "${runtime[@]}" "$APPDIR" "$OUT"
(cd "$(dirname "$OUT")" && sha256sum "$(basename "$OUT")" > "$(basename "$OUT").sha256")
echo
echo "AppImage: $OUT ($(du -h "$OUT" | cut -f1))"
