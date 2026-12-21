from pathlib import Path
import runpy

import pytest


def test_missing_multimedia_backend_even_on_zero_exit():
    helper = Path(__file__).parents[1] / 'packaging/linux/portable.py'
    require_player = runpy.run_path(str(helper))['require_player']
    require_player(b'qt.multimedia.ffmpeg: Using Qt multimedia with FFmpeg version 7.1')
    with pytest.raises(ValueError):
        require_player(b'Failed to initialize QMediaPlayer "Not available"')
    with pytest.raises(ValueError):
        require_player(b'No QtMultimedia backends found.')
