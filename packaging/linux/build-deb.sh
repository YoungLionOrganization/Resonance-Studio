#!/bin/bash
# Build on Debian 13 with cmake, ninja, g++, dpkg-dev, unzip and the Qt 6 development packages.
set -euo pipefail
archive=$(realpath "$1")
output=$(realpath "$2")
echo "27df342d0b01556ed951c130e3b2b00fe5a51064e1c997a0170e646b13c2c5e1  $archive" | sha256sum --check
test "$(dpkg --print-architecture)" = amd64
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
unzip -q "$archive"
cd younglion-resonance-studio-v0.1.0
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr -DBUILD_TESTING=OFF
cmake --build build --parallel 2
DESTDIR="$PWD/stage" cmake --install build
mkdir -p stage/DEBIAN debian
cat > debian/control <<'CONTROL'
Source: younglion-resonance-studio
Section: sound
Priority: optional
Maintainer: Cavanshirpro <176774890+Cavanshirpro@users.noreply.github.com>
Standards-Version: 4.7.0

Package: younglion-resonance-studio
Architecture: amd64
Description: Local Qt music studio with an external ACE-Step runtime
CONTROL
libs=$(dpkg-shlibdeps -O stage/usr/bin/resonance-* | sed 's/^shlibs:Depends=//')
test -n "$libs"
sed '1,/^$/d' debian/control > stage/DEBIAN/control
grep '^Maintainer:' debian/control >> stage/DEBIAN/control
printf 'Version: 0.1.0-1\nDepends: %s, python3 (>= 3.10), qt6-qpa-plugins, qt6-wayland\n' "$libs" >> stage/DEBIAN/control
install -Dm644 LICENSE stage/usr/share/doc/younglion-resonance-studio/copyright
dpkg-deb --root-owner-group --build stage "$output"
