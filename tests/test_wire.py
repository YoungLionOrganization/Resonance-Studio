"""Exercise the transport without Qt, ACE, subprocesses or torch."""
from io import BytesIO, StringIO
import json
from backends.ace_step.wire import serve


def test_utf8_events_and_recovery():
    unloaded=[]
    class Runtime:
        def __init__(self, emit): self.emit=emit
        def handle(self, request):
            self.emit('status',message=request['text'])
            return request['text']
        def unload(self): unloaded.append(True)
    source=BytesIO(('not json\n[]\n{}\n'+json.dumps({'op':'generate','text':'Şarkı — Azərbaycan'},ensure_ascii=False)+'\n{"op":"shutdown"}\n').encode())
    out,err=StringIO(),StringIO()
    serve(Runtime,source,out,err)
    events=[json.loads(line) for line in out.getvalue().splitlines()]
    assert [e['event'] for e in events]==['ready','error','error','error','status','result']
    assert events[-1]['data']=='Şarkı — Azərbaycan'
    assert 'Şarkı — Azərbaycan' in out.getvalue()
    assert 'Traceback' in err.getvalue() and 'Traceback' not in out.getvalue()
    assert unloaded==[True]


def test_eof_releases_runtime():
    unloaded=[]
    class Runtime:
        def __init__(self, emit): pass
        def unload(self): unloaded.append(True)
    serve(Runtime,BytesIO(),StringIO(),StringIO())
    assert unloaded==[True]


def test_invalid_numbers_oversized_events_and_long_errors_recover():
    class Runtime:
        def __init__(self, emit):
            pass

        def handle(self, request):
            if request['op'] == 'large':
                return 'ş' * (4 * 1024 * 1024)
            if request['op'] == 'fail':
                raise ValueError('a' * 5000)
            return 'ok'

        def unload(self):
            pass

    source = BytesIO(b'{"op":"bad","value":NaN}\n{"op":"large"}\n'
                     b'{"op":"fail"}\n{"op":"small"}\n')
    out = StringIO()
    serve(Runtime, source, out, StringIO())
    events = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [event['event'] for event in events] == ['ready', 'error', 'error', 'error', 'result']
    assert 'Invalid JSON number' in events[1]['message']
    assert '8 MiB' in events[2]['message']
    assert len(events[3]['message']) == 4096
    assert events[-1]['data'] == 'ok'


def test_request_identity_survives_delayed_callbacks_and_resets_after_errors():
    from contextvars import copy_context

    class Runtime:
        def __init__(self, emit):
            self.emit = emit

        def handle(self, request):
            if request['id'] == 'first':
                self.previous = copy_context()
                self.emit('status', message='loading')
                raise ValueError('failed')
            self.previous.run(self.emit, 'progress', value=.75)
            self.emit('metrics', request_id='wrong', value=1)
            return []

        def unload(self):
            pass

    source = BytesIO(b'{"op":"generate","id":"first"}\ninvalid\n'
                     b'{"op":"generate","id":"second"}\n')
    out = StringIO()
    serve(Runtime, source, out, StringIO())
    events = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [(e['event'], e.get('request_id')) for e in events] == [
        ('ready', None), ('status', 'first'), ('error', 'first'), ('error', None),
        ('progress', 'first'), ('metrics', 'second'), ('result', 'second')]
