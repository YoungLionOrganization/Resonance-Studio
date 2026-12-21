"""Offline CPU tasks in the existing worker. No automatic installation or downloads."""
import hashlib
import os
from pathlib import Path
import re
import tempfile
import wave

if __package__:
    from .speech_models import PINS
    from .clip_models import CLIPS
    from . import clips
else:
    from speech_models import PINS
    from clip_models import CLIPS
    import clips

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


def execute(request, emit):
    params = request['params']
    model = params['model']
    job = request['id']
    if model not in (*PINS, *CLIPS, DEMUCS, CLEAN) or not re.fullmatch('[a-zA-Z0-9_-]{1,128}', job):
        raise ValueError('Unknown model or job')
    directory = Path(params['directory'])
    if not directory.is_absolute() or not directory.is_dir():
        raise ValueError('Choose a local model directory')
    with wave.open(params['source'], 'rb') as src:
        n, channels, rate = src.getnframes(), src.getnchannels(), src.getframerate()
        if (not rate <= n <= 120 * rate or rate not in (44100, 48000)
                or src.getsampwidth() != 2 or channels not in (1, 2)):
            raise ValueError('Expected 1–120 seconds PCM16 at 44.1 or 48 kHz')
        raw = bytearray(src.readframes(n))
        if len(raw) != n * channels * 2:
            raise ValueError('Truncated input')
    if model in CLIPS:
        clips.validate(params, n, rate)
        verify(directory, CLIPS[model]['files'])
    elif model == CLEAN:
        if rate != 48000:
            raise ValueError('Use 48 kHz speech')
        verify(directory, {CLEAN + '.zip': CLEAN_BLOB})
    elif model == DEMUCS:
        checksum = params.get('sha256', '')
        if not re.fullmatch('[0-9a-f]{64}', checksum):
            raise ValueError('Expected trusted safetensors SHA-256')
        verify(directory, {model + '.safetensors': checksum})
    else:
        verify(directory, PINS[model]['files'])
    root = Path(request['output'])
    dest = root / job
    if not root.is_absolute() or not root.is_dir() or dest.exists():
        raise ValueError('Choose an existing output folder and a new job ID')
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp) / 'result'
        stage.mkdir()
        os.environ['HF_HUB_OFFLINE'] = '1'
        os.environ['TRANSFORMERS_OFFLINE'] = '1'
        import torch
        audio = torch.frombuffer(raw, dtype=torch.int16).view(n, channels).T.float() / 32768
        if model in CLIPS:
            layer_args = (params, directory, audio, rate, stage)
            clips.layer(*layer_args)
        elif model == CLEAN:
            clean_speech(audio, stage, directory)
        elif model == DEMUCS:
            separate(audio, rate, stage, directory / (model + '.safetensors'), emit)
        else:
            speech(audio, rate, stage, model, directory)
        names = sorted(file.name for file in stage.iterdir() if file.stat().st_size)
        if not names or dest.exists():
            raise ValueError('Cannot publish task output')
        stage.rename(dest)
        return [{'path': str(dest / name), 'metas': {'model': model}} for name in names]


def run_task(request, emit):
    from contextlib import redirect_stderr, redirect_stdout
    if __package__:
        from .system_probe import system_memory
    else:
        from system_probe import system_memory
    required = {clips.QWEN: 12, clips.VOX: 12, clips.EFFECT: 12, CLEAN: 4, DEMUCS: 4, 'whisper-large-v3-turbo': 7, 'Qwen3-ASR-1.7B': 12}
    model = request.get('params', {}).get('model')
    if model not in required:
        raise ValueError('Unsupported local model')
    free = system_memory(include_cpu=False)['ram_free']
    try:
        limit = Path('/sys/fs/cgroup/memory.max').read_text().strip()
        if limit.isdigit():
            used = int(Path('/sys/fs/cgroup/memory.current').read_text())
            available = (int(limit) - used) / 2**30
            free = min(free, available) if free is not None else available
    except OSError:
        pass
    if free is None or free < required[model]:
        raise RuntimeError('Insufficient measured RAM for CPU analysis')
    try:
        with open(os.devnull, 'w') as sink, redirect_stdout(sink), redirect_stderr(sink):
            return execute(request, emit)
    except ImportError:
        raise RuntimeError('Missing local CPU analysis dependencies') from None
    except (Exception, SystemExit):
        raise RuntimeError('Check the pinned local model, PCM input and output storage') from None
