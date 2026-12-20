#!/bin/bash
# Run as root exclusively in a disposable clean Debian container.
set -euo pipefail
test -f /.dockerenv
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y --no-install-recommends "$1"
home=$(mktemp -d)
export HOME="$home" QT_QPA_PLATFORM=offscreen
printf 'preserve\n' > "$HOME/user-audio.wav"
resonance-cli --help
resonance-studio --smoke-test
python3 -B /usr/share/resonance-studio/backends/ace_step/local_worker.py </dev/null | grep '"ready"'
apt-get purge -y younglion-resonance-studio
test ! -e /usr/bin/resonance-studio
grep -qx preserve "$HOME/user-audio.wav"
