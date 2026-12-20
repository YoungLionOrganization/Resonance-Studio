import math
from pathlib import Path

DEFAULTS = dict(task_type='text2music', model='', audio_duration=60, bpm=0, key_scale='', time_signature='', vocal_language='en', audio_format='wav', batch_size=1, inference_steps=8, guidance_scale=7., shift=3., infer_method='ode', timesteps='', use_adg=False, cfg_interval_start=0., cfg_interval_end=1., use_random_seed=True, seed=-1, thinking=True, use_format=False, lm_temperature=.85, lm_cfg_scale=2.5, lm_negative_prompt='NO USER INPUT', lm_top_k=0, lm_top_p=.9, lm_repetition_penalty=1., use_cot_metas=True, use_cot_caption=True, use_cot_language=True, constrained_decoding=True, constrained_decoding_debug=False, allow_lm_batch=True, audio_cover_strength=1., repainting_start=0., repainting_end=-1., chunk_mask_mode='auto', instruction='', audio_code_string='', sample_mode=False, sample_query='')


def validate_repaint(params):
    if params.get('task_type') != 'repaint':
        return
    start = params.get('repainting_start', 0)
    end = params.get('repainting_end', -1)
    if any(type(t) not in (float, int) or not -1 <= t <= 3600 or not math.isfinite(t)
           for t in (start, end)) or start < 0 or (end != -1 and end <= start):
        raise ValueError('Invalid repaint range. Use 0–3600 seconds and a later end or -1.')


def payload(values, prompt, lyrics, instrumental, source='', reference=''):
    p = {**DEFAULTS, **values}
    p['prompt'], p['lyrics'] = prompt.strip(), '[inst]' if instrumental else lyrics.strip()
    if p['task_type'] == 'text2music' and not (p['prompt'] or p['lyrics'] or p['sample_mode']):
        raise ValueError('Bir müzik açıklaması veya şarkı sözü girin.')
    if p['sample_mode'] and (p['task_type'] != 'text2music' or instrumental):
        raise ValueError('Otomatik taslak modu yalnızca vokalli metinden müzik üretiminde kullanılabilir.')
    if p['task_type'] != 'text2music' and not source:
        raise ValueError('Bu işlem için kaynak ses seçin.')
    for path in (source, reference):
        if path and not Path(path).is_file(): raise ValueError(f'Ses dosyası bulunamadı: {path}')
    validate_repaint(p)
    if p['cfg_interval_start'] > p['cfg_interval_end']:
        raise ValueError('CFG başlangıç değeri bitişten büyük olamaz.')
    if p['seed'] < 0 and not p['use_random_seed']:
        raise ValueError('Sabit seed için sıfır veya pozitif sayı girin.')
    if p['timesteps'].strip():
        try: times = [float(x) for x in p['timesteps'].split(',')]
        except ValueError: raise ValueError('Timesteps virgülle ayrılmış sayı dizisi olmalı.')
        if len(times)<2 or any(not 0<=x<=1 for x in times) or any(a<=b for a,b in zip(times,times[1:])):
            raise ValueError('Timesteps 0–1 aralığında azalan bir dizi olmalı.')
    if p['task_type'] in ('cover','repaint','extract'): p['thinking'] = False
    if p['audio_duration'] == 0: p.pop('audio_duration')
    if p['bpm'] == 0: p.pop('bpm')
    if not p['model']: p.pop('model')
    for key in ('key_scale','time_signature','timesteps','instruction','audio_code_string','sample_query'):
        if not p[key]: p.pop(key)
    return p
