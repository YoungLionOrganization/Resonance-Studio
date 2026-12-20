#!/bin/bash
set -euo pipefail
test -f /.dockerenv
dnf -y --setopt=install_weak_deps=False install rpm-build cmake gcc-c++ ninja-build qt6-qtbase-devel qt6-qtmultimedia-devel unzip python3 createrepo_c
mkdir -p /tmp/build/{SPECS,SOURCES}
cp /assets/*.zip /tmp/build/SOURCES/
cp /recipes/rpm/*.spec /tmp/build/SPECS/
rpmbuild --define "_topdir /tmp/build" --define "_smp_mflags -j2" -ba /tmp/build/SPECS/*.spec
cp /tmp/build/RPMS/x86_64/younglion-resonance-studio-0*.rpm /out/
createrepo_c /out
dnf -y install /out/*.rpm
QT_QPA_PLATFORM=offscreen resonance-studio --smoke-test
resonance-cli --help
python3 -B /usr/share/resonance-studio/backends/ace_step/local_worker.py </dev/null | grep '"ready"'
rpm -e younglion-resonance-studio
test ! -e /usr/bin/resonance-studio
