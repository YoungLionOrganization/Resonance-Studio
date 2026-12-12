"""Controlled subprocess for the native queue. No inference dependencies."""
import json
from pathlib import Path
import sys
import wave

out = sys.stdout.buffer
out.write(b'{"event":"ready","protocol_version":1}\n')
job = json.loads(sys.stdin.buffer.readline())
limit = 8 * 1024 * 1024
status = b'{"event":"status","message":"ok"}'
case = job["id"]
if case == "recover":
    sys.stderr.buffer.write(b"x" * (256 * 1024) + b"discarded-tail")
    out.write(b'{"event":"metrics","value":1}\n')
    # Second event fits the wire limit but exceeds remaining telemetry space.
    out.write(b'{"event":"metrics","pad":"' + b'z' * (limit - 40) + b'"}\n')
    out.write(status.ljust(limit - 1) + b'\n')
elif case == "oversized":
    out.write(status.ljust(limit) + b'\n')
elif case == "partial":
    out.write(b'{"event":"result","data":[]}')
    sys.exit(0)
elif case == "unterminated":
    out.write(b' ' * limit)
    sys.stdin.buffer.read()
    sys.exit(1)
else:
    out.write({
        "json": b'bad-private-text\n',
        "utf8": b'{"event":"log","message":"\xff"}\n',
        "progress": b'{"event":"progress","value":"high"}\n',
        "shape": b'{"event":42}\n',
        "payload": b'{"event":"result","data":false}\n',
    }[case])

# A result following a rejected frame must never complete the job.
path = Path(job["output"]) / case / "audio.wav"
path.parent.mkdir(parents=True)
with wave.open(str(path), "wb") as audio:
    audio.setparams((1, 2, 8000, 0, "NONE", ""))
    audio.writeframes(bytes(160))
out.write(json.dumps({"event": "result", "data": [{"path": str(path)}]}).encode() + b'\n')
