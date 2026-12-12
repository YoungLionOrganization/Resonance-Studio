"""Conservative hardware planning. No torch import and no checkpoint mutation."""
from pathlib import Path
from contextlib import contextmanager
import os
import json

if __package__:
    from .system_probe import GIB, system_memory
else:
    from system_probe import GIB, system_memory


def weight_gib(root, name):
    """Count final weight files, never partial downloads or duplicate hard links."""
    if not name or Path(name).name != name or name in ('.', '..'):
        return 0.0
    folder = Path(root) / name
    seen = set()
    sizes = {'safe': 0, 'other': 0}
    for file in folder.rglob('*'):
        if file.suffix not in ('.safetensors', '.bin', '.pt', '.pth'):
            continue
        try:
            stat = file.stat()
            identity = (stat.st_dev, stat.st_ino)
            if not file.is_file() or identity in seen:
                continue
            seen.add(identity)
            sizes['safe' if file.suffix == '.safetensors' else 'other'] += stat.st_size
        except OSError:
            continue
    return (sizes['safe'] or sizes['other']) / GIB


def workload(settings, raw, lm_required, need_dit=True):
    root = Path(settings['repo']).expanduser() / 'checkpoints'
    model = raw.get('model') or settings['config']
    lm = settings['lm']
    xl = 'xl' in model.lower()
    dit = (weight_gib(root, model) or (8.5 if xl else 4.4)) if need_dit else 0
    lm_size = (weight_gib(root, lm) or (7.5 if '4b' in lm.lower() else 3.5 if '1.7b' in lm.lower() else 1.2)) if lm_required else 0
    aux = sum(weight_gib(root, name) for name in ('vae', 'Qwen3-Embedding-0.6B')) if need_dit else 0
    return dict(model=model, lm=lm if lm_required else None, dit_gib=round(dit, 2),
                lm_gib=round(lm_size, 2), aux_gib=round(aux or (1.5 if need_dit else 0), 2),
                xl=xl and need_dit, large_lm=lm_size > 2.5, duration=raw.get('audio_duration'),
                task=raw.get('task_type', 'text2music'), need_dit=need_dit)


def lm_cache_geometry(config):
    """Bound ordinary full-attention Qwen BF16 caches; reject unknown layouts."""
    if config.get('model_type') not in ('qwen2','qwen3') or config.get('use_sliding_window'):
        return None
    if any(t != 'full_attention' for t in (config.get('layer_types') or [])):
        return None
    layers, heads, kv_heads = (config.get(k) for k in
                              ('num_hidden_layers','num_attention_heads','num_key_value_heads'))
    hidden = config.get('hidden_size')
    if not all(type(n) is int and 0 < n <= 256 for n in (layers,heads,kv_heads)):
        return None
    if type(hidden) is not int or not 0 < hidden <= 32768 or hidden % heads or heads % kv_heads:
        return None
    dim = config.get('head_dim',hidden//heads)
    context = config.get('max_position_embeddings')
    if type(dim) is not int or not 0 < dim <= 512 or type(context) is not int or context < 4096:
        return None
    # Two sequences cover ACE's serial CFG path. Never shorten the request.
    tokens, batch = 4096, 2
    layer = 2 * kv_heads * dim * 2 * tokens * batch / GIB
    return dict(layers=layers,kv_heads=kv_heads,head_dim=dim,tokens=tokens,batch=batch,
                host_gib=2*layers*layer+2.0,
                gpu_gib=1.5+min(4,layers)*layer)


def checkpoint_cache_geometry(settings):
    try:
        name = settings['lm']
        if not name or Path(name).name != name or name in ('.','..'):
            return None
        path = Path(settings['repo']).expanduser()/'checkpoints'/name/'config.json'
        if path.stat().st_size > 1024*1024:
            return None
        config = json.loads(path.read_text(encoding='utf-8'))
        return lm_cache_geometry(config) if isinstance(config,dict) else None
    except (OSError,ValueError,TypeError,KeyError):
        return None


def lm_cuda_budget(work, profile=None):
    """BF16 weights plus activation/KV/allocator headroom."""
    if profile and profile.get('lm_cache_offload'):
        return work['lm_gib'] + work['lm_cache_geometry']['gpu_gib']
    duration = work.get('duration') or 180
    return work['lm_gib'] + 1.5 + min(max(duration, 0), 600)/300


def select_lm_cache(profile, work, memory):
    """Use supported lossless cache offload only as a cold sequential fallback."""
    p = dict(profile, lm_cache_offload=False)
    geometry = work.get('lm_cache_geometry')
    if (not geometry or not p.get('desktop_policy') or p.get('policy_error')
            or not p.get('gpu_stage_lm_over_budget') or not p.get('sequential')
            or p.get('effective_lifecycle') != 'unloading_lazy' or p.get('lm_cpu')
            or not p.get('low_memory_lm') or p.get('desktop_strategy') not in ('stream','staged','sequential')):
        return p
    p['lm_cache_offload'] = True
    needed = lm_cuda_budget(work,p)
    available = memory.get('ram_free')
    if (needed < lm_cuda_budget(work) and p['desktop_usable_vram_gib'] >= needed
            and available is not None and available >= desktop_admission(work,p)):
        p['gpu_stage_lm_over_budget'] = False
    else:
        p['lm_cache_offload'] = False
    return p


def dit_cuda_budget(work):
    # Heuristic headroom, not measured activation size. Larger tasks need more.
    duration = work.get('duration') or 180
    extra = 0.75 if work['task'] != 'text2music' else 0
    return work['dit_gib'] + 1.0 + min(max(duration, 0), 600)/300 + extra


def desktop_reserves(profile, memory, total):
    """Reserve memory for other applications; swap is never an admission budget."""
    ram_total = memory.get('ram_total') or 16
    ram = profile.get('desktop_ram_reserve_mib', 0) / 1024
    vram = profile.get('desktop_vram_reserve_mib', 0) / 1024
    return (max(1.0, ram) if ram else min(8.0, max(2.0, ram_total * .15)),
            max(.25, vram) if vram else min(2.0, max(.5, total * .08)))


def desktop_profile(profile, work, memory, free, total, stage):
    """Choose a feasible placement, not just the smallest VRAM footprint."""
    p = dict(profile, vae_chunk=256, serial=True, backend='pt', quantization=None)
    requested = p.get('placement_policy', 'auto')
    if requested not in ('auto', 'resident', 'staged', 'stream', 'hybrid', 'sequential'):
        raise ValueError('Unknown placement policy: '+str(requested))
    ram_reserve, vram_reserve = desktop_reserves(p, memory, total)
    usable = max(0, free-vram_reserve)
    p.update(desktop_ram_reserve_gib=ram_reserve, desktop_vram_reserve_gib=vram_reserve,
             desktop_usable_vram_gib=usable, desktop_policy=True,
             placement_policy=requested, gpu_stage_lm_over_budget=False,
             policy_error=None, backed_whole=False)
    if not p['device'].startswith('cuda'):
        p.update(offload=False, offload_dit=False, streaming=False, lm_cpu=True, vae_cpu=True,
                 desktop_strategy='cpu', gpu_stage=False, stream_checkpoint_backing=False)
        if requested not in ('auto', 'hybrid'):
            p['policy_error']='Selected placement requires CUDA'
        return p
    combined = dit_cuda_budget(work) + work['aux_gib'] + (
        lm_cuda_budget(work) if work['lm_gib'] else 0)
    lm_fits = not work['lm_gib'] or usable >= lm_cuda_budget(work)
    dit_fits = not work['need_dit'] or usable >= dit_cuda_budget(work)
    # A minimum streaming workspace is a heuristic, not a guarantee.
    min_gpu = 2.5 if work['need_dit'] else 0
    available = memory.get('ram_free')
    hybrid_ram = work['dit_gib'] + 2*work['lm_gib'] + work['aux_gib'] + 1.5 + ram_reserve
    hybrid_fits = available is not None and available >= hybrid_ram
    strategy = requested
    if requested == 'auto':
        if stage == 'initial' and usable >= combined:
            strategy = 'resident'
        elif lm_fits and dit_fits and stage not in ('gpu_stage_stream','gpu_stage_single'):
            strategy = 'staged'
        elif lm_fits and usable >= min_gpu:
            strategy = 'stream'
        elif hybrid_fits and usable >= min_gpu and not p.get('verify_cuda_lm'):
            strategy = 'hybrid'
        else:
            strategy = 'stream'
    sequential = strategy == 'sequential'
    resident = strategy == 'resident'
    hybrid = strategy == 'hybrid'
    stream = work['need_dit'] and (strategy == 'stream' or ((hybrid or sequential) and not dit_fits))
    p.update(offload=not resident, offload_dit=not resident,
             lm_cpu=hybrid, vae_cpu=hybrid, gpu_stage=not hybrid,
             desktop_strategy=strategy, streaming=stream, sequential=sequential,
             backed_whole=bool(work['need_dit'] and strategy in ('staged','sequential') and not stream and p.get('stream_checkpoint_backing')))
    p['stream_checkpoint_backing'] = bool((stream or p['backed_whole']) and p.get('stream_checkpoint_backing'))
    if not resident:
        p['stream_reserve_mib'] = max(256, int(p.get('stream_reserve_mib',1536))) + int(vram_reserve*1024)
    if stage == 'gpu_stage_single':
        p['stream_max_blocks'] = 1
    if stage in ('gpu_stage_tiled','gpu_stage_stream','gpu_stage_single') or hybrid:
        p['vae_chunk'] = 128
    if sequential and (not work['need_dit'] or not work['lm_gib'] or work['task']!='text2music'):
        p['policy_error']='Sequential mode requires LM-assisted text2music'
    if resident and usable < combined:
        p['policy_error']='Resident GPU placement exceeds available VRAM budget'
    elif strategy == 'staged' and not dit_fits:
        p['policy_error']='Whole-component GPU placement exceeds available VRAM budget'
    if not hybrid and not lm_fits:
        p['gpu_stage_lm_over_budget'] = True
    if usable < min_gpu and not p['policy_error']:
        p['policy_error']='Insufficient VRAM for estimated decoder streaming workspace'
    return p


def settled_ram(required, sample, reclaim, pause, *, near=0.125):
    """Re-sample a marginal shortfall after reclaiming our own idle allocations.

    Never treat a tolerance as usable RAM; acceptance still requires the
    original threshold. A large shortfall or missing telemetry fails fast.
    """
    values=[sample()]
    if values[-1] is None or values[-1]>=required or required-values[-1]>near:
        return values
    reclaim()
    for _ in range(4):
        pause(.25)
        values.append(sample())
        if values[-1] is None or values[-1]>=required or required-values[-1]>near:
            break
    return values


def settled_vram(required, sample, pause, *, near=.375):
    """Bounded re-sampling of a marginal VRAM shortfall; never lower reserves."""
    values = [sample()]
    for _ in range(4):
        free = values[-1]
        if free is None or free >= required or required-free > near:
            break
        pause(.25)
        values.append(sample())
    return values


def isolated_dit_ram_required(work):
    # Main checkpoint and each auxiliary loader have separate lifetimes.
    # The auxiliary bound allows a temporary FP32 copy; not measured peaks.
    return max(work['dit_gib']+1.5, 2*work['aux_gib']+1.5)


def select_lifecycle(profile, work, memory):
    p=dict(profile)
    requested=p.get('lifecycle_policy','offloading')
    if requested not in ('auto','offloading','unloading','lazy','unloading_lazy'):
        raise ValueError('Unknown component lifecycle: '+str(requested))
    eligible=bool(work.get('lifecycle_eligible') and p['device'].startswith('cuda')
                  and p['desktop_strategy'] not in ('resident','hybrid','cpu'))
    selected=requested
    if requested=='auto':
        selected='offloading'
        if eligible:
            free=memory.get('ram_free')
            eager=ram_required(work,p)+p['desktop_ram_reserve_gib']
            if free is not None:
                if free<eager:
                    selected='unloading_lazy'
                elif free<eager+2:
                    selected='unloading'
                elif free<eager+5:
                    selected='lazy'
                else:
                    selected='offloading'
                if p.get('sequential'):
                    selected='unloading_lazy'
    p.update(lifecycle_policy=requested,effective_lifecycle=selected)
    if selected=='offloading':
        return p
    if not eligible:
        p['policy_error']='Component lifecycle requires compatible ACE CUDA text2music, staged or streaming placement'
        return p
    # The independent loaders operate without compile/quantization and
    # retain the upstream CPU-offload initialization contract.
    p.update(offload=True,offload_dit=True,quantization=None,serial=True)
    if selected=='unloading_lazy' and work['lm_gib']:
        p['sequential']=True
    elif p.get('sequential') and selected!='unloading_lazy':
        p['policy_error']='Sequential LM placement requires Unloading + Lazy or native offloading'
    return p


def placement_candidates(profile, work, memory, free, total, stage='initial'):
    """Explain cold admission for each policy without changing requested models."""
    rows = []
    available = memory.get('ram_free')
    strategies = ('resident','staged','stream','hybrid') if profile['device'].startswith('cuda') else ('auto',)
    for strategy in strategies:
        candidate = adapt_profile(dict(profile, placement_policy=strategy), work, memory, free, total, stage)
        candidate = select_lm_cache(select_lm_loader(candidate, work),work,memory)
        required = desktop_admission(work, candidate)
        reasons = []
        if candidate.get('policy_error'):
            reasons.append(candidate['policy_error'])
        if candidate.get('gpu_stage_lm_over_budget'):
            reasons.append('LM exceeds CUDA budget')
        if work['lm_gib'] and candidate['lm_cpu'] and profile.get('verify_cuda_lm'):
            reasons.append('CUDA LM execution required')
        if available is None:
            reasons.append('Host RAM availability unknown')
        elif available < required:
            reasons.append('Host RAM below cold admission estimate')
        rows.append(dict(strategy=candidate['desktop_strategy'], feasible=not reasons,
                         reasons=reasons, ram_required_gib=round(required,3),
                         ram_shortfall_gib=None if available is None else round(max(0,required-available),3),
                         lm_vram_required_gib=round(lm_cuda_budget(work,candidate),3) if work['lm_gib'] and not candidate['lm_cpu'] else 0,
                         lm_cache_offload=bool(candidate.get('lm_cache_offload')),
                         usable_vram_gib=round(candidate['desktop_usable_vram_gib'],3),
                         loader=candidate['effective_lm_loader'], lifecycle=candidate.get('effective_lifecycle')))
    return rows


def select_lm_loader(profile, work):
    """Separate checkpoint loading from runtime device placement."""
    p = dict(profile)
    requested = p.get('lm_loader_policy')
    if requested is None:  # preserve old clients and --low-memory-lm
        requested = 'bf16_host' if p.get('low_memory_lm') else 'standard'
    if requested not in ('auto','standard','bf16_host','direct_gpu'):
        raise ValueError('Unknown LM loader policy: '+str(requested))
    cuda_lm = p['device'].startswith('cuda') and not p['lm_cpu'] and p['backend']=='pt'
    root = Path(p['repo']).expanduser()/'checkpoints'/p['lm']
    safe = (root/'model.safetensors').is_file() or (root/'model.safetensors.index.json').is_file()
    effective = requested
    if not work['lm_gib']:
        effective = 'standard'
    elif requested == 'auto':
        # Prefer the physically validated low-memory host loader. Direct
        # GPU placement remains opt-in until checkpoint tests pass.
        effective = 'bf16_host' if cuda_lm and safe else 'standard'
    if effective in ('bf16_host','direct_gpu') and not (cuda_lm and safe):
        p['policy_error'] = 'Selected LM loader requires CUDA PyTorch and local safetensors'
    if effective == 'direct_gpu' and p['offload'] and not p.get('sequential'):
        p['policy_error'] = 'Direct GPU LM loading requires resident GPU placement (no LM CPU offload)'
    p.update(lm_loader_policy=requested, effective_lm_loader=effective,
             low_memory_lm=effective in ('bf16_host','direct_gpu'),
             direct_gpu_lm=effective=='direct_gpu')
    return p


def desktop_admission(work, profile, cache_hit=False):
    reserve = profile['desktop_ram_reserve_gib']
    if cache_hit:
        return warm_ram_required(work) + reserve
    lifecycle=profile.get('effective_lifecycle','offloading')
    if lifecycle=='unloading_lazy':
        cache_ram = work['lm_cache_geometry']['host_gib'] if profile.get('lm_cache_offload') else 0
        return max(isolated_dit_ram_required(work), lm_load_ram_required(work,profile) if work['lm_gib'] else 0,cache_ram)+reserve
    if lifecycle in ('lazy','unloading'):
        return ram_required(work,profile)+reserve
    if profile['desktop_strategy'] == 'cpu':
        # Conservatively allow FP32 copies for CPU models.
        return 2*(work['dit_gib']+work['lm_gib']+work['aux_gib']) + 1.5 + reserve
    if profile['desktop_strategy'] == 'resident':
        # Cold load can still require host staging, even for resident CUDA.
        return max(work['dit_gib'], work['lm_gib'], work['aux_gib']) + 1.5 + reserve
    if profile['desktop_strategy'] == 'sequential':
        # LM is released before DiT load; retain conservative per-phase estimates.
        return max(staged_ram_required(work,profile), lm_load_ram_required(work,dict(profile,lm_cpu=False))) + reserve
    if profile['desktop_strategy'] == 'hybrid':
        # CPU LM and VAE, GPU DiT: account for full FP32 LM host storage.
        return ram_required(work, profile) + reserve
    if profile.get('stream_checkpoint_backing'):
        return staged_ram_required(work, profile) + reserve
    return ram_required(work, profile) + reserve


def adapt_profile(profile, work, memory, free, total, stage='initial'):
    if profile.get('memory_mode') == 'adaptive':
        return select_lifecycle(desktop_profile(profile, work, memory, free, total, stage),work,memory)
    """Estimate headroom, not a promise of fit. Respect manual first attempt."""
    p = dict(profile, vae_chunk=None)
    if not p['device'].startswith('cuda') or (p.get('memory_mode') == 'manual' and stage == 'initial'):
        return p
    duration = work['duration'] or 180
    heavy = work['xl'] or work['dit_gib'] > 6 or work['task'] in ('extract','lego','complete','repaint','cover')
    if heavy and (free < 12 or total < 16):
        p.update(offload=True, offload_dit=True, serial=True, backend='pt')
    if work['large_lm'] and (free < 12 or total < 16):
        # Let ACE move the LM to CUDA only for its stage when its weights
        # and estimated KV/activation headroom fit. Otherwise CPU LM.
        p.update(backend='pt', serial=True, offload=True, offload_dit=True)
        lm_budget = lm_cuda_budget(work)
        if free < lm_budget or stage in ('cpu_lm','safe'):
            p['lm_cpu'] = True
    if stage == 'cpu_lm':
        p.update(lm_cpu=True, offload=True, offload_dit=True, serial=True, backend='pt')
    if memory.get('ram_free') is not None and memory['ram_free'] < 4:
        p['serial'] = True
    if stage in ('tiled', 'cpu_lm', 'safe'):
        p.update(offload=True, offload_dit=True, serial=True, backend='pt')
    if free < 6 or duration > 240 or heavy or work['large_lm'] or stage in ('tiled','cpu_lm','safe'):
        p['vae_chunk'] = 128 if free < 4 or stage in ('tiled','cpu_lm','safe') else 256
    if stage == 'safe':
        p.update(vae_cpu=True, lm_cpu=True)
    if p.get('streaming'):
        # A CPU-only ACE LM defaults to FP32. Prefer ACE's existing CUDA
        # BF16 component-offload path when the LM itself fits with headroom.
        # The decoder weights are CPU-resident while LM inference runs.
        p.update(offload=True, offload_dit=True, serial=True, backend='pt', vae_cpu=True)
        p['lm_cpu'] = (not work['lm_gib'] or free < lm_cuda_budget(work)
                       or stage in ('stream_cpu_lm', 'safe'))
    if p.get('memory_mode') == 'gpu_stage':
        # Sequential whole-component GPU execution. Idle components can be
        # offloaded, but never force LM/VAE computation onto CPU.
        stream = work['need_dit'] and (free < dit_cuda_budget(work) or stage in ('gpu_stage_stream', 'gpu_stage_single'))
        p.update(offload=True, offload_dit=True, serial=True, backend='pt',
                 quantization=None, streaming=stream, lm_cpu=False, vae_cpu=False,
                 gpu_stage=True, stream_checkpoint_backing=bool(work['need_dit'] and p.get('stream_checkpoint_backing')),
                 backed_whole=bool(work['need_dit'] and not stream and p.get('stream_checkpoint_backing')))
        p['vae_chunk'] = 128 if stage in ('gpu_stage_tiled','gpu_stage_stream','gpu_stage_single') else 256
        if stage == 'gpu_stage_single':
            p['stream_max_blocks'] = 1
        if work['lm_gib'] and free < lm_cuda_budget(work):
            p['gpu_stage_lm_over_budget'] = True
    return p


def ram_required(work, profile):
    """Heuristic estimate for host-resident weights, plus headroom; not a peak prediction."""
    if not profile['device'].startswith('cuda'):
        return work['dit_gib'] + work['lm_gib'] + work['aux_gib'] + 1.5
    return (work['dit_gib'] if profile['offload_dit'] else 0) * (0.65 if profile['quantization'] else 1) + (work['aux_gib'] if profile['offload'] else 0) + (work['lm_gib'] * (2 if profile['lm_cpu'] else 1) if profile['lm_cpu'] or profile['offload'] else 0) + 1.5


def warm_ram_required(work):
    """Extra workspace guard for already loaded models; not a measured peak."""
    duration = work.get('duration') or 180
    extra = 1.0 if work.get('task') != 'text2music' else 0
    return 3.0 + min(max(duration, 0), 600)/120 + extra


def staged_ram_required(work, profile):
    """Admission for DiT load only; LM is checked after checkpoint remapping."""
    dit_only = dict(work, lm_gib=0)
    return ram_required(dit_only, profile)


def lm_load_ram_required(work, profile):
    return work['lm_gib'] * (2 if profile['lm_cpu'] else 1) + 2.0


def cap_vae_chunks(handler, limit):
    """Use ACE's own overlap-aware VAE routines, never splice generated songs."""
    import inspect
    from functools import wraps
    applied = []
    if not limit:
        return applied
    for name in ('tiled_decode', 'tiled_encode'):
        fn = getattr(handler, name, None)
        if not callable(fn):
            continue
        try:
            sig = inspect.signature(fn)
        except (TypeError, ValueError):
            continue
        if 'chunk_size' not in sig.parameters:
            continue
        def capped(original, signature, method):
            @wraps(original)
            def call(*args, **kwargs):
                bound = signature.bind(*args, **kwargs)
                size = bound.arguments.get('chunk_size')
                # Decode is measured in latent frames; encode in PCM samples.
                # ACE 1.5's encoder uses 48 kHz audio and a 2-second overlap.
                ceiling = limit if method == 'tiled_decode' else 48000 * (6 if limit <= 128 else 10)
                if size is None and method == 'tiled_decode':
                    auto = getattr(handler, '_get_auto_decode_chunk_size', None)
                    if callable(auto):
                        size = auto()
                chosen = min(size, ceiling) if isinstance(size, int) and size > 0 else ceiling
                if method == 'tiled_encode':
                    overlap = bound.arguments.get('overlap')
                    overlap = 96000 if overlap is None else overlap
                    if chosen <= 2 * overlap:
                        return original(*args, **kwargs)
                bound.arguments['chunk_size'] = chosen
                return original(*bound.args, **bound.kwargs)
            return call
        setattr(handler, name, capped(fn, sig, name))
        applied.append(name)
    return applied


def memory_profile(settings, free, total, recovery=False, *, duration=None, lm_required=False):
    p = dict(settings)
    mode = p.get('memory_mode', 'auto')
    cuda = p['device'].startswith('cuda')
    auto = mode != 'manual' and cuda
    constrained = total < 12 or free < 9
    safe = cuda and (mode == 'safe' or recovery)
    if auto or safe:
        p.update(offload=total < 20 or free < 16 or safe, offload_dit=constrained or safe)
        if constrained or safe:
            p['backend'] = 'pt'
        if (mode in ('auto', 'gpu') and not safe and total >= 7.5 and free >= 6.5
                and p.get('quantization') == 'int8'
                and (duration is not None and 0 < duration <= (300 if mode == 'gpu' else 180) and not lm_required
                     or mode == 'gpu' and duration is None and not lm_required)):
            p.update(offload_dit=False, offload=True)
    # Precision is a user decision: only an explicit INT8 request quantizes.
    # The legacy 'auto' value is accepted and means full precision.
    p['quantization'] = 'int8_weight_only' if cuda and p.get('quantization') == 'int8' else None
    p.update(serial=safe or (auto and constrained), vae_cpu=safe, lm_cpu=safe)
    if cuda and mode == 'stream':
        # Do not combine with quantized/compiled weights until validated.
        p.update(streaming=True, quantization=None, offload=True, offload_dit=True,
                 serial=True, backend='pt', lm_cpu=True, vae_cpu=True)
    else:
        p['streaming'] = False
    return p


def attempt_profile(settings, work, memory, free, total, stage='initial'):
    """Build a fresh attempt from original preferences, never a mutated plan."""
    base = memory_profile(settings, free, total, stage == 'safe',
                          duration=work['duration'], lm_required=bool(work['lm_gib']))
    if stage == 'offload':
        base.update(offload=True, offload_dit=True, serial=True, backend='pt')
    if stage in ('stream_single', 'stream_cpu_lm'):
        base['stream_max_blocks'] = 1
    return select_lm_cache(select_lm_loader(adapt_profile(base, work, memory, free, total, stage), work),work,memory)


def cold_profile(settings, work, memory, free, total, stage='initial'):
    """Select and report cold candidates from the same resource snapshot."""
    selected = attempt_profile(settings, work, memory, free, total, stage)
    if not selected.get('desktop_policy'):
        return selected, []
    base = memory_profile(settings, free, total, duration=work['duration'],
                          lm_required=bool(work['lm_gib']))
    candidates = placement_candidates(base, work, memory, free, total, stage)
    if settings.get('placement_policy','auto') == 'auto':
        feasible = next((row for row in candidates if row['feasible'] and
                         (stage == 'initial' or row['strategy'] != 'resident') and
                         (stage not in ('gpu_stage_stream','gpu_stage_single') or row['strategy'] != 'staged')), None)
        if feasible:
            # CPU is represented by auto in the native placement selector.
            strategy = feasible['strategy']
            explicit = 'auto' if strategy == 'cpu' else strategy
            selected = attempt_profile(dict(settings, placement_policy=explicit),
                                       work, memory, free, total, stage)
            selected['placement_policy'] = 'auto'
    return selected, candidates


def available_cpu_threads():
    """Respect the process CPU affinity where the OS exposes it."""
    try:
        count = len(os.sched_getaffinity(0))
        if count:
            return count
    except (AttributeError, OSError, NotImplementedError):
        pass
    return os.cpu_count() or 1


def validate_cpu_threads(value):
    if type(value) is not int or not 0 <= value <= 256:
        raise ValueError('CPU inference threads must be an integer between 0 and 256')
    return value


@contextmanager
def cpu_thread_budget(torch, requested, emit):
    """Limit intra-op CPU work for one serialized worker request.

    Zero preserves the runtime default. Inter-op pools, external BLAS
    libraries and OS scheduling are intentionally not modified.
    """
    requested = validate_cpu_threads(requested)
    if not requested:
        yield
        return
    previous = torch.get_num_threads()
    effective = min(previous, requested, available_cpu_threads())
    try:
        if effective != previous:
            torch.set_num_threads(effective)
        emit('cpu_thread_budget', requested=requested, effective=effective,
             previous=previous, scope='pytorch_intra_op')
        yield
    finally:
        if torch.get_num_threads() != previous:
            torch.set_num_threads(previous)
