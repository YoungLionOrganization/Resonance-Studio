"""Local single-speaker RVC v2, 40 kHz F0 ONNX export, CPU only."""
import hashlib
import json
import math
from pathlib import Path
import re
import wave


def checkpoints(params):
    if params.get('authorized') is not True:
        raise ValueError('Voice and source authorization required')
    for key, low, high in [('pitch', -24, 24), ('index_percent', 0, 100)]:
        if type(params.get(key)) is not int or not low <= params[key] <= high:
            raise ValueError('Invalid RVC settings')
    root = Path(params['directory'])
    with (root/'rvc.json').open('rb') as f:
        data = f.read(4097)
    if len(data) > 4096 or hashlib.sha256(data).hexdigest() != params.get('manifest_sha256'):
        raise ValueError('Untrusted RVC manifest')
    files = json.loads(data)
    required = {'voice.onnx', 'content.onnx'}
    if params['index_percent']:
        required.add('index.npy')
    if not isinstance(files, dict) or not required <= files.keys() <= required | {'index.npy'}:
        raise ValueError('Invalid RVC manifest')
    for name in required:
        path = root/name
        if (not isinstance(files[name], str) or not re.fullmatch('[a-f0-9]{64}', files[name])
                or path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 2**30):
            raise ValueError('Invalid RVC asset')
    return {name: files[name] for name in required}


def pitch_track(samples, count, pitch):
    import numpy as np
    from scipy.signal import correlate, find_peaks
    # 10 ms hops, 60 ms Hann windows at 16 kHz.
    padded = np.pad(samples, 480)
    window = np.hanning(960)
    result = np.zeros(count, dtype=np.float32)
    for i in range(count):
        frame = padded[i*160:i*160+960]
        signal = (frame-frame.mean()) * window
        corr = correlate(signal, signal, method='fft')[959:1281]
        peaks, _ = find_peaks(corr, height=max(1e-6, corr[0]*0.35))
        peaks = peaks[peaks >= 15]
        if peaks.size:
            lag = peaks[np.argmax(corr[peaks])]
            result[i] = 16000 / lag * 2**(pitch/12)
    return result


def retrieve(features, data, weight):
    import io
    import numpy as np
    index = np.load(io.BytesIO(data), allow_pickle=False)
    if (not isinstance(index, np.ndarray) or index.dtype != np.float32 or index.ndim != 2
            or index.shape[1] != 768 or not 8 <= len(index) <= 65536 or not np.isfinite(index).all()):
        raise ValueError('Invalid RVC feature bank')
    norms = (index*index).sum(axis=1)
    for start in range(0, len(features), 32):
        batch = features[start:start+32]
        dist = norms + (batch*batch).sum(axis=1, keepdims=True) - 2*(batch @ index.T)
        neighbors = np.argpartition(dist, 7, axis=1)[:, :8]
        scores = np.maximum(np.take_along_axis(dist, neighbors, axis=1), 1e-6)**-2
        scores /= scores.sum(axis=1, keepdims=True)
        batch[:] = batch*(1-weight) + weight*(index[neighbors]*scores[..., None]).sum(axis=1)


def run(params, directory, raw, rate, stage, emit):
    import numpy as np
    import onnxruntime as ort
    from scipy.signal import resample_poly

    files = checkpoints(params)

    def asset(name):
        data = (directory/name).read_bytes()
        if hashlib.sha256(data).hexdigest() != files[name]:
            raise ValueError('RVC asset changed')
        return data

    def session(name):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        return ort.InferenceSession(asset(name), options, providers=['CPUExecutionProvider'])

    channels = params['channels']
    original = np.frombuffer(raw, '<i2').reshape(-1, channels)
    if len(original) > 50*rate:
        raise ValueError('Use at most 50 seconds of vocals')
    audio = original.mean(axis=1, dtype=np.float32)/32768
    divisor = math.gcd(rate, 16000)
    mono = resample_poly(audio, 16000//divisor, rate//divisor).astype(np.float32)
    encoder = session('content.onnx')
    features = encoder.run(None, {encoder.get_inputs()[0].name: mono[None, None, :]})[0]
    del encoder
    if (features.ndim != 3 or features.shape[0] != 1 or features.shape[2] != 768
            or not np.isfinite(features).all() or abs(features.shape[1]*320-len(mono)) > 480):
        raise ValueError('Expected aligned 768-channel ContentVec features')
    emit('progress', value=0.35)
    if params['index_percent']:
        retrieve(features[0], asset('index.npy'), params['index_percent']/100)
    phone = np.repeat(features, 2, axis=1).astype(np.float32)
    count = phone.shape[1]
    f0 = pitch_track(mono, count, params['pitch'])
    low, high = np.log1p(np.array([50, 1100])/700)
    bins = np.rint(np.clip(1+254*(np.log1p(f0/700)-low)/(high-low), 1, 255)).astype(np.int64)
    emit('progress', value=0.6)
    voice = session('voice.onnx')
    out = voice.run(['audio'], dict(phone=phone, phone_lengths=np.array([count], np.int64),
                    pitch=bins[None], pitchf=f0[None], ds=np.array([0], np.int64),
                    rnd=np.random.default_rng(0).standard_normal((1, 192, count), dtype=np.float32)))[0].squeeze()
    if out.ndim != 1 or len(out) != count*400 or not np.isfinite(out).all():
        raise ValueError('Expected 40 kHz RVC output')
    converted = resample_poly(out, rate//100, 400)
    pcm = np.rint(np.pad(converted, (0, max(0, len(audio)-len(converted))))[:len(audio)]*32768)
    if not pcm.any() or pcm.min() < -32768 or pcm.max() > 32767:
        raise ValueError('Silent or clipped RVC output')
    data = np.repeat(pcm.astype('<i2'), channels).tobytes()
    if data == raw:
        raise ValueError('Unchanged RVC output')
    with wave.open(str(stage/'converted.wav'), 'wb') as stream:
        stream.setparams((channels, 2, rate, len(audio), 'NONE', ''))
        stream.writeframes(data)
