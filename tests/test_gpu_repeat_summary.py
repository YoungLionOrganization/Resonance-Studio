from scripts.verify_gpu import summarize_repeats


def test_repeat_summary_preserves_failures_and_missing_metrics():
    def case(wall, rss, available, cpu):
        return dict(model='turbo',profile='adaptive',status='passed',
                    duration_seconds=wall,
                    stage_metrics=[
                        dict(stage='request',sampled_extrema=dict(process_rss_bytes=rss,
                             host_available_bytes=available),
                             resource_delta=dict(process_cpu_seconds=cpu)),
                        dict(stage='component:model',sampled_extrema=dict(process_rss_bytes=999),
                             resource_delta=dict(process_cpu_seconds=999))],
                    streaming=[dict(transfer_bytes=10,h2d_bytes=6,d2h_bytes=4),dict(transfer_bytes=20,h2d_bytes=12,d2h_bytes=8)])
    rows = [case(30,100,200,15),case(40,120,180,17),
            dict(model='turbo',profile='adaptive',status='failed',duration_seconds=1),
            dict(model='base',profile='adaptive',status='failed')]
    turbo,base = summarize_repeats(rows)
    assert (turbo['passed'],turbo['failed']) == (2,1)
    assert turbo['metrics']['wall_seconds'] == dict(samples=2,minimum=30,median=35,maximum=40)
    assert turbo['metrics']['process_rss_bytes']['maximum']==120
    assert turbo['metrics']['minimum_host_available_bytes']['minimum']==180
    assert turbo['metrics']['process_cpu_seconds']['median']==16
    assert turbo['metrics']['stream_h2d_bytes']['median']==18
    assert turbo['metrics']['stream_d2h_bytes']['median']==12
    assert turbo['metrics']['stream_transfer_bytes']['median']==30
    assert 'process_swap_bytes' not in turbo['metrics']
    assert base['passed']==0 and base['failed']==1 and base['metrics']=={}


def test_repeat_summary_counts_multiple_request_attempts_without_nested_double_count():
    row=dict(model='turbo',profile='adaptive',status='passed',duration_seconds=50,
             stage_metrics=[
                 dict(stage='request',sampled_extrema={'process_rss_bytes':200},
                      resource_delta={'process_cpu_seconds':3}),
                 dict(stage='request',sampled_extrema={'process_rss_bytes':100},
                      resource_delta={'process_cpu_seconds':4})])
    metrics=summarize_repeats([row])[0]['metrics']
    assert metrics['process_rss_bytes']['maximum']==200
    assert metrics['process_cpu_seconds']['median']==7


def test_legacy_transfer_totals_do_not_claim_a_direction():
    row=dict(model='turbo',profile='adaptive',status='passed',
             streaming=[dict(transfer_bytes=20)])
    metrics=summarize_repeats([row])[0]['metrics']
    assert metrics['stream_transfer_bytes']['median']==20
    assert 'stream_h2d_bytes' not in metrics and 'stream_d2h_bytes' not in metrics
