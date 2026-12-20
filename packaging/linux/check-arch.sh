#!/bin/bash
# Disposable Arch container. Mount validated release assets at /assets and recipes at /recipes.
set -euo pipefail
test -f /.dockerenv
cd /tmp
cp -r /recipes/arch /recipes/arch-bin .
cp /assets/*.zip arch/
cp /assets/*.run arch-bin/
useradd -m builder
chown -R builder:builder arch arch-bin
pacman -Syu --noconfirm --needed python qt6-base qt6-multimedia qt6-multimedia-ffmpeg cmake ninja xcb-util-cursor xcb-util-wm xcb-util-keysyms libpulse libxrandr libxkbcommon-x11
for path in arch-bin arch; do
  (
    cd "$path"
    runuser -u builder -- makepkg --printsrcinfo | diff .SRCINFO -
    runuser -u builder -- makepkg --noconfirm
    pkg="younglion-resonance-studio${path#arch}"
    cp "$pkg"-0*.pkg.tar.zst /out/
    pacman -U --noconfirm ./"$pkg"-0*.pkg.tar.zst
    QT_QPA_PLATFORM=offscreen resonance-studio --smoke-test
    resonance-cli --help
    prefix=/usr
    if [[ "$path" == arch-bin ]]; then prefix=/opt/younglion-resonance-studio; fi
    python3 -B "$prefix/share/resonance-studio/backends/ace_step/local_worker.py" </dev/null | grep '"ready"'
    pacman -R --noconfirm "$pkg"
    test ! -e /usr/bin/resonance-studio
  )
done
cd /out
repo-add younglion.db.tar.gz ./younglion-resonance-studio-0*.pkg.tar.zst
