"""Exercise the CPU clip mixer and WAV writer without loading a checkpoint."""
import wave

import numpy as np
import pytest

from backends.ace_step import clips
from backends.ace_step.audio_tasks import pcm_tensor

torch = pytest.importorskip('torch')
pytest.importorskip('torchaudio')


@pytest.mark.parametrize('channels, source_channels', [(1, 2), (2, 1)])
def test_layer_resampled_pcm(tmp_path, monkeypatch, channels, source_channels):
    original = (np.arange(48000 * channels) % 2048 - 1024).astype('<i2').reshape(-1, channels)
    audio = pcm_tensor(bytearray(original), len(original), channels)
    signal = torch.full((source_channels, 12000), 0.25)
    if source_channels == 2:
        signal[1] = 0
    monkeypatch.setattr(clips, 'synthesis', lambda *_: (signal, 24000))
    clips.layer(dict(start=12000, end=36000, level=50), None, audio, 48000, tmp_path)

    def samples(name, frames):
        with wave.open(str(tmp_path / name), 'rb') as stream:
            assert stream.getparams()[:4] == (channels, 2, 48000, frames)
            return np.frombuffer(stream.readframes(frames), '<i2').reshape(frames, channels)

    layer = samples('layer.wav', 24000)
    assert not layer[[0, -1]].any()
    assert np.allclose(layer[12000], 4096 / source_channels, atol=5)
    expected = original.copy()
    expected[12000:36000] += layer
    np.testing.assert_array_equal(samples('mix.wav', 48000), expected)
    np.testing.assert_array_equal(audio.T.numpy() * 32768, original)


@pytest.mark.parametrize('value, frames', [(0., 4800), (float('nan'), 4800), (0.9, 4800), (0.1, 4801)])
def test_layer_rejects_invalid_pcm(tmp_path, monkeypatch, value, frames):
    monkeypatch.setattr(clips, 'synthesis', lambda *_: (torch.full((1, frames), value), 48000))
    with pytest.raises(ValueError):
        clips.layer(dict(start=0, end=4800, level=100), None, torch.full((1, 4800), 0.25), 48000, tmp_path)
    assert not list(tmp_path.iterdir())
