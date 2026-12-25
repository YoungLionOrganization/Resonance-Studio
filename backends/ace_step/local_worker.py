"""Local ACE-Step inference over newline-delimited JSON; no server."""
import gc
from dataclasses import dataclass
from typing import Callable
from contextlib import nullcontext
import importlib
import json
import os
from pathlib import Path
import sys
import time

if __package__:
    from . import audio_tasks
    from .config import validate_repaint
    from .wire import run_stdio
    from .ace_compat import bind_repository, supported_call, checked, init_checked
    from .hardware import system_memory, workload, adapt_profile, ram_required, cap_vae_chunks, staged_ram_required, lm_load_ram_required, warm_ram_required, desktop_admission, select_lm_loader, placement_candidates, lm_cuda_budget, dit_cuda_budget, isolated_dit_ram_required, weight_gib, settled_ram, settled_vram, memory_profile, attempt_profile, cold_profile, cpu_thread_budget, validate_cpu_threads, checkpoint_cache_geometry
    from .system_probe import trim_host_allocator, detect_accelerators
    from .streaming import install_streaming, StreamingUnsupported
    from .cuda_audit import CudaExecutionAudit, VaeCudaAudit
    from .stage_metrics import StageTrace
    from .lm_loading import low_memory_lm, offloaded_cache_supported, offloaded_lm_cache
    from .sequential import SequentialDispatch
    from .component_lifecycle import ComponentLifecycle, LOADERS, release_lm_before_dit
else:
    import audio_tasks
    from config import validate_repaint
    from wire import run_stdio
    from ace_compat import bind_repository, supported_call, checked, init_checked
    from hardware import system_memory, workload, adapt_profile, ram_required, cap_vae_chunks, staged_ram_required, lm_load_ram_required, warm_ram_required, desktop_admission, select_lm_loader, placement_candidates, lm_cuda_budget, dit_cuda_budget, isolated_dit_ram_required, weight_gib, settled_ram, settled_vram, memory_profile, attempt_profile, cold_profile, cpu_thread_budget, validate_cpu_threads, checkpoint_cache_geometry
    from system_probe import trim_host_allocator, detect_accelerators
    from streaming import install_streaming, StreamingUnsupported
    from cuda_audit import CudaExecutionAudit, VaeCudaAudit
    from stage_metrics import StageTrace
    from lm_loading import low_memory_lm, offloaded_cache_supported, offloaded_lm_cache
    from sequential import SequentialDispatch
    from component_lifecycle import ComponentLifecycle, LOADERS, release_lm_before_dit

if not os.environ.get("PYTORCH_ALLOC_CONF") and not os.environ.get("PYTORCH_CUDA_ALLOC_CONF"):
    os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"

PARAM_NAMES = {
    'prompt': 'caption', 'audio_duration': 'duration', 'key_scale': 'keyscale',
    'time_signature': 'timesignature', 'audio_code_string': 'audio_codes',
    'constrained_decoding': 'use_constrained_decoding',
}
CONFIG_KEYS = {'batch_size', 'audio_format', 'allow_lm_batch', 'use_random_seed', 'constrained_decoding_debug', 'lm_batch_chunk_size'}
SPECIAL_KEYS = {'model', 'sample_mode', 'sample_query', 'use_format', 'lm_repetition_penalty'}


def split_params(raw, project):
    params, config = {}, {}
    for key, value in raw.items():
        if key in SPECIAL_KEYS:
            continue
        if key in CONFIG_KEYS:
            config[key] = value
        else:
            params[PARAM_NAMES.get(key, key)] = value
    if 'timesteps' in params and isinstance(params['timesteps'], str):
        params['timesteps'] = [float(x) for x in params['timesteps'].split(',')]
    params['instrumental'] = bool(project.get('instrumental'))
    if params['instrumental']:
        params['lyrics'] = '[Instrumental]'
    if project.get('source'):
        params['src_audio'] = str(Path(project['source']).expanduser().resolve())
    if project.get('reference'):
        params['reference_audio'] = str(Path(project['reference']).expanduser().resolve())
    if not config.get('use_random_seed', True):
        config['seeds'] = [params['seed'] + i for i in range(config.get('batch_size', 1))]
    return params, config


def sample_dict(result):
    return {k: getattr(result, k, None) for k in ('caption', 'lyrics', 'bpm', 'duration', 'keyscale', 'timesignature', 'language', 'instrumental')}


def sample_params(raw):
    return dict(temperature=raw.get('lm_temperature', .85), top_k=raw.get('lm_top_k') or None, top_p=raw.get('lm_top_p', .9), repetition_penalty=raw.get('lm_repetition_penalty', 1.), use_constrained_decoding=raw.get('constrained_decoding', True), constrained_decoding_debug=raw.get('constrained_decoding_debug', False))


def needs_lm(op, raw):
    if op in ('sample', 'format') or raw.get('sample_mode') or raw.get('use_format'):
        return True
    if raw.get('task_type') in ('cover', 'repaint', 'extract'):
        return False
    return any(raw.get(k, True) for k in ('thinking', 'use_cot_metas', 'use_cot_caption', 'use_cot_language'))


def recovery_signature(settings, request):
    raw = request.get('params', {})
    fields = ('model', 'audio_duration', 'inference_steps', 'batch_size', 'task_type',
              'thinking', 'use_cot_metas', 'use_cot_caption', 'use_cot_language',
              'sample_mode', 'use_format', 'guidance_scale', 'use_adg', 'timesteps')
    return json.dumps([settings, request['op'], {k: raw.get(k) for k in fields}], sort_keys=True)


def variation_configs(config, serial):
    if not serial:
        return [config]
    result = []
    for i in range(config.get('batch_size', 1)):
        c = dict(config, batch_size=1, allow_lm_batch=False)
        if config.get('seeds'):
            c['seeds'] = [config['seeds'][i]]
        result.append(c)
    return result


def is_oom(exc):
    message = str(exc).lower()
    return isinstance(exc, MemoryError) or any(x in message for x in ('out of memory', 'outofmemory', 'cublas_status_alloc_failed', 'cuda_error_out_of_memory', 'cannot allocate memory', "can't allocate memory", 'defaultcpuallocator'))


def ram_available():
    return system_memory(include_cpu=False)['ram_free']


@dataclass(frozen=True)
class WorkerAdapter:
    operations: tuple
    capability: str
    devices: tuple
    ram_gib: int | None
    run: Callable

    def describe(self):
        # These are supported routes, not evidence of local weights or devices.
        return dict(operations=list(self.operations), capability=self.capability,
                    devices=list(self.devices), ram_gib=self.ram_gib)


def run_audio(runtime, request):
    audio_tasks.validate_paths(request)
    runtime.unload()
    try:
        return audio_tasks.run_task(request, runtime.emit)
    finally:
        runtime.unload()


class Runtime:
    def __init__(self, emit):
        self.emit = emit
        self.dit = self.lm = self.key = None
        self.repository = None
        self.original_vae_cpu = os.environ.get('ACESTEP_VAE_ON_CPU')
        self.recovery_profiles = {}
        self.probed_devices = set()
        self.streamer = None
        self.lifecycle = None

    def status(self, message):
        self.emit('status', message=str(message))

    def warn(self, message):
        self.emit('log', message=str(message))

    def unload(self):
        self.key = None
        if self.lifecycle is not None:
            manager,self.lifecycle=self.lifecycle,None
            manager.close()
            del manager
        if self.streamer is not None:
            if self.streamer.active:
                self.streamer.deactivate()
            self.streamer = None
        lm, self.lm = self.lm, None
        self.dit = None
        if lm is not None and callable(getattr(lm, 'unload', None)):
            try:
                lm.unload()
            except Exception as exc:
                self.warn(f'LM cleanup: {exc}')
        del lm
        trim_host_allocator()
        torch = sys.modules.get('torch')
        if torch is not None and torch.cuda.is_available():
            torch.cuda.empty_cache()

    def probe_cuda(self, settings):
        import torch
        device = settings['device']
        if device in self.probed_devices:
            return
        try:
            a = torch.ones((128, 128), device=device, dtype=torch.bfloat16)
            b = a @ a
            torch.cuda.synchronize(device)
            if float(b[0, 0].item()) != 128.0:
                raise RuntimeError('Incorrect CUDA matmul result')
            capability = torch.cuda.get_device_capability(device)
            self.warn(f'CUDA BF16 kernel verified | SM {capability[0]}.{capability[1]} | {device}')
            self.probed_devices.add(device)
        except Exception as exc:
            raise RuntimeError(f'CUDA kernel test failed: {exc}. Check compatible PyTorch/CUDA; no silent CPU fallback.') from exc

    def hardware(self, settings):
        device = settings['device']
        if device in ('mps', 'xpu', 'rocm') or device.startswith(('mps:', 'xpu:')):
            raise RuntimeError(f'{device} accelerator is not yet qualified for ACE-Step inference in Resonance Studio; select cuda or cpu')
        if device == 'auto' or device.startswith('cuda'):
            import torch
            if torch.cuda.is_available():
                settings['device'] = 'cuda' if device == 'auto' else device
                torch.cuda.set_device(settings['device'] if settings['device'] != 'cuda' else 0)
                self.probe_cuda(settings)
                free, total = torch.cuda.mem_get_info(settings['device'])
                reserved = max(0, torch.cuda.memory_reserved(settings['device'])-torch.cuda.memory_allocated(settings['device']))
                hip = getattr(getattr(torch, 'version', None), 'hip', None)
                runtime_tag = f"ROCm {hip}" if hip else f"CUDA {torch.version.cuda}"
                self.warn(f"GPU: {torch.cuda.get_device_name(settings['device'])} | free {free/1024**3:.2f}/{total/1024**3:.2f} GiB | torch {torch.__version__}, {runtime_tag}")
                return min(free + reserved, total)/1024**3, total/1024**3
            if device.startswith('cuda'):
                raise RuntimeError('CUDA is unavailable; check the ACE Python environment. No CPU fallback.')
            settings['device'] = 'cpu'
        return 0, 0

    @staticmethod
    def model_key(settings, model, need_dit=True):
        repo = Path(settings['repo']).expanduser().resolve()
        # A direct DiT job never initializes the optional LM. Its inactive
        # selection must not evict otherwise compatible weights.
        lm = None
        if settings['init_llm']:
            lm = (settings['lm'], settings['backend'], settings['lm_cpu'],
                  bool(settings.get('low_memory_lm')), bool(settings.get('direct_gpu_lm')))
        lifecycle = settings.get('effective_lifecycle', 'offloading')
        managed = lifecycle != 'offloading'
        # Managed handlers capture these admission inputs at initialization.
        work = settings.get('component_workload') or {}
        guard = (settings.get('desktop_vram_reserve_gib', 0), work.get('duration'),
                 work.get('task'), work.get('dit_gib'), work.get('aux_gib')) if managed else None
        return (str(repo), model if need_dit else None, lm, settings['device'],
                settings['offload'], settings['offload_dit'], settings['flash'],
                settings['quantization'], settings['vae_cpu'], settings.get('vae_chunk'),
                settings.get('streaming'), settings.get('stream_reserve_mib'),
                settings.get('stream_max_blocks'), settings.get('stream_budget_mib'),
                settings.get('stream_cache_mib', 0), settings.get('stream_checkpoint_backing'),
                settings.get('gpu_stage'), settings.get('backed_whole'),
                settings.get('desktop_policy'), settings.get('desktop_ram_reserve_gib'),
                bool(settings.get('sequential')), lifecycle, settings.get('audio_codec', 'native'),
                managed and bool(settings.get('verify_cuda')),
                guard)

    def component_guard(self, settings, work, name, phase, size=None):
        root=Path(settings['repo']).expanduser()/'checkpoints'
        if size is None:
            size=work['dit_gib'] if name=='model' else weight_gib(root,'vae' if name=='vae' else 'Qwen3-Embedding-0.6B') or work['aux_gib']
        reserve=settings.get('desktop_ram_reserve_gib',2)
        required=reserve+(size+1.5 if name=='model' else 4*size+1.5 if name=='audio_codec' else 2*size+1.5) if phase=='load' else reserve
        samples=settled_ram(required,ram_available,trim_host_allocator,time.sleep)
        available=samples[-1]
        self.emit('memory_plan',stage='component:'+name+':'+phase,available_ram_gib=available,
                  admission_ram_gib=round(required,3),ram_samples_gib=samples)
        if available is None or available<required:
            raise RuntimeError(f'Component {name} {phase}: {available} GiB RAM available, {required:.3f} GiB required')
        if phase=='execute':
            reserve_gpu=settings.get('desktop_vram_reserve_gib',0)
            required_gpu=(2.5 if settings.get('streaming') else dit_cuda_budget(work)) if name=='model' else 2*size+.75
            samples=settled_vram(required_gpu+reserve_gpu,lambda:self.hardware(settings)[0],time.sleep)
            usable=samples[-1]-reserve_gpu
            self.emit('memory_plan',stage='component:'+name+':vram',usable_vram_gib=round(usable,3),
                      required_vram_gib=round(required_gpu,3),vram_admission_samples_gib=samples)
            if usable<required_gpu:
                raise RuntimeError(f'CUDA out of memory: {name} requires {required_gpu:.3f} GiB usable VRAM, has {usable:.3f}')

    def load(self, settings, model, need_dit=True, trace=None):
        def stage(name):
            return trace.stage(name) if trace is not None else nullcontext()
        repo = Path(settings['repo']).expanduser().resolve()
        checkpoints = repo / 'checkpoints'
        model = model or settings['config']
        for name in ([model] if need_dit else []) + ([settings['lm']] if settings['init_llm'] else []):
            if not name or Path(name).name != name or not (checkpoints / name).is_dir():
                raise RuntimeError(f'Local checkpoint not found: {checkpoints / name}')
        key = self.model_key(settings, model, need_dit)
        if self.key == key:
            self.emit('model_cache', hit=True)
            return
        self.emit('model_cache', hit=False)
        self.unload()
        from acestep.handler import AceStepHandler
        from acestep.llm_inference import LLMHandler
        try:
            if need_dit:
                self.status('Loading DiT: ' + model)
                self.dit = AceStepHandler()
                quant = settings['quantization']
                if quant:
                    try:
                        importlib.import_module('torchao')
                    except Exception as exc:
                        self.warn(f'INT8 unavailable: {exc}. Using offload.')
                        quant = None
                if settings.get('memory_mode') in ('gpu', 'auto') and not quant and settings.get('quantization') and not settings['offload_dit']:
                    settings['offload_dit'] = True
                opts = dict(project_root=str(repo), config_path=model, device='cuda' if settings['device'].startswith('cuda') else settings['device'],
                            offload_to_cpu=settings['offload'], offload_dit_to_cpu=settings['offload_dit'],
                            use_flash_attention=settings['flash'], quantization=quant, compile_model=bool(quant))
                mode=settings.get('effective_lifecycle','offloading')
                if mode!='offloading':
                    work=settings.get('component_workload') or workload(settings,{'model':model},settings['init_llm'])
                    self.lifecycle=ComponentLifecycle(self.dit,mode,settings,checkpoints/model,
                        lambda name,phase,size=None:self.component_guard(settings,work,name,phase,size),self.emit)
                with stage('load:dit_and_aux'), (self.lifecycle.initialization() if self.lifecycle else nullcontext()):
                    init_checked(supported_call(self.dit.initialize_service, opts, self.warn, ('project_root', 'config_path', 'device')), 'DiT')
                if self.lifecycle:
                    self.lifecycle.install()
                if not self.lifecycle and (settings.get('streaming') or settings.get('backed_whole')):
                    stream_settings = dict(settings, stream_checkpoint_path=str(checkpoints/model))
                    with stage('load:checkpoint_backing'):
                        self.streamer = install_streaming(self.dit, stream_settings,
                            lambda **stats: self.emit('streaming', **stats))
                    self.warn('Experimental DiT streaming enabled: all decoder blocks execute on CUDA')
                chunk = settings.get('vae_chunk')
                if chunk:
                    applied = cap_vae_chunks(self.dit, chunk)
                    self.warn(f'VAE chunk {chunk}: {", ".join(applied)}' if applied else 'Native VAE chunk policy retained')
                actual = str(getattr(self.dit, 'device', settings['device']))
                if settings['device'].startswith('cuda') and not actual.startswith('cuda'):
                    raise RuntimeError(f'ACE selected {actual} instead of CUDA')
                self.warn(f"DiT: device={actual}, quantization={getattr(self.dit, 'quantization', quant)}, offload={settings['offload_dit']}")
                model_obj = getattr(self.dit, 'model', None) if self.lifecycle is None else None
                if model_obj is not None and hasattr(model_obj, 'parameters'):
                    parameter = next(iter(model_obj.parameters()), None)
                    if parameter is not None:
                        self.warn(f'DiT idle weights: {parameter.device}, {parameter.dtype}')
                        if settings['device'].startswith('cuda') and not settings['offload_dit'] and parameter.device.type != 'cuda':
                            raise RuntimeError('DiT GPU residency was not verified')
            self.lm = LLMHandler()
            if settings['init_llm']:
                if need_dit and not self.lifecycle and (settings.get('streaming') or settings.get('backed_whole')) and settings.get('stream_checkpoint_backing'):
                    if self.streamer is None or not self.streamer.checkpoint_backed_bytes:
                        raise RuntimeError('Checkpoint backing was not verified before LM loading')
                    trim_host_allocator()
                    available = ram_available()
                    needed = lm_load_ram_required(workload(settings, {'model': model}, True), settings) + settings.get('desktop_ram_reserve_gib', 0)
                    self.emit('memory_plan', stage='before_lm_load', available_ram_gib=available,
                              estimated_ram_gib=round(needed,3),
                              checkpoint_backed_bytes=self.streamer.checkpoint_backed_bytes)
                    if available is None or available < needed:
                        raise RuntimeError(f'Insufficient RAM for staged LM load: {available} GiB available, {needed:.2f} GiB estimated')
                self.status('Loading 5Hz LM: ' + settings['lm'])
                opts = dict(checkpoint_dir=str(checkpoints), lm_model_path=settings['lm'], backend=settings['backend'],
                            device='cpu' if settings['lm_cpu'] else ('cuda' if settings['device'].startswith('cuda') else settings['device']),
                            offload_to_cpu=settings['offload'] and not settings['lm_cpu'])
                direct = bool(settings.get('low_memory_lm'))
                if direct:
                    if settings['lm_cpu'] or settings['backend'] != 'pt' or not settings['device'].startswith('cuda'):
                        raise RuntimeError('Low-memory LM requires the CUDA PyTorch LM backend')
                    import torch
                    opts['dtype'] = torch.bfloat16
                with stage('load:lm'):
                    target = str(torch.device(settings['device'])) if direct and settings.get('direct_gpu_lm') else None
                    if target == 'cuda':
                        target = f'cuda:{torch.cuda.current_device()}'
                    context = low_memory_lm(self.lm, checkpoints/settings['lm'], torch.bfloat16, self.emit, device=target) if direct else nullcontext()
                    with context:
                        init_checked(supported_call(self.lm.initialize, opts, self.warn, ('checkpoint_dir', 'lm_model_path', 'backend')), 'LM')
                if settings.get('direct_gpu_lm'):
                    model_params = list(self.lm.llm.parameters())
                    if not model_params or any(str(p.device) != target for p in model_params):
                        raise RuntimeError('Direct GPU LM: upstream moved weights away from requested device')
                if direct:
                    trim_host_allocator()
            self.key = key
            self.status('Models ready')
        except BaseException:
            self.unload()
            raise

    def handle(self, request):
        op = request['op']
        if op == 'adapters':
            return {name: adapter.describe() for name, adapter in ADAPTERS.items()}
        if op == 'unload':
            self.unload()
            return {}
        if op == 'audio_task':
            params = request.get('params', {})
            name = params.get('model') if isinstance(params, dict) else None
            adapter = ADAPTERS.get(name) if isinstance(name, str) else None
            if adapter is None or op not in adapter.operations:
                raise ValueError('Unsupported local model')
            if params.get('device', 'cpu') not in adapter.devices:
                raise ValueError('Unsupported adapter device')
        else:
            adapter = ADAPTERS['ace-step']
            if op not in adapter.operations:
                raise ValueError('Unknown operation')
        return adapter.run(self, request)

    def handle_ace(self, request):
        op = request['op']
        validate_repaint(request.get('params', {}))
        settings = dict(request['engine'])
        validate_cpu_threads(settings.get('cpu_threads',0))
        self.repository = bind_repository(settings['repo'], self.repository)
        settings['repo'] = self.repository
        free, total = self.hardware(settings)
        raw = request.get('params', {})
        duration = raw.get('audio_duration')
        lm_required = settings['init_llm'] and (op == 'load' or needs_lm('generate' if op == 'diagnose' and raw else op, raw))
        memory = system_memory()
        work = workload(settings, raw, lm_required, op not in ('sample', 'format'))
        lifecycle=settings.get('lifecycle_policy','offloading')
        if lifecycle!='offloading':
            if settings.get('memory_mode')!='adaptive' and lifecycle!='auto':
                raise RuntimeError('Component lifecycle requires Adaptive desktop profile')
            if settings.get('memory_mode')=='adaptive' and settings['device'].startswith('cuda') and (op=='generate' or (op=='diagnose' and raw)) and work['task']=='text2music' and not any(raw.get(k) for k in ('sample_mode','use_format','src_audio','reference_audio','flow_edit_morph')) and not any(request.get('project',{}).get(k) for k in ('source','reference')):
                from acestep.handler import AceStepHandler
                work['lifecycle_eligible']=all(callable(getattr(AceStepHandler,k,None)) for k in (*LOADERS.values(),'_load_model_context','_recursive_to_device','_sync_alignment_config'))
                if lm_required and work['lifecycle_eligible'] and offloaded_cache_supported():
                    work['lm_cache_geometry'] = checkpoint_cache_geometry(settings)
        initial = attempt_profile(settings, work, memory, free, total)
        if op == 'diagnose':
            initial, candidates = cold_profile(settings, work, memory, free, total)
        estimate = ram_required(work, initial)
        self.warn(f"Hardware: {memory['cpu']} | RAM free {memory['ram_free']} GiB | swap free {memory['swap_free']} GiB")
        self.warn(f"Workload: {work['model']} ({work['dit_gib']} GiB) | LM {work['lm']} ({work['lm_gib']} GiB) | estimated host RAM {estimate:.1f} GiB")
        if op == 'diagnose':
            return dict(device=settings['device'], free_gib=round(free, 2), total_gib=round(total, 2),
                        kernel_verified=settings['device'].startswith('cuda'), memory=memory, accelerators=detect_accelerators(), workload=work, profile=initial, estimated_ram_gib=round(estimate, 2),
                        placement_candidates=candidates, admission_ram_gib=round(desktop_admission(work, initial),3) if initial.get('desktop_policy') else round(estimate,3))
        cuda = settings['device'].startswith('cuda')
        if settings.get('verify_cuda') and not cuda:
            raise RuntimeError('CUDA verification requires CUDA; no CPU fallback')
        if settings.get('memory_mode') == 'adaptive' and not cuda and request['engine'].get('device') != 'cpu':
            if request['engine'].get('device') != 'auto' or not settings.get('allow_cpu_fallback', True):
                raise RuntimeError('Adaptive mode: CUDA unavailable; select CPU explicitly to permit CPU computation')
            self.warn('Adaptive mode: no CUDA device; using CPU if host memory admission passes')
        if settings.get('memory_mode') == 'gpu_stage' and not cuda:
            raise RuntimeError('GPU priority requires CUDA; no CPU fallback')
        if initial.get('gpu_stage_lm_over_budget') and not initial.get('desktop_policy'):
            raise RuntimeError('GPU priority: insufficient free VRAM for the selected LM; use a smaller LM or free VRAM')
        if settings.get('memory_mode') == 'stream' and not cuda:
            raise StreamingUnsupported('Streaming requires CUDA; no CPU fallback')
        if op == 'generate' and cuda and 0 < total <= 12 and lm_required and duration and duration > 480:
            raise RuntimeError('Long generation exceeds the recommended LM duration for this VRAM class. Use direct DiT or shorten the track.')
        recovery_key = recovery_signature(settings, request)
        stages = ['safe'] if settings.get('memory_mode') == 'safe' else ['initial']
        if stages == ['initial'] and cuda and settings.get('oom_retry', True) and settings.get('memory_mode') == 'stream':
            if int(settings.get('stream_max_blocks', 4)) > 1:
                stages.append('stream_single')
            if lm_required and not initial['lm_cpu']:
                stages.append('stream_cpu_lm')
        if stages == ['initial'] and cuda and settings.get('oom_retry', True) and settings.get('memory_mode') in ('gpu_stage','adaptive'):
            stages.extend(['gpu_stage_tiled', 'gpu_stage_stream', 'gpu_stage_single'])
        if stages == ['initial'] and cuda and settings.get('oom_retry', True) and settings.get('memory_mode') not in ('stream','gpu_stage','adaptive'):
            if not initial['offload_dit'] or not initial['offload']:
                stages.append('offload')
            if initial.get('vae_chunk') and initial['vae_chunk'] > 128:
                stages.append('tiled')
            if work['large_lm'] and not initial['lm_cpu']:
                stages.append('cpu_lm')
            stages.append('safe')
        remembered = self.recovery_profiles.get(recovery_key)
        if settings.get('memory_mode', 'auto') in ('auto', 'gpu') and remembered and remembered[0] in stages and abs(free-remembered[1]) < 1.0:
            stages = stages[stages.index(remembered[0]):]
        for index, stage in enumerate(stages):
            if settings.get('memory_mode') == 'adaptive':
                free, total = self.hardware(settings)
                memory = system_memory()
            profile = attempt_profile(settings, work, memory, free, total, stage)
            profile['component_workload']=work
            available = ram_available()
            if available is not None and available < 1.5:
                self.unload()
                available = ram_available()
                if available is not None and available < 1.5:
                    raise RuntimeError('Critical system RAM pressure; inference not started')
            estimate = ram_required(work, profile)
            guarded = profile.get('streaming') or profile.get('gpu_stage') or profile.get('desktop_policy')
            cold_admission = staged_ram_required(work, profile) if work['need_dit'] and (profile.get('streaming') or profile.get('backed_whole')) and profile.get('stream_checkpoint_backing') else estimate
            effective = dict(profile, init_llm=lm_required)
            cache_hit = not profile.get('sequential') and self.key == self.model_key(effective, work['model'], work['need_dit'])
            if profile.get('desktop_policy'):
                cold_admission = desktop_admission(work, profile)
            admission = (desktop_admission(work, profile, True) if profile.get('desktop_policy') else warm_ram_required(work)) if guarded and cache_hit else cold_admission
            if guarded and self.key is not None and (not cache_hit or (available is not None and available < admission)):
                # Free incompatible weights, or reclaim a cache under real pressure.
                self.unload()
                available = ram_available()
                cache_hit = False
                if profile.get('desktop_policy'):
                    # Cached allocations cannot be counted as available to a
                    # different configuration until they have actually been freed.
                    free, total = self.hardware(settings)
                    memory = system_memory()
                    profile = attempt_profile(settings, work, memory, free, total, stage)
                    profile['component_workload']=work
                    estimate = ram_required(work, profile)
                    cold_admission = desktop_admission(work, profile)
                    available = ram_available()
                admission = cold_admission
            candidates = []
            if profile.get('desktop_policy'):
                snapshot = dict(memory, ram_free=available)
                selected, candidates = cold_profile(settings, work, snapshot, free, total, stage)
                if not cache_hit:
                    profile = selected
                    profile['component_workload']=work
                    estimate=ram_required(work,profile)
                    cold_admission=admission=desktop_admission(work,profile)
            vram_samples = []
            if (profile.get('desktop_policy') and profile.get('gpu_stage_lm_over_budget')
                    and lm_required and not cache_hit and not profile.get('policy_error')):
                required = lm_cuda_budget(work)+profile['desktop_vram_reserve_gib']
                if 0 < required-free <= .375:
                    latest = [free,total]
                    def sample_vram():
                        latest[:] = self.hardware(settings)
                        return latest[0]
                    vram_samples = settled_vram(required,sample_vram,time.sleep)
                    free,total = latest
                    memory = system_memory()
                    available = ram_available()
                    profile,candidates = cold_profile(settings,work,dict(memory,ram_free=available),free,total,stage)
                    profile['component_workload']=work
                    estimate = ram_required(work,profile)
                    cold_admission = admission = desktop_admission(work,profile)
            rejection = None
            if profile.get('policy_error'):
                rejection = profile['policy_error']
            elif lm_required and profile['lm_cpu'] and settings.get('verify_cuda_lm'):
                rejection = 'CUDA LM execution required'
            elif profile.get('desktop_policy') and profile.get('gpu_stage_lm_over_budget'):
                rejection = (f"LM exceeds available desktop VRAM budget: {profile['desktop_usable_vram_gib']:.3f} GiB usable, "
                             f"{lm_cuda_budget(work,profile):.3f} GiB required; free VRAM or choose a smaller LM")
            if guarded and available is not None and available < admission:
                reason=f'Host RAM: {available:.3f} GiB available, {admission:.3f} GiB required'
                rejection = f'{rejection}; {reason}' if rejection else reason
            if profile.get('desktop_policy') and available is None:
                rejection='System RAM availability unknown'
            self.emit('memory_plan', stage=stage, available_ram_gib=available,
                      admission_status='rejected' if rejection else 'admitted',
                      selected_strategy=None if rejection else profile.get('desktop_strategy'),
                      rejection_reason=rejection, placement_candidates=candidates,
                      vram_admission_samples_gib=[round(v,3) for v in vram_samples if v is not None],
                      admission_ram_gib=round(admission,3), checkpoint_backing=bool(profile.get('stream_checkpoint_backing')),
                      model_cache_hit=cache_hit, cold_admission_ram_gib=round(cold_admission,3),
                      desktop_strategy=profile.get('desktop_strategy'), placement_policy=profile.get('placement_policy'),
                      policy_error=profile.get('policy_error'), lm_loader_policy=profile.get('lm_loader_policy'),
                      sequential=bool(profile.get('sequential')), lifecycle_policy=profile.get('lifecycle_policy'),
                      effective_lifecycle=profile.get('effective_lifecycle'), effective_lm_loader=profile.get('effective_lm_loader'), desktop_ram_reserve_gib=profile.get('desktop_ram_reserve_gib'),
                      desktop_vram_reserve_gib=profile.get('desktop_vram_reserve_gib'), desktop_usable_vram_gib=profile.get('desktop_usable_vram_gib'),
                      estimated_ram_gib=round(estimate, 3), free_vram_gib=round(free, 3),
                      swap_free_gib=system_memory(include_cpu=False).get('swap_free'),
                      lm_placement=('none' if not lm_required else 'cpu_fp32' if profile['lm_cpu'] else 'direct_gpu_bf16' if profile.get('direct_gpu_lm') else 'cuda_bf16_offload' if profile['offload'] else 'cuda'),
                      lm_cache_offload=bool(profile.get('lm_cache_offload')), lm_vram_required_gib=round(lm_cuda_budget(work,profile),3) if lm_required and not profile['lm_cpu'] else 0,
                      streaming=bool(profile.get('streaming')), gpu_stage=bool(profile.get('gpu_stage')),
                      vae_placement='cpu' if profile['vae_cpu'] else 'cuda_preferred' if cuda else 'cpu',
                      dit_placement='block_stream' if profile.get('streaming') else 'whole_component' if profile.get('offload_dit') else 'resident', workload=work)
            if settings.get('audio_codec','native') not in ('native','split','verify'):
                raise RuntimeError('Unknown audio codec mode')
            if settings.get('audio_codec','native')!='native' and (profile.get('effective_lifecycle')!='unloading_lazy' or op!='generate' or work['model']!='acestep-v15-turbo'):
                raise RuntimeError('Split audio codec requires Turbo unloading_lazy generation')
            if settings.get('stream_cache_mib',0) and (not profile.get('streaming') or not profile.get('stream_checkpoint_backing') or profile.get('effective_lifecycle')!='unloading_lazy' or settings.get('audio_codec')!='split'):
                raise RuntimeError('Layer cache requires split codec, unloading_lazy and checkpoint-backed partial streaming')
            if profile.get('desktop_policy') and rejection:
                raise RuntimeError('Adaptive admission rejected: '+rejection)
            if profile.get('policy_error'):
                raise RuntimeError(profile['policy_error'])
            if lm_required and profile['lm_cpu'] and settings.get('verify_cuda_lm'):
                raise RuntimeError('CUDA LM execution required')
            if profile.get('desktop_policy') and profile.get('gpu_stage_lm_over_budget'):
                raise RuntimeError('Adaptive mode: LM exceeds available desktop VRAM budget; choose a smaller LM or retry later')
            if profile.get('desktop_policy') and available is None:
                raise RuntimeError('Adaptive mode: system RAM availability unknown; cannot enforce desktop reserve')
            if available is not None and available < admission:
                self.warn('Host RAM admission estimate exceeds current available RAM')
                if guarded:
                    label = 'GPU/offload weights' if profile.get('gpu_stage') else 'streaming CPU weights'
                    raise RuntimeError(f'Insufficient available host RAM for {label}: {available:.2f} GiB available, {admission:.2f} GiB estimated; close applications or use a smaller model')
            if profile.get('desktop_policy'):
                self.status('Selected memory placement: ' + profile['desktop_strategy']+' / '+profile.get('effective_lifecycle','offloading')+(' / offloaded LM KV cache' if profile.get('lm_cache_offload') else ''))
            self.warn(f"Profile {stage}: DiT offload={profile['offload_dit']}, CPU VAE={profile['vae_cpu']}, CPU LM={profile['lm_cpu']}, VAE chunk={profile.get('vae_chunk')}")
            if profile['vae_cpu']:
                os.environ['ACESTEP_VAE_ON_CPU'] = '1'
            elif profile.get('gpu_stage'):
                os.environ['ACESTEP_VAE_ON_CPU'] = '0'
            elif self.original_vae_cpu is None:
                os.environ.pop('ACESTEP_VAE_ON_CPU', None)
            else:
                os.environ['ACESTEP_VAE_ON_CPU'] = self.original_vae_cpu
            try:
                result = self.execute(request, profile, index)
            except Exception as exc:
                if not is_oom(exc):
                    if profile.get('effective_lifecycle','offloading')!='offloading':
                        self.unload()
                    raise
                message = str(exc)
                exc.__traceback__ = None
            else:
                if stage != 'initial' and settings.get('memory_mode', 'auto') in ('auto', 'gpu'):
                    if len(self.recovery_profiles) >= 32:
                        self.recovery_profiles.pop(next(iter(self.recovery_profiles)))
                    self.recovery_profiles[recovery_key] = (stage, free)
                if profile.get('effective_lifecycle') in ('unloading','unloading_lazy') or ((available := ram_available()) is not None and available < max(2, profile.get('desktop_ram_reserve_gib', 0))):
                    self.unload()
                return result
            self.unload()
            remaining = ram_available()
            if index == len(stages)-1 or (remaining is not None and remaining < 1):
                raise RuntimeError(f'Out of memory: {message}')
            self.status('OOM: retrying with a lower-memory profile')
            self.warn(f'OOM: {message} | retry: {stages[index+1]}')
        raise RuntimeError('No inference profile succeeded')

    def execute(self, request, settings, attempt=0):
        # Keep measurements separate from the proven inference path.
        threads = settings.get('cpu_threads',0)
        budget = nullcontext()
        if threads:
            import torch
            budget = cpu_thread_budget(torch, threads, self.emit)
        with budget, StageTrace(settings['device'], self.emit) as trace:
            with trace.stage('request'):
                return self.execute_traced(request, settings, attempt, trace)

    def sequential_generation(self, request, settings, model, params, config, folder, progress, trace):
        """Run the original ACE orchestration with disjoint LM and DiT lifetimes."""
        from acestep.handler import AceStepHandler
        from acestep.inference import generate_music
        from functools import wraps
        work = settings.get('component_workload') or workload(settings, request['params'], True)
        reserve = settings['desktop_ram_reserve_gib']
        def require_ram(required, stage):
            samples=settled_ram(required,ram_available,trim_host_allocator,time.sleep)
            available=samples[-1]
            self.emit('memory_plan', stage=stage, available_ram_gib=available,
                      admission_ram_gib=round(required,3),ram_samples_gib=samples)
            if available is None or available < required:
                raise RuntimeError(f'Sequential {stage}: {available} GiB RAM available, {required:.3f} GiB required')
        def require_vram(required, stage):
            reserve_gpu=settings['desktop_vram_reserve_gib']
            samples=settled_vram(required+reserve_gpu,lambda:self.hardware(settings)[0],time.sleep)
            usable=samples[-1]-reserve_gpu
            self.emit('memory_plan', stage=stage, usable_vram_gib=round(usable,3),
                      required_vram_gib=round(required,3),vram_admission_samples_gib=samples)
            if usable < required:
                raise RuntimeError(f'Sequential {stage}: {usable:.3f} GiB VRAM available, {required:.3f} GiB required')
        self.unload()
        lm_settings = dict(settings, offload=False, offload_dit=False, streaming=False,
                           backed_whole=False, stream_checkpoint_backing=False, stream_cache_mib=0, sequential=False,
                           init_llm=True, effective_lifecycle='offloading')
        require_ram(lm_load_ram_required(work,lm_settings)+reserve, 'sequential_lm')
        require_vram(lm_cuda_budget(work,settings),'sequential_lm_vram')
        with trace.stage('sequential:lm_load'):
            self.load(lm_settings,model,need_dit=False,trace=trace)
        lm = self.lm
        original = getattr(lm,'generate_with_stop_condition',None)
        if not callable(original) or not callable(getattr(lm,'unload',None)):
            self.unload()
            raise RuntimeError('Sequential mode: unsupported upstream LM lifecycle')
        calls = 0
        @wraps(original)
        def generate_lm(*args,**kwargs):
            nonlocal calls
            context = nullcontext()
            if settings.get('lm_cache_offload'):
                geometry = work['lm_cache_geometry']
                require_ram(geometry['host_gib']+reserve,'sequential_lm_cache_ram')
                require_vram(geometry['gpu_gib'],'sequential_lm_cache_vram')
                context = offloaded_lm_cache(lm.llm,geometry,self.emit)
            with trace.stage('lm:generate_with_stop_condition'), context:
                result = original(*args,**kwargs)
            if isinstance(result,dict) and result.get('success'):
                calls += 1
            return result
        lm.generate_with_stop_condition = generate_lm
        def load_dit():
            self.unload()
            if getattr(lm,'llm',None) is not None or getattr(lm,'llm_initialized',False):
                raise RuntimeError('Sequential mode: LM release could not be verified')
            self.emit('component_lifecycle',component='lm',state='released')
            dit_ram=isolated_dit_ram_required(work) if settings.get('effective_lifecycle')=='unloading_lazy' else staged_ram_required(work,settings)
            require_ram(dit_ram+reserve,'sequential_dit')
            require_vram(2.5 if settings.get('streaming') else dit_cuda_budget(work),'sequential_dit_vram')
            dit_settings = dict(settings, init_llm=False, sequential=False,
                                low_memory_lm=False, direct_gpu_lm=False)
            with trace.stage('sequential:dit_load'):
                self.load(dit_settings,model,need_dit=True,trace=trace)
            return self.dit
        def run_dit(handler,*args,**kwargs):
            if self.lifecycle:
                before=(self.lifecycle.decoder_forwards,self.lifecycle.vae_decodes)
                with trace.observe_components(handler,None):
                    result=handler.generate_music(*args,**kwargs)
                if isinstance(result,dict) and result.get('success'):
                    self.lifecycle.require_generation(before)
                return result
            before = self.streamer.completed_forwards if self.streamer is not None else 0
            audit = CudaExecutionAudit(handler.model,settings['device']) if settings.get('verify_cuda') else None
            vae = VaeCudaAudit(handler.vae,settings['device'])
            with trace.observe_components(handler,None), (audit if audit else nullcontext()), vae:
                result = handler.generate_music(*args,**kwargs)
                if not isinstance(result,dict) or not result.get('success'):
                    return result
                if self.streamer is not None:
                    self.streamer.require_progress(before)
                if audit:
                    self.emit('cuda_audit',**audit.result())
                self.emit('vae_cuda_audit',**vae.result())
                return result
        try:
            proxy = SequentialDispatch(AceStepHandler(),load_dit,run_dit,lambda: calls>0)
            result = checked(supported_call(generate_music,dict(dit_handler=proxy,llm_handler=lm,
                params=params,config=config,save_dir=str(folder),progress=progress),self.warn,
                ('dit_handler','llm_handler','params','config','save_dir')))
            proxy.require_complete()
            return result
        finally:
            lm.generate_with_stop_condition = original
            self.unload()

    def execute_traced(self, request, settings, attempt, trace):
        raw = request.get('params', {})
        project = request.get('project', {})
        op = request['op']
        model = raw.get('model') or settings['config']
        if op == 'generate' and raw.get('task_type') in ('lego', 'extract', 'complete'):
            if 'base' not in model.lower():
                raise RuntimeError('This operation requires a Base checkpoint')
            if not raw.get('instruction'):
                raise RuntimeError('An instrument instruction is required')
        if not settings['init_llm'] and (op in ('sample', 'format') or raw.get('sample_mode') or raw.get('use_format') or raw.get('thinking')):
            raise RuntimeError('Enable the LM or disable LM planning')
        settings = dict(settings, init_llm=settings['init_llm'] and (op == 'load' or needs_lm(op, raw)))
        sequential = bool(settings.get('sequential'))
        if sequential:
            if op != 'generate' or raw.get('sample_mode') or raw.get('use_format') or project.get('source') or project.get('reference') or raw.get('task_type','text2music')!='text2music' or not settings['init_llm']:
                raise RuntimeError('Sequential mode supports LM-assisted text2music without sample/format or source/reference audio')
        else:
            with trace.stage('model_load'):
                self.load(settings, model, need_dit=op not in ('sample', 'format'), trace=trace)
        if op == 'load':
            return {'model': model}
        from acestep.inference import GenerationParams, GenerationConfig, generate_music, create_sample, format_sample
        if op in ('sample', 'format') or raw.get('sample_mode') or raw.get('use_format'):
            opts = sample_params(raw)
            if op == 'sample' or raw.get('sample_mode'):
                query = raw.get('sample_query') or raw.get('prompt') or 'An original expressive song'
                sample = checked(supported_call(create_sample, dict(llm_handler=self.lm, query=query, instrumental=project.get('instrumental', False), vocal_language=raw.get('vocal_language'), **opts), self.warn))
            else:
                sample = checked(supported_call(format_sample, dict(llm_handler=self.lm, caption=raw.get('prompt', ''), lyrics='[Instrumental]' if project.get('instrumental') else raw.get('lyrics', ''), **opts), self.warn))
            data = sample_dict(sample)
            if op != 'generate':
                return data
            raw = dict(raw)
            for key, field in [('caption','prompt'), ('lyrics','lyrics'), ('bpm','bpm'), ('duration','audio_duration'), ('keyscale','key_scale'), ('timesignature','time_signature'), ('language','vocal_language')]:
                if data.get(key) is not None and (key in ('caption', 'lyrics') or not raw.get(field)):
                    raw[field] = data[key]
        params, config = split_params(raw, project)
        if not settings['init_llm']:
            params.update(thinking=False, use_cot_caption=False, use_cot_language=False, use_cot_metas=False)
        if raw.get('lm_repetition_penalty', 1.) != 1. and not (raw.get('sample_mode') or raw.get('use_format')):
            self.warn('LM repetition penalty only applies to draft/format operations')
        required = ('caption','lyrics','task_type','src_audio','reference_audio','duration','timesteps','instrumental')
        if params.get('task_type') == 'repaint':
            required += ('repainting_start', 'repainting_end', 'chunk_mask_mode')
        p = supported_call(GenerationParams, params, self.warn, required)
        job_id = request['id']
        if not isinstance(job_id, str) or not job_id or Path(job_id).name != job_id or job_id in ('.', '..'):
            raise ValueError('Invalid job identifier')
        out = Path(request['output']).expanduser().resolve() / job_id
        batches = variation_configs(config, settings['serial'])
        audios = []
        for i, batch in enumerate(batches):
            folder = out / f'attempt-{attempt+1:02d}-variant-{i+1:02d}'
            folder.mkdir(parents=True, exist_ok=True)
            if batch.get('seeds'):
                p = supported_call(GenerationParams, dict(params, seed=batch['seeds'][0]), self.warn, required)
            c = supported_call(GenerationConfig, batch, self.warn, ('batch_size','audio_format','seeds','use_random_seed'))
            self.status(f'Generating music {i+1}/{len(batches)}')
            started = time.monotonic()
            def progress(value=None, desc=None, **kwargs):
                if isinstance(value, (int, float)) and 0 <= value <= 1:
                    self.emit('progress', value=(i+float(value))/len(batches), message=str(desc or 'Generating'))
                elif desc:
                    self.status(desc)
            if settings['device'].startswith('cuda'):
                import torch
                torch.cuda.reset_peak_memory_stats(settings['device'])
            if not sequential and i>0 and settings.get('effective_lifecycle')=='unloading':
                with trace.stage('model_load'):
                    self.load(settings,model,need_dit=True,trace=trace)
            if sequential:
                with trace.stage('generation'):
                    result = self.sequential_generation(request,settings,model,p,c,folder,progress,trace)
            elif self.lifecycle:
                before=(self.lifecycle.decoder_forwards,self.lifecycle.vae_decodes)
                release=release_lm_before_dit(self.dit,self.lm,self.emit) if settings.get('effective_lifecycle')=='unloading' and settings['init_llm'] else nullcontext()
                with trace.observe_components(self.dit,self.lm), trace.stage('generation'), release:
                    result=checked(supported_call(generate_music,dict(dit_handler=self.dit,llm_handler=self.lm,params=p,config=c,save_dir=str(folder),progress=progress),self.warn,('dit_handler','llm_handler','params','config','save_dir')))
                    self.lifecycle.require_generation(before)
                if settings.get('effective_lifecycle')=='unloading':
                    self.unload()
            else:
                before_stream = self.streamer.completed_forwards if self.streamer is not None else 0
                if (settings.get('streaming') or settings.get('backed_whole')) and self.streamer is None:
                    raise StreamingUnsupported('Streaming profile was not installed')
                audit = CudaExecutionAudit(self.dit.model, settings['device']) if settings.get('verify_cuda') else None
                vae_audit = VaeCudaAudit(self.dit.vae, settings['device']) if settings.get('gpu_stage') else None
                with trace.observe_components(self.dit, self.lm), trace.stage('generation'), (audit if audit is not None else nullcontext()), (vae_audit if vae_audit is not None else nullcontext()):
                    result = checked(supported_call(generate_music, dict(dit_handler=self.dit, llm_handler=self.lm, params=p, config=c, save_dir=str(folder), progress=progress), self.warn, ('dit_handler','llm_handler','params','config','save_dir')))
                    if settings.get('streaming') or settings.get('backed_whole'):
                        self.streamer.require_progress(before_stream)
                    if audit is not None:
                        self.emit('cuda_audit', **audit.result())
                    if vae_audit is not None:
                        self.emit('vae_cuda_audit', **vae_audit.result())
            if settings['device'].startswith('cuda'):
                torch.cuda.synchronize(settings['device'])
                self.emit('metrics', device=settings['device'],
                          peak_allocated_bytes=torch.cuda.max_memory_allocated(settings['device']),
                          peak_reserved_bytes=torch.cuda.max_memory_reserved(settings['device']),
                          elapsed_seconds=time.monotonic()-started)
            self.warn(f'Generation and output: {time.monotonic()-started:.1f}s')
            for audio in result.audios:
                path = Path(audio.get('path') or '').resolve()
                if not path.is_file() or not path.stat().st_size:
                    raise RuntimeError(f'Generated file not found: {path}')
                ap = audio.get('params') or {}
                meta = {k:v for k,v in ap.items() if k in ('seed','bpm','duration','keyscale','timesignature','caption','lyrics','vocal_language') and isinstance(v,(str,int,float,bool,type(None)))}
                audios.append(dict(path=str(path), metas=meta, sample_rate=audio.get('sample_rate'), key=str(audio.get('key',''))))
            del result
            gc.collect()
        if not audios:
            raise RuntimeError('ACE returned no audio files')
        return audios


# ACE placement is estimated per request. CPU jobs use fixed admission floors
# and release any warm ACE components before measuring available memory.
ADAPTERS = {
    'ace-step': WorkerAdapter(('generate', 'sample', 'format', 'load', 'diagnose'),
                              'music', ('auto', 'cpu', 'cuda'), None, Runtime.handle_ace),
    **{name: WorkerAdapter(('audio_task',), spec.capability, (spec.device,), spec.ram_gib, run_audio)
       for name, spec in audio_tasks.ADAPTERS.items()},
}


def main():
    run_stdio(Runtime)


if __name__ == '__main__':
    main()
