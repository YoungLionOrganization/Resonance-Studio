from backends.ace_step.hardware import system_memory, weight_gib, workload, adapt_profile, cap_vae_chunks, ram_required


def profile(**kwargs):
    return dict(dict(device='cuda', memory_mode='auto', offload=False,
                     offload_dit=False, quantization='int8', serial=False,
                     backend='pt', lm_cpu=False, vae_cpu=False), **kwargs)


def test_scan(tmp_path):
    file = tmp_path/'meminfo'
    file.write_text('MemTotal: 16777216 kB\nMemAvailable: 8388608 kB\nSwapTotal: 4194304 kB\nSwapFree: 2097152 kB\n')
    data = system_memory(file)
    assert data['ram_total'] == 16 and data['ram_free'] == 8 and data['swap_free'] == 2


def test_checkpoint_sizes(tmp_path):
    folder = tmp_path/'model'
    folder.mkdir()
    with (folder/'weights.safetensors').open('wb') as f:
        f.truncate(1024**3)
    (folder/'weights.safetensors.part').write_bytes(b'partial')
    assert weight_gib(tmp_path,'model') == 1
    assert weight_gib(tmp_path,'../model') == 0
    assert weight_gib(tmp_path,'..') == 0


def test_large_lm(tmp_path):
    s = dict(repo=str(tmp_path), config='acestep-v15-base', lm='acestep-5Hz-lm-1.7B')
    w = workload(s, dict(audio_duration=60), True)
    fast = adapt_profile(profile(), w, {}, 7, 8)
    assert fast['offload_dit'] and not fast['lm_cpu']
    safe = adapt_profile(profile(), w, {}, 4, 8, 'safe')
    assert safe['lm_cpu'] and safe['vae_cpu'] and safe['vae_chunk'] == 128
    assert ram_required(w, safe) > w['dit_gib']


def test_manual_and_small_model(tmp_path):
    s = dict(repo=str(tmp_path), config='acestep-v15-turbo', lm='acestep-5Hz-lm-0.6B')
    w = workload(s, dict(audio_duration=60), False)
    fast = adapt_profile(profile(), w, {}, 7, 8)
    assert not fast['offload_dit'] and fast['vae_chunk'] is None
    manual = adapt_profile(profile(memory_mode='manual'), w, {}, 3, 8)
    assert not manual['offload_dit'] and manual['vae_chunk'] is None


def test_native_chunk_cap():
    class Handler:
        def tiled_decode(self, latents, chunk_size=None, overlap=64):
            return latents,chunk_size,overlap
        def tiled_encode(self, audio, chunk_size=None):
            return audio,chunk_size
    h=Handler()
    assert cap_vae_chunks(h,128)==['tiled_decode','tiled_encode']
    assert h.tiled_decode('x',512,32)==('x',128,32)
    assert h.tiled_decode('x',64)==('x',64,64)
    assert h.tiled_encode('x')==('x',288000)


def test_streaming_uses_cuda_offloaded_lm_when_it_fits(tmp_path):
    settings = dict(repo=str(tmp_path), config='acestep-v15-base', lm='acestep-5Hz-lm-1.7B')
    work = workload(settings, dict(audio_duration=15), True)
    p = profile(memory_mode='stream', streaming=True, lm_cpu=True, quantization=None)
    selected = adapt_profile(p, work, {'ram_free': 12}, 6.5, 7.58)
    assert not selected['lm_cpu']
    assert selected['offload'] and selected['offload_dit'] and selected['vae_cpu']
    fallback = adapt_profile(p, work, {'ram_free': 12}, 4.0, 7.58)
    assert fallback['lm_cpu']
    retry = adapt_profile(p, work, {'ram_free': 12}, 6.5, 7.58, 'stream_cpu_lm')
    assert retry['lm_cpu']
    assert abs(ram_required(work, fallback) - ram_required(work, selected) - work['lm_gib']) < 1e-6


def test_streaming_direct_dit_unchanged(tmp_path):
    settings = dict(repo=str(tmp_path), config='acestep-v15-turbo', lm='acestep-5Hz-lm-1.7B')
    work = workload(settings, dict(audio_duration=15), False)
    selected = adapt_profile(profile(memory_mode='stream', streaming=True, quantization=None), work, {}, 6.5, 7.58)
    assert selected['lm_cpu'] and selected['vae_cpu']
    assert selected['offload_dit'] and selected['serial']

def test_staged_checkpoint_admission_has_separate_lm_guard(tmp_path):
    from backends.ace_step.hardware import staged_ram_required, lm_load_ram_required
    work=workload(dict(repo=str(tmp_path), config='acestep-v15-turbo', lm='acestep-5Hz-lm-1.7B'), dict(audio_duration=15), True)
    p=profile(memory_mode='stream', streaming=True, quantization=None, lm_cpu=False, offload=True, offload_dit=True)
    assert staged_ram_required(work,p)<ram_required(work,p)
    assert abs(ram_required(work,p)-staged_ram_required(work,p)-work['lm_gib'])<1e-6
    assert lm_load_ram_required(work,p)==work['lm_gib']+2
    assert lm_load_ram_required(work,dict(p,lm_cpu=True))==2*work['lm_gib']+2

def test_gpu_stage_prioritizes_full_dit_and_cuda_vae(tmp_path):
    w=workload(dict(repo=str(tmp_path), config='acestep-v15-turbo', lm='acestep-5Hz-lm-1.7B'),dict(audio_duration=15),True)
    p=profile(memory_mode='gpu_stage',stream_checkpoint_backing=True)
    full=adapt_profile(p,w,{},6.72,7.58)
    assert full['gpu_stage'] and full['backed_whole'] and not full['streaming']
    assert not full['vae_cpu'] and not full['lm_cpu'] and full['quantization'] is None
    assert full['offload'] and full['offload_dit']
    smaller=adapt_profile(p,w,{},5.2,7.58,'gpu_stage_single')
    assert smaller['streaming'] and not smaller['backed_whole'] and smaller['stream_max_blocks']==1
    assert not smaller['vae_cpu'] and not smaller['lm_cpu']
    rejected=adapt_profile(p,w,{},4,7.58)
    assert rejected['gpu_stage_lm_over_budget']


def test_adaptive_desktop_placement_and_reserves(tmp_path):
    from backends.ace_step.hardware import desktop_admission
    w=workload(dict(repo=str(tmp_path),config='acestep-v15-turbo',lm='acestep-5Hz-lm-1.7B'),dict(audio_duration=15),True)
    p=profile(memory_mode='adaptive',stream_checkpoint_backing=True)
    memory={'ram_total':16,'ram_free':10}
    big=adapt_profile(p,w,memory,18,24)
    assert big['desktop_strategy']=='resident' and not big['offload'] and not big['lm_cpu']
    staged=adapt_profile(p,w,memory,6.8,8)
    assert staged['desktop_strategy']=='staged' and staged['backed_whole']
    assert not staged['vae_cpu'] and not staged['lm_cpu']
    assert staged['desktop_ram_reserve_gib']==2.4
    assert desktop_admission(w,staged)>7.4
    limited=adapt_profile(p,w,memory,5.6,8)
    assert limited['streaming'] and limited['desktop_strategy']=='stream'
    assert limited['stream_reserve_mib']>1536
    assert not limited['lm_cpu']
    busy=adapt_profile(p,w,memory,3,8)
    assert busy['gpu_stage_lm_over_budget']
    assert desktop_admission(w,staged,True)<desktop_admission(w,staged)
    cpu=adapt_profile(dict(p,device='cpu'),w,memory,0,0)
    assert cpu['desktop_strategy']=='cpu' and desktop_admission(w,cpu)>16

def test_adaptive_manual_desktop_reserve(tmp_path):
    w=workload(dict(repo=str(tmp_path),config='acestep-v15-turbo',lm='acestep-5Hz-lm-0.6B'),dict(audio_duration=15),False)
    p=adapt_profile(profile(memory_mode='adaptive',desktop_ram_reserve_mib=4096,desktop_vram_reserve_mib=1024),w,{'ram_total':32},6,8)
    assert p['desktop_ram_reserve_gib']==4 and p['desktop_usable_vram_gib']==5
    assert p['streaming']

def test_adaptive_ram_rich_vram_poor_and_manual_strategies(tmp_path):
    from backends.ace_step.hardware import desktop_admission
    w=workload(dict(repo=str(tmp_path),config='acestep-v15-turbo',lm='acestep-5Hz-lm-1.7B'),dict(audio_duration=15),True)
    p=profile(memory_mode='adaptive',stream_checkpoint_backing=True)
    rich={'ram_total':64,'ram_free':40}
    scarce={'ram_total':16,'ram_free':8}
    hybrid=adapt_profile(p,w,rich,4,8)
    assert hybrid['desktop_strategy']=='hybrid' and hybrid['lm_cpu'] and hybrid['vae_cpu']
    assert hybrid['streaming'] and not hybrid['gpu_stage']
    assert desktop_admission(w,hybrid)<40
    assert adapt_profile(p,w,scarce,4,8)['gpu_stage_lm_over_budget']
    assert adapt_profile(p,w,rich,1,8)['policy_error']
    for mode in ('resident','staged','stream','hybrid'):
        selected=adapt_profile(dict(p,placement_policy=mode),w,rich,18,24)
        assert selected['desktop_strategy']==mode and not selected['policy_error']
        assert adapt_profile(dict(p,placement_policy=mode),w,rich,18,24,'gpu_stage_single')['desktop_strategy']==mode
    assert adapt_profile(dict(p,placement_policy='resident'),w,rich,5,8)['policy_error']
    assert adapt_profile(dict(p,placement_policy='staged'),w,rich,4,8)['policy_error']
    assert adapt_profile(dict(p,device='cpu'),w,rich,0,0)['desktop_strategy']=='cpu'


def test_lm_loader_policy_respects_residency(tmp_path):
    from backends.ace_step.hardware import select_lm_loader
    s=dict(repo=str(tmp_path),config='acestep-v15-turbo',lm='acestep-5Hz-lm-1.7B')
    folder=tmp_path/'checkpoints'/s['lm']
    folder.mkdir(parents=True)
    (folder/'model.safetensors').touch()
    work=workload(s,dict(audio_duration=15),True)
    p=profile(**s,memory_mode='adaptive',lm_loader_policy='auto')
    resident=adapt_profile(p,work,{'ram_total':32,'ram_free':20},18,24)
    assert select_lm_loader(resident,work)['effective_lm_loader']=='bf16_host'
    direct=select_lm_loader(dict(resident,lm_loader_policy='direct_gpu'),work)
    assert direct['direct_gpu_lm'] and not direct['policy_error']
    staged=adapt_profile(p,work,{'ram_total':32,'ram_free':20},7,8)
    assert select_lm_loader(dict(staged,lm_loader_policy='direct_gpu'),work)['policy_error']
    hybrid=adapt_profile(p,work,{'ram_total':64,'ram_free':40},4,8)
    assert select_lm_loader(hybrid,work)['effective_lm_loader']=='standard'


def test_candidate_rejections_report_both_budgets(tmp_path):
    from backends.ace_step.hardware import placement_candidates
    s=dict(repo=str(tmp_path),config='acestep-v15-turbo',lm='acestep-5Hz-lm-1.7B')
    w=dict(workload(s,dict(audio_duration=15),True),dit_gib=4.46,lm_gib=3.45,aux_gib=1.42)
    p=profile(**s,memory_mode='adaptive',stream_checkpoint_backing=True,lm_loader_policy='auto')
    rows=placement_candidates(p,w,{'ram_total':14.53,'ram_free':7.914},5.541,7.5775)
    assert not any(row['feasible'] for row in rows)
    stream=next(row for row in rows if row['strategy']=='stream')
    assert 'LM exceeds CUDA budget' in stream['reasons']
    assert 'Host RAM below cold admission estimate' in stream['reasons']
    assert stream['ram_shortfall_gib']>1.6
    rich=placement_candidates(p,w,{'ram_total':64,'ram_free':40},4,8)
    assert [r['strategy'] for r in rich if r['feasible']]==['hybrid']


def test_sequential_admission_retains_separate_phase_guards(tmp_path):
    from backends.ace_step.hardware import desktop_admission, staged_ram_required, lm_load_ram_required
    s=dict(repo=str(tmp_path),config='acestep-v15-turbo',lm='acestep-5Hz-lm-1.7B')
    w=workload(s,dict(audio_duration=15),True)
    p=adapt_profile(profile(**s,memory_mode='adaptive',placement_policy='sequential',
        stream_checkpoint_backing=True),w,{'ram_total':16,'ram_free':12},6,8)
    assert p['sequential'] and p['desktop_strategy']=='sequential'
    assert not p['lm_cpu'] and not p['vae_cpu']
    assert desktop_admission(w,p)==max(staged_ram_required(w,p),lm_load_ram_required(w,p))+p['desktop_ram_reserve_gib']
    no_lm=dict(w,lm_gib=0)
    assert adapt_profile(profile(**s,memory_mode='adaptive',placement_policy='sequential'),no_lm,{'ram_total':16},6,8)['policy_error']


def test_lifecycle_automatic_choices_and_isolated_admission(tmp_path):
    from backends.ace_step.hardware import desktop_admission, placement_candidates
    s=dict(repo=str(tmp_path),config='acestep-v15-turbo',lm='acestep-5Hz-lm-1.7B')
    w=dict(workload(s,dict(audio_duration=15),True),dit_gib=4.46,lm_gib=3.45,aux_gib=1.42,lifecycle_eligible=True)
    p=profile(**s,memory_mode='adaptive',placement_policy='stream',lifecycle_policy='auto',stream_checkpoint_backing=True)
    for free,mode in ((8.531,'unloading_lazy'),(14,'unloading'),(16,'lazy'),(20,'offloading')):
        m={'ram_total':14.53 if free<10 else 16,'ram_free':free}
        # Fix the same desktop reserve across the test examples.
        p['desktop_ram_reserve_mib']=2232
        result=adapt_profile(p,w,m,5.667,7.5775)
        assert result['effective_lifecycle']==mode
        if free==8.531:
            assert result['sequential']
            assert 8.13<desktop_admission(w,result)<8.15
            assert desktop_admission(w,result)<free
    rich=adapt_profile(dict(p,placement_policy='auto'),w,{'ram_total':32,'ram_free':20},18,24)
    assert rich['desktop_strategy']=='resident' and rich['effective_lifecycle']=='offloading'
    assert adapt_profile(p,dict(w,lifecycle_eligible=False),{'ram_total':16,'ram_free':8},6,8)['effective_lifecycle']=='offloading'
    for mode in ('offloading','unloading','lazy','unloading_lazy'):
        result=adapt_profile(dict(p,lifecycle_policy=mode),w,{'ram_total':32,'ram_free':24},6,8)
        assert result['effective_lifecycle']==mode
    assert adapt_profile(dict(p,lifecycle_policy='lazy'),dict(w,lifecycle_eligible=False),{'ram_total':16},6,8)['policy_error']
    rows=placement_candidates(dict(p,placement_policy='auto'),w,{'ram_total':14.53,'ram_free':8.531},5.667,7.5775)
    assert any(row['feasible'] and row['strategy']=='stream' and row['lifecycle']=='unloading_lazy' for row in rows)


def test_marginal_ram_recheck_does_not_relax_threshold():
    from backends.ace_step.hardware import settled_ram
    readings=iter([8.136,8.137,8.141])
    reclaimed=[]
    pauses=[]
    assert settled_ram(8.139,lambda:next(readings),lambda:reclaimed.append(True),pauses.append)==[8.136,8.137,8.141]
    assert reclaimed==[True] and pauses==[.25,.25]
    assert settled_ram(8.139,lambda:8.136,lambda:None,lambda _:None)==[8.136]*5
    assert settled_ram(8.139,lambda:7,lambda:None,lambda _:None)==[7]
    assert settled_ram(8.139,lambda:None,lambda:None,lambda _:None)==[None]


def test_cold_plan_uses_current_lifecycle_and_preserves_preferences(tmp_path):
    from backends.ace_step.hardware import cold_profile, desktop_admission
    s=dict(repo=str(tmp_path),config='acestep-v15-turbo',lm='acestep-5Hz-lm-1.7B')
    work=dict(workload(s,dict(audio_duration=15),True),dit_gib=4.46,lm_gib=3.45,
              aux_gib=1.42,lifecycle_eligible=True)
    p=profile(**s,memory_mode='adaptive',lifecycle_policy='auto',
              placement_policy='auto',stream_checkpoint_backing=True)
    original=dict(p)
    high,_=cold_profile(p,work,{'ram_total':16,'ram_free':16},5.667,7.5775)
    low,rows=cold_profile(p,work,{'ram_total':16,'ram_free':9},5.667,7.5775)
    assert high['desktop_strategy']==low['desktop_strategy']=='stream'
    assert high['effective_lifecycle']!=low['effective_lifecycle']=='unloading_lazy'
    assert any(r['strategy']=='stream' and r['feasible'] and r['lifecycle']=='unloading_lazy' for r in rows)
    assert desktop_admission(work,low)<9 and p==original
    cpu,_=cold_profile(dict(p,device='cpu'),work,{'ram_total':64,'ram_free':40},0,0)
    assert cpu['desktop_strategy']=='cpu' and not cpu.get('policy_error')


def test_cold_candidates_cannot_bypass_cuda_lm_requirement(tmp_path):
    from backends.ace_step.hardware import cold_profile
    s=dict(repo=str(tmp_path),config='acestep-v15-turbo',lm='acestep-5Hz-lm-1.7B')
    work=workload(s,dict(audio_duration=15),True)
    p=profile(**s,memory_mode='adaptive',verify_cuda_lm=True)
    selected,rows=cold_profile(p,work,{'ram_total':64,'ram_free':40},4,8)
    assert not any(r['feasible'] for r in rows)
    assert 'CUDA LM execution required' in next(r for r in rows if r['strategy']=='hybrid')['reasons']
    assert selected['gpu_stage_lm_over_budget']


def test_settled_vram_never_accepts_below_required():
    from backends.ace_step.hardware import settled_vram
    samples=iter([5.30,5.47,5.50,5.55,5.58])
    pauses=[]
    assert settled_vram(5.606,lambda:next(samples),pauses.append)==[5.30,5.47,5.50,5.55,5.58]
    assert pauses==[.25]*4


def test_settled_vram_stops_on_recovery_or_large_shortfall():
    from backends.ace_step.hardware import settled_vram
    samples=iter([5.45,5.61])
    assert settled_vram(5.606,lambda:next(samples),lambda _:None)==[5.45,5.61]
    assert settled_vram(5.606,lambda:4.9,lambda _:None)==[4.9]


def test_cpu_thread_budget_scoped_and_affinity_aware(monkeypatch):
    import pytest
    from backends.ace_step import hardware

    class Torch:
        threads = 12
        def get_num_threads(self):
            return self.threads
        def set_num_threads(self, value):
            self.threads = value

    torch = Torch()
    monkeypatch.setattr(hardware, 'available_cpu_threads', lambda: 6)
    events = []
    emit = lambda event, **data: events.append((event, data))
    with hardware.cpu_thread_budget(torch, 0, emit):
        assert torch.threads == 12
    assert not events
    with pytest.raises(RuntimeError, match='generation failed'):
        with hardware.cpu_thread_budget(torch, 8, emit):
            assert torch.threads == 6
            raise RuntimeError('generation failed')
    assert torch.threads == 12
    assert events == [('cpu_thread_budget', dict(requested=8,effective=6,
                                                previous=12,scope='pytorch_intra_op'))]
    with hardware.cpu_thread_budget(torch, 2, emit):
        assert torch.threads == 2
    assert torch.threads == 12


def test_cpu_thread_budget_validates_protocol_input():
    import pytest
    from backends.ace_step.hardware import validate_cpu_threads
    for invalid in (-1, 257, True, '4', 2.5, None):
        with pytest.raises(ValueError):
            validate_cpu_threads(invalid)
    assert validate_cpu_threads(0) == 0
    assert validate_cpu_threads(256) == 256


def test_legacy_automatic_modes_never_quantize_implicitly():
    from backends.ace_step.hardware import memory_profile
    for mode in ('auto', 'gpu', 'safe'):
        for quant in ('auto', 'off'):
            p = memory_profile(dict(device='cuda', memory_mode=mode, quantization=quant,
                                    backend='pt'), 7.0, 8.0, duration=30)
            assert p['quantization'] is None
    explicit = memory_profile(dict(device='cuda', memory_mode='auto', quantization='int8',
                                   backend='pt'), 7.0, 8.0, duration=30)
    assert explicit['quantization'] == 'int8_weight_only'
    assert not explicit['offload_dit']
    unquantized = memory_profile(dict(device='cuda', memory_mode='auto', quantization='auto',
                                      backend='pt'), 7.0, 8.0, duration=30)
    assert unquantized['offload_dit']


def test_long_sft_lm_cache_offload_fits_logged_resources(tmp_path):
    from backends.ace_step.hardware import cold_profile, desktop_admission, lm_cuda_budget, lm_cache_geometry
    s=dict(repo=str(tmp_path),config='acestep-v15-sft',lm='acestep-5Hz-lm-1.7B')
    folder=tmp_path/'checkpoints'/s['lm']
    folder.mkdir(parents=True)
    (folder/'model.safetensors').touch()
    geometry=lm_cache_geometry(dict(model_type='qwen3',num_hidden_layers=28,
        num_attention_heads=16,num_key_value_heads=8,hidden_size=2048,head_dim=128,
        max_position_embeddings=40960))
    w=dict(workload(s,dict(audio_duration=260),True),dit_gib=4.46,lm_gib=3.45,
           aux_gib=1.42,lifecycle_eligible=True,lm_cache_geometry=geometry)
    p=profile(**s,memory_mode='adaptive',lifecycle_policy='auto',lm_loader_policy='auto')
    memory={'ram_total':14.53,'ram_free':9.376}
    chosen,rows=cold_profile(p,w,memory,6.188,7.5775)
    assert chosen['lm_cache_offload'] and chosen['sequential'] and not chosen['lm_cpu']
    assert not chosen['gpu_stage_lm_over_budget'] and chosen['quantization'] is None
    assert chosen['desktop_vram_reserve_gib'] == 7.5775*.08
    assert lm_cuda_budget(w,chosen)<chosen['desktop_usable_vram_gib']<lm_cuda_budget(w)
    assert desktop_admission(w,chosen)<=memory['ram_free']
    assert any(r['feasible'] and r['lm_cache_offload'] for r in rows)
    unsupported,_=cold_profile(p,dict(w,lm_cache_geometry=None),memory,6.188,7.5775)
    assert unsupported['gpu_stage_lm_over_budget']
    insufficient,_=cold_profile(p,w,memory,4,7.5775)
    assert insufficient['gpu_stage_lm_over_budget']
    ample,_=cold_profile(p,w,memory,7,7.5775)
    assert not ample['lm_cache_offload']


def test_offloaded_cache_geometry_rejects_unsupported_attention():
    from backends.ace_step.hardware import lm_cache_geometry
    config=dict(model_type='qwen3',num_hidden_layers=28,num_attention_heads=16,
                num_key_value_heads=8,hidden_size=2048,head_dim=128,
                max_position_embeddings=40960)
    assert lm_cache_geometry(config)
    assert lm_cache_geometry(dict(config,use_sliding_window=True)) is None
    assert lm_cache_geometry(dict(config,model_type='unknown')) is None
    assert lm_cache_geometry(dict(config,num_key_value_heads=3)) is None
    assert lm_cache_geometry(dict(config,max_position_embeddings=2048)) is None
