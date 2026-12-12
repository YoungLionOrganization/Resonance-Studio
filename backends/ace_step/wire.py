"""UTF-8 JSON Lines transport. No GUI, model or device dependencies."""
from contextvars import ContextVar
import json
import os
import sys
import traceback


MAX_REQUEST_BYTES = 1024 * 1024
MAX_EVENT_BYTES = 8 * 1024 * 1024


def _reject_constant(value):
    raise ValueError(f'Invalid JSON number: {value}')


def serve(runtime_factory, input_stream, event_stream, error_stream):
    """One request at a time; malformed messages do not terminate the worker."""
    # A delayed callback in a copied context keeps its original request.
    # Never infer ownership from whichever job is running when it fires.
    owner = ContextVar('worker_request_id', default=None)

    def write(event, **data):
        data.pop('request_id', None)
        if owner.get():
            data['request_id'] = owner.get()
        line = json.dumps(dict(event=event, **data), ensure_ascii=False,
                          allow_nan=False, default=str) + '\n'
        if len(line.encode('utf-8')) > MAX_EVENT_BYTES:
            raise ValueError('Worker event exceeds 8 MiB')
        event_stream.write(line)
        event_stream.flush()

    def emit(event, **data):
        if owner.get() is not None:
            write(event, **data)

    runtime = runtime_factory(emit)
    write('ready', protocol_version=1)
    try:
        # Read bytes so an invalid frame cannot break decoding of its neighbours.
        while line := input_stream.readline(MAX_REQUEST_BYTES + 1):
            token = owner.set('')
            try:
                if len(line) > MAX_REQUEST_BYTES:
                    # Drain through LF without buffering or dispatching the tail.
                    while line and not line.endswith(b'\n'):
                        line = input_stream.readline(MAX_REQUEST_BYTES)
                    raise ValueError('Worker request exceeds 1 MiB')
                if not line.endswith(b'\n'):
                    raise ValueError('Worker request missing final newline')
                try:
                    text = line.decode('utf-8')
                except UnicodeDecodeError:
                    raise ValueError('Worker request requires UTF-8') from None
                request = json.loads(text, parse_constant=_reject_constant)
                if not isinstance(request, dict) or not isinstance(request.get('op'), str):
                    raise ValueError('Expected a JSON object with a string op')
                identity = request.get('id')
                if isinstance(identity, str) and identity:
                    if len(identity.encode('utf-8')) > 256:
                        raise ValueError('Worker request id exceeds 256 bytes')
                    owner.set(identity)
                if request['op'] == 'shutdown':
                    break
                emit('result', data=runtime.handle(request))
            except Exception as exc:
                traceback.print_exc(file=error_stream)
                message = str(exc)
                if len(message) > 4096:
                    message = message[:4095] + '…'
                emit('error', message=message.encode('utf-8', 'replace').decode('utf-8'))
            finally:
                owner.reset(token)
    finally:
        runtime.unload()


def run_stdio(runtime_factory):
    # Preserve the event pipe before redirecting native-library stdout.
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    with os.fdopen(os.dup(sys.stdout.fileno()), 'w', encoding='utf-8', newline='\n', buffering=1) as wire:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        sys.stdout = sys.stderr
        serve(runtime_factory, sys.stdin.buffer, wire, sys.stderr)
