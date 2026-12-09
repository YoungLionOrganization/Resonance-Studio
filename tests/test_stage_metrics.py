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


def test_counter_delta_omits_reset_or_missing_counters():
    from backends.ace_step.stage_metrics import counter_delta
    assert counter_delta(
        {'process_cpu_seconds':2.,'process_io_read_bytes':100,
         'system_pswpout_pages':9,'missing':4},
        {'process_cpu_seconds':5.,'process_io_read_bytes':120,
         'system_pswpout_pages':1}, 2.) == {
             'process_cpu_seconds':3.,'process_io_read_bytes':20,
             'process_cpu_average_cores':1.5}


def test_stage_boundary_details_and_swap_free_minimum():
    samples=iter([{'host_swap_free_bytes':100}, {'host_swap_free_bytes':80}])
    counters=iter([{'process_cpu_seconds':1.}, {'process_cpu_seconds':2.}])
    details=iter([{'process_pss_bytes':10}, {'process_pss_bytes':20}])
    events=[]
    with StageTrace('cpu',lambda event,**data:events.append(data),interval=10,
                    measure=lambda _:next(samples),counters=lambda:next(counters),
                    detail=lambda:next(details)) as trace:
        with trace.stage('request'):
            pass
    e=events[0]
    assert e['sampled_extrema']['host_swap_free_bytes']==80
    assert e['memory_detail_start']['process_pss_bytes']==10
    assert e['memory_detail_end']['process_pss_bytes']==20
    assert e['resource_delta']['process_cpu_seconds']==1.


def test_optional_resource_probe_failure_does_not_break_generation():
    def unavailable():
        raise OSError('not available')
    events=[]
    with StageTrace('cpu',lambda event,**data:events.append(data),interval=10,
                    measure=lambda _: {},counters=unavailable,detail=unavailable) as trace:
        with trace.stage('request'):
            pass
    assert events[0]['success']
    assert events[0]['resource_delta']=={}
    assert events[0]['memory_detail_end']=={}
