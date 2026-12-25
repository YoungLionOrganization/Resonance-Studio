"""Offline CPU tasks in the existing worker. No automatic installation or downloads."""
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable
import hashlib
import io
import os
from pathlib import Path
import re
import tempfile
import wave

if __package__:
    from .speech_models import PINS
    from .clip_models import CLIPS
    from . import clips, rvc
else:
    from speech_models import PINS
    from clip_models import CLIPS
    import clips, rvc

STEMS = ('drums', 'bass', 'other', 'vocals')
DEMUCS = 'hdemucs_high_trained'
CLEAN = 'DeepFilterNet3'
CLEAN_BLOB = 'ea53bac00d064378451d0201d573f44f05f1d746'


def verify(directory, files):
    for name, expected in files.items():
        path = directory / name
        if not path.is_file():
            raise ValueError('Incomplete local model')
        digest = hashlib.sha256()
        if len(expected) == 40:
            digest = hashlib.sha1(f'blob {path.stat().st_size}\0'.encode())
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(chunk)
        if digest.hexdigest() != expected:
            raise ValueError('Model revision mismatch')


def stamp(seconds, separator):
    total = round(seconds * 1000)
    minutes, ms = divmod(total, 60000)
    return f'{minutes//60:02}:{minutes%60:02}:{ms//1000:02}{separator}{ms%1000:03}'


def transcript(folder, text, chunks, duration):
    if not text.strip():
        raise ValueError('Empty transcript')
    (folder / 'transcript.txt').write_text(text.strip() + '\n', encoding='utf-8')
    previous = 0
    cues = []
    for item in chunks:
        a, b = item['timestamp']
        line = ' '.join(item['text'].split())
        if (a is None or b is None or not line or not previous <= a < b <= duration
                or round(a * 1000) == round(b * 1000)):
            return  # Never invent missing timestamps.
        cues.append((a, b, line))
        previous = b
    if cues:
        for ext, sep, header in [('vtt', '.', 'WEBVTT\n\n'), ('srt', ',', '')]:
            data = ''.join(f'{i}\n{stamp(a, sep)} --> {stamp(b, sep)}\n{line}\n\n'
                           for i, (a, b, line) in enumerate(cues, 1))
            (folder / ('transcript.' + ext)).write_text(header + data, encoding='utf-8')


def separate(audio, rate, folder, checkpoint, emit):
    import torch
    import torchaudio
    from safetensors.torch import load_file

    model = torchaudio.models.hdemucs_high(sources=list(STEMS))
    model.load_state_dict(load_file(str(checkpoint)), strict=True)
    model.eval()
    length = audio.shape[-1]
    mix = audio.expand(2, -1)
    if rate != 44100:
        mix = torchaudio.functional.resample(mix, rate, 44100)
    step, pad = 44100 * 6, 44100
    output = torch.zeros(4, 2, mix.shape[-1])
    weights = torch.zeros(mix.shape[-1])
    with torch.inference_mode():
        for start in range(0, mix.shape[-1], step):
            block = mix[:, start:start + step + pad]
            size = block.shape[-1]
            padded = torch.nn.functional.pad(block, (0, step + pad - size))
            stems = model(padded.unsqueeze(0))[0, :, :, :size]
            window = torch.hann_window(step + pad)[:size].clamp_min(1e-5)
            output[:, :, start:start + size] += stems * window
            weights[start:start + size] += window
            emit('progress', value=(start + size) / mix.shape[-1])
    output /= weights
    if rate != 44100:
        output = torchaudio.functional.resample(output, 44100, rate)
    if audio.shape[0] == 1:
        output = output.mean(dim=1, keepdim=True)
    for name, tensor in zip(STEMS, output):
        data = (tensor[:, :length] * 32768).round()
        if (data.shape != audio.shape or not data.isfinite().all() or data.max() > 32767
                or data.min() < -32768 or not data.any() or torch.equal(data, audio * 32768)):
            raise ValueError('Invalid separated stem')
        with wave.open(str(folder / (name + '.wav')), 'wb') as stream:
            stream.setparams((audio.shape[0], 2, rate, length, 'NONE', ''))
            stream.writeframes(data.T.contiguous().numpy().astype('<i2').tobytes())


def clean_speech(audio, folder, directory):
    import zipfile
    import torch
    from df.enhance import enhance, init_df

    if torch.cuda.is_available() or torch.backends.mps.is_available():
        raise ValueError('Use a CPU-only environment for speech cleanup')
    version = tuple(int(piece) for piece in torch.__version__.split('.')[:2])
    if version < (2, 6):
        raise ValueError('A current weights-only PyTorch loader is required')
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        with zipfile.ZipFile(directory / (CLEAN + '.zip')) as archive:
            archive.extractall(tmp)
        config, = Path(tmp).rglob('config.ini')
        previous = os.environ.get('TORCH_FORCE_WEIGHTS_ONLY_LOAD')
        os.environ['TORCH_FORCE_WEIGHTS_ONLY_LOAD'] = '1'
        try:
            model, state, *_ = init_df(str(config.parent), log_file=None, log_level='ERROR')
        finally:
            if previous is None:
                os.environ.pop('TORCH_FORCE_WEIGHTS_ONLY_LOAD', None)
            else:
                os.environ['TORCH_FORCE_WEIGHTS_ONLY_LOAD'] = previous
        if state.sr() != 48000:
            raise ValueError('Unexpected cleanup model rate')
        with torch.inference_mode():
            cleaned = enhance(model, state, audio, pad=True)
    data = (cleaned * 32768).round()
    if (data.shape != audio.shape or not data.isfinite().all() or data.max() > 32767
            or data.min() < -32768 or not data.any() or torch.equal(data, audio * 32768)):
        raise ValueError('Invalid denoised speech')
    with wave.open(str(folder / 'clean.wav'), 'wb') as stream:
        stream.setparams((audio.shape[0], 2, 48000, audio.shape[1], 'NONE', ''))
        stream.writeframes(data.T.contiguous().numpy().astype('<i2').tobytes())


def speech(audio, rate, folder, model, directory):
    import torch
    from torchaudio.functional import resample
    mono = resample(audio.mean(dim=0), rate, 16000).numpy()
    if model == 'Qwen3-ASR-1.7B':
        from qwen_asr import Qwen3ASRModel
        recognizer = Qwen3ASRModel.from_pretrained(str(directory), dtype=torch.float32,
                                                   device_map='cpu', local_files_only=True,
                                                   max_inference_batch_size=1, max_new_tokens=2048)
        result = recognizer.transcribe(audio=(mono, 16000), language=None)
        transcript(folder, result[0].text, [], len(mono)/16000)
    else:
        from transformers import pipeline
        recognizer = pipeline('automatic-speech-recognition', model=str(directory), device=-1,
                              trust_remote_code=False, model_kwargs={'local_files_only': True,
                                                                     'use_safetensors': True})
        result = recognizer(mono, return_timestamps=True, generate_kwargs={'task': 'transcribe'})
        transcript(folder, result['text'], result.get('chunks', []), len(mono)/16000)


@dataclass(frozen=True)
class AudioAdapter:
    capability: str
    ram_gib: int
    checkpoints: Callable
    run: Callable
    layouts: tuple
    device: str = 'cpu'

    def outputs(self, stage, rate, channels, frames, params):
        paths = sorted(stage.iterdir())
        names = [path.name for path in paths]
        if frozenset(names) not in self.layouts:
            raise ValueError('Unexpected adapter outputs')
        seen = set()
        for path in paths:
            if path.is_symlink() or not path.is_file() or not path.stat().st_size:
                raise ValueError('Invalid adapter output')
            if path.suffix != '.wav':
                if not path.read_text(encoding='utf-8').strip():
                    raise ValueError('Empty transcript')
                continue
            with wave.open(str(path), 'rb') as stream:
                count = stream.getnframes()
                if (stream.getframerate(), stream.getnchannels(), stream.getsampwidth()) != (rate, channels, 2):
                    raise ValueError('Unexpected adapter PCM format')
                if path.name == 'layer.wav':
                    if not rate//100 <= count <= params['end'] - params['start']:
                        raise ValueError('Invalid layer duration')
                elif count != frames:
                    raise ValueError('Unaligned adapter output')
                digest = hashlib.sha256()
                remaining = count
                while remaining:
                    take = min(remaining, 65536)
                    block = stream.readframes(take)
                    if len(block) != take * channels * 2:
                        raise ValueError('Truncated adapter output')
                    if self.capability == 'separate':
                        digest.update(block)
                    remaining -= take
                if self.capability == 'separate':
                    if digest.digest() in seen:
                        raise ValueError('Duplicate stems')
                    seen.add(digest.digest())
        return names


def demucs_files(params):
    checksum = params.get('sha256', '')
    if not re.fullmatch('[0-9a-f]{64}', checksum):
        raise ValueError('Expected trusted safetensors SHA-256')
    return {DEMUCS + '.safetensors': checksum}


def run_stems(params, directory, audio, rate, stage, emit):
    separate(audio, rate, stage, directory / (DEMUCS + '.safetensors'),
             lambda event, value: emit(event, value=0.1 + 0.8 * value))


def run_cleanup(params, directory, audio, rate, stage, emit):
    clean_speech(audio, stage, directory)


def run_asr(params, directory, audio, rate, stage, emit):
    speech(audio, rate, stage, params['model'], directory)


def run_clip(params, directory, audio, rate, stage, emit):
    clips.layer(params, directory, audio, rate, stage)


def pinned(model):
    files = (PINS if model in PINS else CLIPS)[model]['files']
    return lambda params: files


TEXT = (frozenset({'transcript.txt'}),)
SUBTITLES = frozenset({'transcript.txt', 'transcript.srt', 'transcript.vtt'})
LAYER = (frozenset({'layer.wav', 'mix.wav'}),)
ADAPTERS = {
    'RVC': AudioAdapter('voice_conversion', 8, rvc.checkpoints, rvc.run,
                        (frozenset({'converted.wav'}),)),
    DEMUCS: AudioAdapter('separate', 4, demucs_files, run_stems,
                         (frozenset(name + '.wav' for name in STEMS),)),
    'whisper-large-v3-turbo': AudioAdapter('transcribe', 7, pinned('whisper-large-v3-turbo'),
                                           run_asr, TEXT + (SUBTITLES,)),
    CLEAN: AudioAdapter('denoise', 4, lambda params: {CLEAN + '.zip': CLEAN_BLOB},
                        run_cleanup, (frozenset({'clean.wav'}),)),
    clips.EFFECT: AudioAdapter('sound_effect', 12, pinned(clips.EFFECT), run_clip, LAYER),
    'Qwen3-ASR-1.7B': AudioAdapter('transcribe', 12, pinned('Qwen3-ASR-1.7B'), run_asr, TEXT),
    clips.QWEN: AudioAdapter('synthesize_speech', 12, pinned(clips.QWEN), run_clip, LAYER),
    clips.VOX: AudioAdapter('synthesize_speech', 12, pinned(clips.VOX), run_clip, LAYER),
}


@contextmanager
def offline_task():
    previous = {key: os.environ.get(key) for key in ('HF_HUB_OFFLINE', 'TRANSFORMERS_OFFLINE')}
    try:
        for key in previous:
            os.environ[key] = '1'
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def vocal_followup(params):
    if 'followup' not in params:
        return None
    step = params['followup']
    if (params['model'] != DEMUCS or not isinstance(step, dict)
            or set(step) != {'model', 'directory'}
            or step['model'] not in ('whisper-large-v3-turbo', 'Qwen3-ASR-1.7B')
            or not isinstance(step['directory'], str)):
        raise ValueError('Invalid vocal transcription step')
    directory = Path(step['directory'])
    if not directory.is_absolute() or not directory.is_dir():
        raise ValueError('Choose a local transcription directory')
    return step


def validate_paths(request):
    """Reject malformed jobs without releasing a resident generation model."""
    params = request['params']
    job = request.get('id')
    if not isinstance(job, str) or not re.fullmatch('[a-zA-Z0-9_-]{1,128}', job):
        raise ValueError('Invalid audio job ID')
    try:
        vocal_followup(params)
        source = Path(params.get('source', ''))
        directory = Path(params.get('directory', ''))
        root = Path(request.get('output', ''))
        dest = root / job
        if not source.is_absolute() or not source.is_file():
            raise ValueError('Choose an existing audio source')
        if not directory.is_absolute() or not directory.is_dir():
            raise ValueError('Choose a local model directory')
        if not root.is_absolute() or not root.is_dir() or dest.exists() or dest.is_symlink():
            raise ValueError('Choose an existing output folder and a new job ID')
    except (OSError, TypeError):
        raise ValueError('Invalid audio task paths') from None


def pcm_tensor(raw, n, channels):
    import torch
    return torch.frombuffer(raw, dtype=torch.int16).view(n, channels).T.float() / 32768


def execute(request, emit):
    step = vocal_followup(request['params'])
    if step is None:
        return execute_single(request, emit)
    validate_paths(request)
    root = Path(request['output'])
    dest = root / request['id']
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp) / 'stems'
        stems = execute_single(dict(request, output=tmp, id='stems'),
                               lambda event, value: emit(event, value=value / 2))
        admit(step['model'])
        params = dict(step, source=str(stage / 'vocals.wav'))
        texts = execute_single(dict(params=params, output=tmp, id='text'),
                               lambda event, value: emit(event, value=(1 + value) / 2))
        for result in texts:
            path = Path(result['path'])
            path.rename(stage / path.name)
        if dest.exists() or dest.is_symlink():
            raise ValueError('Cannot publish task output')
        stage.rename(dest)
        return [dict(item, path=str(dest / Path(item['path']).name)) for item in stems + texts]


def execute_single(request, emit):
    params = request['params']
    model = params['model']
    job = request['id']
    adapter = ADAPTERS.get(model)
    if adapter is None or not re.fullmatch('[a-zA-Z0-9_-]{1,128}', job):
        raise ValueError('Unknown model or job')
    directory = Path(params['directory'])
    if not directory.is_absolute() or not directory.is_dir():
        raise ValueError('Choose a local model directory')
    source = params['source']
    if model == 'RVC':
        if params.get('authorized') is not True:
            raise ValueError('Voice and source authorization required')
        # Decode the verified bytes, never reopen a mutable path for inference.
        with Path(source).open('rb') as stream:
            data = stream.read(16*1024*1024 + 1)
        if len(data) > 16*1024*1024 or hashlib.sha256(data).hexdigest() != params.get('source_sha256'):
            raise ValueError('RVC source changed')
        source = io.BytesIO(data)
        del data
    with wave.open(source, 'rb') as src:
        n, channels, rate = src.getnframes(), src.getnchannels(), src.getframerate()
        if (not rate <= n <= 120 * rate or rate not in (44100, 48000)
                or src.getsampwidth() != 2 or channels not in (1, 2)):
            raise ValueError('Expected 1–120 seconds PCM16 at 44.1 or 48 kHz')
        raw = bytearray(src.readframes(n))
        if len(raw) != n * channels * 2:
            raise ValueError('Truncated input')
    if model == 'RVC':
        source.close()
    if params.get('device', adapter.device) != adapter.device:
        raise ValueError('Unsupported adapter device')
    if model in CLIPS:
        clips.validate(params, n, rate)
    elif model == CLEAN and rate != 48000:
        raise ValueError('Use 48 kHz speech')
    verify(directory, adapter.checkpoints(params))
    root = Path(request['output'])
    dest = root / job
    if not root.is_absolute() or not root.is_dir() or dest.exists():
        raise ValueError('Choose an existing output folder and a new job ID')
    with tempfile.TemporaryDirectory(dir=root) as tmp, offline_task():
        stage = Path(tmp) / 'result'
        stage.mkdir()
        if model == 'RVC':
            params = dict(params, channels=channels)
            audio = raw
        else:
            audio = pcm_tensor(raw, n, channels)
        emit('progress', value=0.1)
        adapter.run(params, directory, audio, rate, stage, emit)
        emit('progress', value=0.9)
        names = adapter.outputs(stage, rate, channels, n, params)
        if dest.exists() or dest.is_symlink():
            raise ValueError('Cannot publish task output')
        metas = {'model': model}
        if model == 'RVC':
            metas['output_sha256'] = hashlib.sha256((stage/'converted.wav').read_bytes()).hexdigest()
        stage.rename(dest)
        return [{'path': str(dest / name), 'metas': metas} for name in names]


def admit(model):
    if __package__:
        from .system_probe import system_memory
    else:
        from system_probe import system_memory
    free = system_memory(include_cpu=False)['ram_free']
    try:
        limit = Path('/sys/fs/cgroup/memory.max').read_text().strip()
        if limit.isdigit():
            used = int(Path('/sys/fs/cgroup/memory.current').read_text())
            available = (int(limit) - used) / 2**30
            free = min(free, available) if free is not None else available
    except OSError:
        pass
    if free is None or free < ADAPTERS[model].ram_gib:
        raise RuntimeError('Insufficient measured RAM for CPU analysis')


def run_task(request, emit):
    from contextlib import redirect_stderr, redirect_stdout
    model = request.get('params', {}).get('model')
    if model not in ADAPTERS:
        raise ValueError('Unsupported local model')
    admit(model)
    try:
        with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
            return execute(request, emit)
    except ImportError:
        raise RuntimeError('Missing local CPU analysis dependencies') from None
    except (Exception, SystemExit):
        raise RuntimeError('Check the pinned local model, PCM input and output storage') from None
