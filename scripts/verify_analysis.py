"""Run one real offline analysis on authorized audio. Keep results private."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backends.ace_step.audio_tasks import DEMUCS, PINS, STEMS, CLEAN, CLEAN_BLOB


def inspect_output(source, directory, model):
    if model == CLEAN:
        with wave.open(str(source)) as a, wave.open(str(directory/'clean.wav')) as b:
            if a.getparams() != b.getparams():
                raise ValueError('Speech alignment mismatch')
            changed = audible = False
            while original := a.readframes(65536):
                result = b.readframes(65536)
                if len(result) != len(original):
                    raise ValueError('Truncated output')
                changed |= original != result
                audible |= any(result)
            if not changed or not audible:
                raise ValueError('Invalid output')
            return {'frames': b.getnframes(), 'rate': b.getframerate(), 'channels': b.getnchannels()}
    if model != DEMUCS:
        text = (directory/'transcript.txt').read_text(encoding='utf-8').strip()
        if not text:
            raise ValueError('Missing transcript')
        return {'characters': len(text), 'timed': all((directory/f'transcript.{ext}').is_file()
                                                     for ext in ('srt', 'vtt'))}
    with wave.open(str(source)) as audio:
        expected = audio.getparams()
    hashes = {}
    for stem in STEMS:
        with wave.open(str(directory/(stem+'.wav'))) as audio:
            if audio.getparams() != expected:
                raise ValueError('Stem alignment mismatch')
            digest = hashlib.sha256()
            nonzero = False
            while chunk := audio.readframes(65536):
                digest.update(chunk)
                nonzero |= any(chunk)
            if not nonzero or audio.tell() != expected.nframes:
                raise ValueError('Silent or truncated stem')
            hashes[stem] = digest.hexdigest()
    if len(set(hashes.values())) < len(STEMS):
        raise ValueError('Duplicate stems')
    return {'frames': expected.nframes, 'rate': expected.framerate, 'channels': expected.nchannels,
            'distinct_stems': len(hashes)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', choices=[DEMUCS, CLEAN, *PINS])
    parser.add_argument('checkpoint', type=Path)
    parser.add_argument('audio', type=Path)
    parser.add_argument('--sha256', default='')
    args = parser.parse_args()
    base = ROOT/'gpu-validation'/('analysis-'+uuid.uuid4().hex)
    base.mkdir(mode=0o700, parents=True)
    request = dict(op='audio_task', id='result', output=str(base),
                   params=dict(directory=str(args.checkpoint.resolve()), source=str(args.audio.resolve()),
                               model=args.model, sha256=args.sha256))
    started = time.monotonic()
    worker = ROOT/'backends/ace_step/local_worker.py'
    process = subprocess.run([sys.executable, '-B', '-u', worker],
                             input=json.dumps(request)+'\n{"op":"shutdown"}\n',
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             text=True, timeout=3600, check=True)
    events = [json.loads(line) for line in process.stdout.splitlines()]
    if not any(e.get('event') == 'result' and e.get('request_id') == 'result' for e in events):
        raise SystemExit('Worker did not return a result. Check model pins, dependencies and memory.')
    report = dict(model=args.model, revision=CLEAN_BLOB if args.model == CLEAN else PINS.get(args.model, {}).get('revision', args.sha256),
                  device='cpu', seconds=time.monotonic()-started,
                  quality='human review pending', **inspect_output(args.audio, base/'result', args.model))
    (base/'metrics.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(base.name, json.dumps(report))


if __name__ == '__main__':
    main()
