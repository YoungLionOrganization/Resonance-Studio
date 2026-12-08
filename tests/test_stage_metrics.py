from contextlib import contextmanager
import pytest
from backends.ace_step.stage_metrics import StageTrace

def test_nested_metrics_and_failure():
    points=iter([100,200,300,400])
    events=[]
    def measure(_):
        n=next(points)
        return {"process_rss_bytes":n,"host_available_bytes":1000-n}
    trace=StageTrace("cpu",lambda event,**data:events.append((event,data)),interval=10,measure=measure)
    with trace:
        with trace.stage("outer"):
            with pytest.raises(ValueError):
                with trace.stage("inner"):
                    raise ValueError("test")
    inner,outer=[x[1] for x in events]
    assert not inner["success"] and outer["success"]
    assert outer["sampled_extrema"]["process_rss_bytes"]==400
    assert outer["sampled_extrema"]["host_available_bytes"]==600

def test_component_wrapping_restores_on_failure():
    class Dit:
        @contextmanager
        def _load_model_context(self,name):
            yield name
    dit=Dit()
    original=dit._load_model_context
    events=[]
    with StageTrace("cpu",lambda event,**data:events.append(data),interval=10,measure=lambda _: {}) as trace:
        with pytest.raises(ValueError):
            with trace.observe_components(dit,None):
                with dit._load_model_context("model") as value:
                    assert value=="model"
                    raise ValueError()
    assert dit._load_model_context==original
    assert events[0]["stage"]=="component:model" and not events[0]["success"]
