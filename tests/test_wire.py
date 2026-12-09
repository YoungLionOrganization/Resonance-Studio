"""Exercise the transport without Qt, ACE, subprocesses or torch."""
from io import StringIO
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
    source=StringIO('not json\n[]\n{}\n'+json.dumps({'op':'generate','text':'Şarkı — Azərbaycan'},ensure_ascii=False)+'\n{"op":"shutdown"}\n')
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
    serve(Runtime,StringIO(),StringIO(),StringIO())
    assert unloaded==[True]
