#!/bin/bash
# Supply a fresh portable.py result and the official AppImage type2 x86_64 runtime.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
archive=$(realpath "$1")
runtime=$(realpath "$2")
dest=$(realpath -m "$3")
test ! -e "$dest"
echo "617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46  $runtime" | sha256sum -c -
tmp=$(mktemp -d -p "$(dirname "$dest")")
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
tar --zstd -xf "$archive"
mkdir -p AppDir
mv resonance-studio-0.1.0-linux-x86_64 AppDir/usr
name=xyz.younglion.ResonanceStudio
install -Dm644 "$here/$name.desktop" "AppDir/usr/share/applications/$name.desktop"
install -Dm644 "$here/$name.svg" "AppDir/usr/share/icons/hicolor/scalable/apps/$name.svg"
install -Dm644 "$here/$name.metainfo.xml" "AppDir/usr/share/metainfo/$name.metainfo.xml"
ln -s "usr/share/applications/$name.desktop" "AppDir/$name.desktop"
ln -s "usr/share/icons/hicolor/scalable/apps/$name.svg" "AppDir/$name.svg"
ln -s "$name.svg" AppDir/.DirIcon
cat > AppDir/AppRun <<'RUN'
#!/bin/sh
set -eu
exec "$(dirname "$(readlink -f "$0")")/usr/bin/resonance-studio" "$@"
RUN
chmod +x AppDir/AppRun
desktop-file-validate "AppDir/$name.desktop"
mksquashfs AppDir image.sfs -noappend -all-root -comp gzip -processors 2 -no-progress
cat "$runtime" image.sfs > studio.AppImage
chmod 755 studio.AppImage
QT_QPA_PLATFORM=offscreen ./studio.AppImage --appimage-extract-and-run --smoke-test
ln studio.AppImage "$dest"
sha256sum "$dest"
