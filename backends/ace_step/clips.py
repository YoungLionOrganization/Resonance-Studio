"""Explicit local text-to-clip operations. No voice references or downloads."""
import os
import wave
from pathlib import Path

QWEN = 'Qwen3-TTS-12Hz-1.7B-CustomVoice'
VOX = 'VoxCPM2'
EFFECT = 'stable-audio-open-1.0'


def validate(params, total, rate):
    start, end = params['start'], params['end']
    if (type(start) is not int or type(end) is not int or not 0 <= start < end <= total
            or not 0 < len(params['text'].strip()) <= 500
            or type(params['seed']) is not int or not 0 <= params['seed'] <= 2147483647
            or type(params['level']) is not int or not 1 <= params['level'] <= 100):
        raise ValueError('Invalid clip parameters')
    if params['model'] == EFFECT:
        if params.get('licensed') is not True or not rate <= end-start <= 47*rate:
            raise ValueError('Confirm model terms and a 1–47 s selection')
    if params['model'] in (QWEN, VOX) and params.get('authorized') is not True:
        raise ValueError('Voice authorization required')
    if params['model'] == QWEN and params['speaker'] not in ('Ryan', 'Vivian'):
        raise ValueError('Unsupported stock speaker')


def synthesis(params, directory, duration):
    import torch
    model, text = params['model'], params['text']
    torch.manual_seed(params['seed'])
    if model == EFFECT:
        from diffusers import StableAudioPipeline
        pipe = StableAudioPipeline.from_pretrained(str(directory), local_files_only=True,
                                                    torch_dtype=torch.float32, use_safetensors=True)
        result = pipe(prompt=text, audio_end_in_s=duration, num_inference_steps=100,
                      generator=torch.Generator('cpu').manual_seed(params['seed']))
        return result.audios[0].cpu(), pipe.vae.sampling_rate
    if model == QWEN:
        from qwen_tts import Qwen3TTSModel
        engine = Qwen3TTSModel.from_pretrained(str(directory), device_map='cpu',
                                                dtype=torch.float32, attn_implementation='eager',
                                                local_files_only=True)
        clips, rate = engine.generate_custom_voice(text=text, language='Auto', speaker=params['speaker'])
        return torch.as_tensor(clips[0]).reshape(1, -1), rate
    if model != VOX or tuple(map(int, torch.__version__.split('.')[:2])) < (2, 6):
        raise ValueError('Unsupported speech engine')
    from voxcpm import VoxCPM
    previous = os.environ.get('TORCH_FORCE_WEIGHTS_ONLY_LOAD')
    os.environ['TORCH_FORCE_WEIGHTS_ONLY_LOAD'] = '1'
    try:
        engine = VoxCPM.from_pretrained(str(directory), load_denoiser=False, local_files_only=True,
                                       optimize=False, device='cpu')
        clip = engine.generate(text=text, cfg_value=2.0, inference_timesteps=10)
        return torch.as_tensor(clip).reshape(1, -1), engine.tts_model.sample_rate
    finally:
        if previous is None:
            os.environ.pop('TORCH_FORCE_WEIGHTS_ONLY_LOAD', None)
        else:
            os.environ['TORCH_FORCE_WEIGHTS_ONLY_LOAD'] = previous


def layer(params, directory, audio, rate, folder):
    import torch
    from torchaudio.functional import resample
    start, end = params['start'], params['end']
    with torch.inference_mode():
        clip, original_rate = synthesis(params, directory, (end-start)/rate)
        clip = resample(clip.float(), original_rate, rate)
        if clip.shape[0] not in (1, 2) or not clip.isfinite().all():
            raise ValueError('Invalid clip')
        count = clip.shape[-1]
        if count < rate//100 or count > end-start:
            raise ValueError('Clip does not fit selection')
        if audio.shape[0] == 1:
            clip = clip.mean(dim=0, keepdim=True)
        else:
            clip = clip.expand(2, -1)
        fade = rate//200
        ramp = torch.linspace(0, 1, fade)
        gain = torch.ones(count) * (params['level']/100)
        gain[:fade] *= ramp
        gain[-fade:] *= ramp.flip(0)
        layer_pcm = (clip * gain * 32768).round()
        mix = audio * 32768
        mix[:, start:start+count] += layer_pcm
        if not layer_pcm.any() or any(x.min() < -32768 or x.max() > 32767 for x in (layer_pcm, mix)):
            raise ValueError('Silent clip or clipping')
        for name, value in [('layer', layer_pcm), ('mix', mix)]:
            with wave.open(str(Path(folder)/(name+'.wav')), 'wb') as stream:
                stream.setparams((value.shape[0], 2, rate, value.shape[1], 'NONE', ''))
                stream.writeframes(value.T.contiguous().numpy().astype('<i2').tobytes())
