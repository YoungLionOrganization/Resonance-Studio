"""Controlled subprocess for the native queue. No inference dependencies."""
import json
from pathlib import Path
import sys
import wave


def frame(identity, event, **data):
    return json.dumps(dict(request_id=identity, event=event, **data)).encode() + b'\n'


def send_result(job):
    path = Path(job["output"]) / job["id"] / "audio.wav"
    path.parent.mkdir(parents=True)
    with wave.open(str(path), "wb") as audio:
        audio.setparams((1, 2, 8000, 0, "NONE", ""))
        audio.writeframes(bytes(160))
    out.write(frame(job["id"], "result", data=[{"path": str(path)}]))


out = sys.stdout.buffer
handshake = Path("handshake.json")
if handshake.is_file():
    out.write(handshake.read_bytes() + b'\n')
else:
    out.write(b'{"event":"ready","protocol_version":1}\n')
job = json.loads(sys.stdin.buffer.readline())
if job["id"] == "batch-1":
    send_result(job)
    for expected in ("batch-2", "batch-3"):
        job = json.loads(sys.stdin.buffer.readline())
        if job["id"] != expected:
            sys.exit(1)
        send_result(job)
    sys.stdin.buffer.read()
    sys.exit(0)
if job["id"] == "reenter":
    out.write(frame("reenter", "progress", value=.41, message="stale-progress"))
    job = json.loads(sys.stdin.buffer.readline())
if job["id"] == "shutdown":
    out.write(frame("shutdown", "status", message="running"))
    sys.stdin.buffer.read()
    sys.exit(0)
if job["id"] == "warm":
    out.write(frame("warm", "error", message="first done"))
    job = json.loads(sys.stdin.buffer.readline())
    out.write(frame("warm", "log", message="stale-log"))
    out.write(frame("warm", "metrics", stale=True))
    out.write(frame("warm", "progress", value=.9))
    out.write(frame("warm", "error", message="stale-error"))
    out.write(frame("warm", "result", data=[]))

limit = 8 * 1024 * 1024
case = job["id"]
status = frame(case, "status", message="ok").rstrip()
if case.startswith("interrupt-"):
    _, stage, action = case.split("-")
    out.write(frame(case, "status", message="loading"))
    if stage == "generation":
        out.write(frame(case, "progress", value=.5, message=case))
    else:
        out.write(frame(case, "status", message=case))
    if action == "eof":
        sys.exit(0)
    # The test cancels the job or kills this process while it waits.
    sys.stdin.buffer.read()
    sys.exit(1)
if case.startswith("after-"):
    out.write(frame(case, "status", message=case))
elif case == "recover":
    sys.stderr.buffer.write(b"x" * (256 * 1024) + b"discarded-tail")
    out.write(frame(case, "metrics", value=1))
    # Second event fits the wire limit but exceeds remaining telemetry space.
    out.write(frame(case, "metrics", pad="z" * (limit - 80)))
    out.write(status.ljust(limit - 1) + b'\n')
elif case in ("next", "replacement"):
    out.write(frame(case, "status", message="current"))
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
        "untagged": b'{"event":"status","message":"ambiguous"}\n',
        "json": b'bad-private-text\n',
        "utf8": b'{"event":"log","message":"\xff"}\n',
        "progress": frame(case, "progress", value="high"),
        "shape": frame(case, 42),
        "payload": frame(case, "result", data=False),
    }[case])

# A result following a rejected frame must never complete the job.
send_result(job)
