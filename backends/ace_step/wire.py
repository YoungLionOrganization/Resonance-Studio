"""UTF-8 JSON Lines transport. No GUI, model or device dependencies."""
import json
import os
import sys
import traceback


def serve(runtime_factory, input_stream, event_stream, error_stream):
    """One request at a time; malformed messages do not terminate the worker."""
    def emit(event, **data):
        event_stream.write(json.dumps(dict(event=event, **data), ensure_ascii=False, default=str)+'\n')
        event_stream.flush()
    runtime = runtime_factory(emit)
    emit('ready', protocol_version=1)
    try:
        for line in input_stream:
            try:
                request = json.loads(line)
                if not isinstance(request, dict) or not isinstance(request.get('op'), str):
                    raise ValueError('Expected a JSON object with a string op')
                if request['op'] == 'shutdown':
                    break
                emit('result', data=runtime.handle(request))
            except Exception as exc:
                traceback.print_exc(file=error_stream)
                emit('error', message=str(exc))
    finally:
        runtime.unload()


def run_stdio(runtime_factory):
    # Preserve the event pipe before redirecting native-library stdout.
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    with os.fdopen(os.dup(sys.stdout.fileno()), 'w', encoding='utf-8', newline='\n', buffering=1) as wire:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        sys.stdout = sys.stderr
        serve(runtime_factory, sys.stdin, wire, sys.stderr)
