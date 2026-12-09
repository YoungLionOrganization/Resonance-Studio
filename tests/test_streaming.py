"""Streaming policy tests run on CPU CI; no claim of CUDA verification."""
import json
import struct
import sys
from pathlib import Path
from types import SimpleNamespace
import pytest

from backends.ace_step.streaming import group_end, BlockStreamer, StreamingUnsupported, MIB
from backends.ace_step.local_worker import memory_profile
from scripts.verify_gpu import checkpoint_files, validate_events, memory_plans


@pytest.mark.parametrize("sizes,start,budget,limit,end", [
    ([100, 200, 300], 0, 300, 3, 2),
    ([100, 200, 300], 1, 500, 3, 3),
    ([100, 200, 300], 0, 1000, 1, 1),
    ([100, 200, 300], 2, 1, 3, 3),
    ([100, 200, 300], 0, 299, 3, 1),
])
def test_group_planning(sizes, start, budget, limit, end):
    assert group_end(sizes, start, budget, limit) == end


class Device:
    def __init__(self, name, index=None):
        if isinstance(name, Device):
            self.type, self.index = name.type, name.index
        else:
            self.type = name.split(":")[0]
            self.index = int(name.split(":")[1]) if ":" in name else index
    def __eq__(self, other):
        return isinstance(other, Device) and (self.type, self.index) == (other.type, other.index)


class Weight:
    def __init__(self, index):
        self.index = index
        self.device = Device("cpu")
        self.requires_grad = False
    def numel(self): return 16*MIB
    def element_size(self): return 1
    def untyped_storage(self): return self
    def data_ptr(self): return self.index
    def to(self, device=None):
        self.device = Device(device)
        return self


class Hook:
    def __init__(self, hooks, callback):
        self.hooks, self.callback = hooks, callback
        hooks.append(callback)
    def remove(self):
        self.hooks.remove(self.callback)


class Module:
    training = False
    def __init__(self, weight=None, children=()):
        self.weight = weight
        self._children = list(children)
        self.pre, self.post = [], []
    def children(self): return iter(self._children)
    def parameters(self):
        if self.weight:
            yield self.weight
        for child in self._children:
            yield from child.parameters()
    def named_parameters(self, **_):
        return [(str(i), p) for i, p in enumerate(self.parameters())]
    def buffers(self): return iter(())
    def _apply(self, fn, recurse=True):
        if self.weight:
            fn(self.weight)
        if recurse:
            for child in self.children():
                child._apply(fn)
        return self
    def to(self, device):
        return self._apply(lambda p: p.to(device))
    def register_forward_pre_hook(self, callback):
        return Hook(self.pre, callback)
    def register_forward_hook(self, callback, **_):
        return Hook(self.post, callback)
    def __call__(self, x):
        for hook in list(self.pre):
            hook(self, (x,))
        result = None
        try:
            if self.weight and self.weight.device.type != "cuda":
                raise RuntimeError("not resident")
            result = self.forward(x)
            return result
        finally:
            for hook in list(self.post):
                hook(self, (x,), result)
    def forward(self, x):
        return x+1


class ModuleList(Module):
    def __len__(self): return len(self._children)
    def __iter__(self): return iter(self._children)


class Decoder(Module):
    def __init__(self):
        self.layers = ModuleList(children=[Module(Weight(i+2)) for i in range(5)])
        super().__init__(Weight(1), [self.layers])
    def forward(self, x):
        for layer in self.layers:
            x = layer(x)
        return x


@pytest.fixture
def fake_cuda(monkeypatch):
    free = [320*MIB]
    cuda = SimpleNamespace(current_device=lambda: 0,
                           mem_get_info=lambda _: (free[0], 1024*MIB),
                           memory_reserved=lambda _: 0,
                           memory_allocated=lambda _: 0)
    fake = SimpleNamespace(nn=SimpleNamespace(Module=Module, ModuleList=ModuleList),
                           device=Device, cuda=cuda, is_grad_enabled=lambda: False)
    monkeypatch.setitem(sys.modules, "torch", fake)
    model = Module()
    model.decoder = Decoder()
    model._children.append(model.decoder)
    return model, free


def test_dynamic_residency_and_cleanup(fake_cuda):
    model, free = fake_cuda
    streamer = BlockStreamer(model, "cuda:0", reserve_mib=256, max_blocks=3)
    streamer.activate()
    try:
        assert model.decoder(0) == 5
        assert streamer.stats()["max_resident_blocks"] == 3
        assert streamer.stats()["completed_forwards"] == 1
        assert all(p.device.type == "cpu" for p in model.decoder.layers.parameters())
        # A lower budget must reduce group size without dropping any blocks.
        free[0] = 272*MIB
        loads = streamer.group_loads
        assert model.decoder(0) == 5
        assert streamer.group_loads-loads == 5
        assert streamer.stats()["block_calls"] == 10
    finally:
        streamer.deactivate()
    assert all(p.device.type == "cpu" for p in model.parameters())
    stats=streamer.stats()
    assert stats["h2d_bytes"] == 160*MIB
    assert stats["d2h_bytes"] == 160*MIB
    assert stats["transfer_bytes"] == 320*MIB
    assert all(not block.pre and not block.post for block in model.decoder.layers)


def test_streaming_oom_releases_residency(fake_cuda):
    model, free = fake_cuda
    streamer = BlockStreamer(model, "cuda:0", reserve_mib=256, max_blocks=2)
    streamer.activate()
    try:
        free[0] = 260*MIB
        with pytest.raises(RuntimeError, match="out of memory"):
            model.decoder(0)
    finally:
        streamer.deactivate()
    assert not streamer.active
    assert not streamer.resident
    assert all(p.device.type == "cpu" for p in model.parameters())


def test_incomplete_forward_fails(fake_cuda):
    model, _ = fake_cuda
    model.decoder.forward = lambda x: model.decoder.layers._children[0](x)
    streamer = BlockStreamer(model, "cuda:0", reserve_mib=256, max_blocks=2)
    streamer.activate()
    try:
        with pytest.raises(StreamingUnsupported, match="every block"):
            model.decoder(0)
    finally:
        streamer.deactivate()


def test_explicit_stream_profile():
    settings = dict(device="cuda", memory_mode="stream", quantization="int8",
                    offload=False, offload_dit=False, backend="vllm")
    profile = memory_profile(settings, 7, 8)
    assert profile["streaming"] and profile["offload"] and profile["offload_dit"]
    assert profile["quantization"] is None and profile["backend"] == "pt"
    assert profile["lm_cpu"] and profile["vae_cpu"] and profile["serial"]


def test_checkpoint_header_rejects_truncation(tmp_path):
    (tmp_path/"config.json").write_text("{}")
    header = json.dumps({"weights": {"dtype": "F32", "shape": [2], "data_offsets": [0, 8]}}).encode()
    weights = tmp_path/"model.safetensors"
    weights.write_bytes(struct.pack("<Q", len(header))+header+b"abcdefgh")
    assert checkpoint_files(tmp_path)[0]["tensors"] == 1
    weights.write_bytes(weights.read_bytes()[:-1])
    with pytest.raises(ValueError, match="Truncated"):
        checkpoint_files(tmp_path)


def test_gpu_evidence_cannot_pass_without_complete_cuda_audit():
    events = [
        {"event":"result", "data":[{"path":"track.wav"}]},
        {"event":"cuda_audit", "device":"cuda:0", "completed_forwards":2,
         "decoder_blocks":5, "executed_blocks":5, "block_calls":10, "cuda_elapsed_ms":10},
        {"event":"metrics", "peak_allocated_bytes":100, "peak_reserved_bytes":120},
        {"event":"streaming", "completed_forwards":2, "blocks":5,
         "executed_blocks":5, "max_resident_blocks":2, "transfer_bytes":500},
    ]
    assert validate_events(events, "stream")[0][0]["path"] == "track.wav"
    with pytest.raises(ValueError, match="missing result/audit"):
        validate_events([e for e in events if e["event"] != "cuda_audit"], "stream")
    events[1]["executed_blocks"] = 4
    with pytest.raises(ValueError, match="Incomplete CUDA"):
        validate_events(events, "stream")
    events[1]["executed_blocks"] = 5
    events[3]["max_resident_blocks"] = 5
    with pytest.raises(ValueError, match="partial"):
        validate_events(events, "stream")

def test_unexpected_full_gpu_residency_is_rejected(fake_cuda):
    model, _ = fake_cuda
    streamer = BlockStreamer(model, "cuda:0", reserve_mib=256, max_blocks=2)
    # Emulate an upstream component that moved an entire decoder unexpectedly.
    model.decoder.layers._children[4].to(Device("cuda:0"))
    with pytest.raises(StreamingUnsupported, match="Unexpected decoder block"):
        streamer.activate()
    assert not streamer.active
    assert all(p.device.type == "cpu" for p in model.parameters())
    # Failure is explicit; no forward is reported as successful.
    assert streamer.stats()["completed_forwards"] == 0

def test_streaming_requires_observed_partial_forward(fake_cuda):
    model, _ = fake_cuda
    streamer = BlockStreamer(model, "cuda:0", reserve_mib=256, max_blocks=64)
    assert streamer.max_blocks == 4
    with pytest.raises(StreamingUnsupported, match="No complete"):
        streamer.require_progress(0)
    streamer.activate()
    try:
        assert model.decoder(0) == 5
        streamer.require_progress(0)
        with pytest.raises(StreamingUnsupported, match="No complete"):
            streamer.require_progress(1)
    finally:
        streamer.deactivate()

def test_preserve_failed_preflight_memory_plan(tmp_path):
    plan = {"event": "memory_plan", "available_ram_gib": 8.5,
            "estimated_ram_gib": 11.2, "lm_placement": "cuda_bf16_offload"}
    assert memory_plans(tmp_path) == []
    (tmp_path/"events.jsonl").write_text(
        json.dumps(plan)+"\n"+json.dumps({"event": "error", "message": "RAM guard"})+"\n{")
    assert memory_plans(tmp_path) == [plan]

def test_whole_component_retains_all_blocks_between_forwards(fake_cuda):
    model, free = fake_cuda
    free[0]=512*MIB
    streamer=BlockStreamer(model,"cuda:0",reserve_mib=256,max_blocks=2,whole=True)
    streamer.activate()
    try:
        assert model.decoder(0)==5
        assert model.decoder(5)==10
        streamer.require_progress(0)
        assert streamer.group_loads==1
        assert streamer.max_resident==5
        assert streamer.completed_forwards==2
        assert all(p.device.type=="cuda" for p in model.decoder.layers.parameters())
    finally:
        streamer.deactivate()
    assert all(p.device.type=="cpu" for p in model.parameters())

def test_whole_component_budget_rejection_cleans_up(fake_cuda):
    model,free=fake_cuda
    streamer=BlockStreamer(model,"cuda:0",reserve_mib=256,whole=True)
    with pytest.raises(RuntimeError,match="out of memory"):
        streamer.activate()
    assert not streamer.active and not streamer.resident
    assert all(p.device.type=="cpu" for p in model.parameters())

def test_gpu_utilization_parser_and_summary():
    from scripts.gpu_usage import parse_gpu_rows, summarize
    devices=parse_gpu_rows("0, GPU-a, 70, 6000, 8000\n1, GPU-b, N/A, 1, 8000\n")
    assert len(devices)==1 and devices[0]["utilization_percent"]==70
    second=dict(devices[0],utilization_percent=90,memory_used_mib=6500)
    report=summarize([{"devices":devices},{"devices":[second]}])
    assert report[0]["mean_utilization_percent"]==80
    assert report[0]["peak_memory_used_mib"]==6500


def test_deactivate_releases_cache_and_static_after_group_error(fake_cuda, monkeypatch):
    model, _ = fake_cuda
    streamer = BlockStreamer(model, "cuda:0", reserve_mib=256, max_blocks=2)
    streamer.activate()
    streamer.load_group(0,1)
    streamer.cached,streamer.resident=streamer.resident,[]
    streamer.load_group(1,2)
    original=streamer.release_group
    calls=[]
    def fail_once():
        original()
        calls.append(True)
        if len(calls)==1:
            raise RuntimeError('simulated group release failure')
    monkeypatch.setattr(streamer,'release_group',fail_once)
    with pytest.raises(RuntimeError,match='simulated group release failure'):
        streamer.deactivate()
    assert not streamer.active and not streamer.cached and not streamer.resident
    assert all(p.device.type=='cpu' for p in model.parameters())
    assert not streamer.hooks
