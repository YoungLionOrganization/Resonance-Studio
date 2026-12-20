import wave
import pytest
from scripts.verify_repaint import compare


def write(path, frames):
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        f.writeframes(frames)


def test_region_requires_changed_sound_and_exact_exterior(tmp_path):
    a, b = tmp_path/"a.wav", tmp_path/"b.wav"
    old = b"\1\0" * (8000*60)
    write(a, old)
    start, end = 42*16000, 58*16000
    edit = old[:start] + b"\2\0" * (8000*16) + old[end:]
    write(b, edit)
    assert compare(a, b)["changed_samples"] == [128000]
    for invalid in (old, old[:start]+bytes(end-start)+old[end:],
                    b"\2"+edit[1:], edit[:-1]+b"\1", edit[:-2]):
        write(b, invalid)
        with pytest.raises(ValueError):
            compare(a, b)
