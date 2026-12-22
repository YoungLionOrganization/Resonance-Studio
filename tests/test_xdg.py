import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux installer")


def test_xdg_registration(tmp_path):
    prefix = tmp_path / 'Studio ə $100% "gold"'
    data = tmp_path / 'custom data'
    src = Path(__file__).parents[1] / 'packaging/desktop'
    dest = prefix / 'share/resonance-studio/desktop'
    shutil.copytree(src, dest)
    env = dict(os.environ, HOME=str(tmp_path), XDG_DATA_HOME=str(data))
    def invoke(action):
        subprocess.run(['bash', dest/'register.sh', action], check=True, env=env)
    invoke('install')
    apps = data / 'applications'
    entries = sorted(apps.glob('*.desktop'))
    assert len(entries) == 2
    for entry in entries:
        content = entry.read_text()
        assert 'Terminal=false' in content and '%%' in content
        assert ('ResonanceMaintenanceTool' if 'Maintenance' in entry.name else 'bin/resonance-studio') in content
        if shutil.which('desktop-file-validate'):
            subprocess.run(['desktop-file-validate', entry], check=True)
    entries[0].unlink()
    invoke('install')
    assert sorted(apps.glob('*.desktop')) == entries
    icons = data / 'icons'
    assert len(list(icons.rglob('*.png'))) == 8
    assert len(list(icons.rglob('*.svg'))) == 2
    modified = next(icons.rglob('ResonanceMaintenanceTool-*.png'))
    modified.write_bytes(b'custom')
    entries[0].write_text('foreign')
    invoke('remove')
    assert entries[0].read_text() == 'foreign'
    assert not entries[1].exists()
    assert list(icons.rglob('*.png')) == [modified]
    assert modified.read_bytes() == b'custom'
    assert not list(icons.rglob('*.svg'))
