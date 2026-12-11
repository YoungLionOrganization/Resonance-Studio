"""Contract tests for the zero-dependency MCP stdio JSON-RPC bridge."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from mcp import resonance_mcp as mcp

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "mcp" / "resonance_mcp.py"
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "contract-test", "version": "1"},
    },
}
INITIALIZED = {"jsonrpc": "2.0", "method": "notifications/initialized"}


def _roundtrip(messages, runner):
    stdin = io.StringIO("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in messages))
    stdout = io.StringIO()
    assert mcp.serve(stdin=stdin, stdout=stdout, runner=runner) == 0
    return [json.loads(line) for line in stdout.getvalue().splitlines()]


def test_initialize_ping_and_tools_list():
    replies = _roundtrip(
        [
            INITIALIZE,
            INITIALIZED,
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
        ],
        runner=lambda *_: (0, "", ""),
    )
    assert [r["id"] for r in replies] == [1, 2, 3]
    assert replies[0]["result"]["serverInfo"]["name"] == "resonance-studio-mcp"
    assert replies[1]["result"] == {}
    tools = replies[2]["result"]["tools"]
    names = {t["name"] for t in tools}
    assert len(tools) == 15
    assert {"studio_status", "studio_models_info", "studio_library_list", "studio_generate"} <= names
    assert all("inputSchema" in t and "description" in t for t in tools)


def test_tools_call_unicode_errors_and_parse_errors():
    recorded = []

    def fake_runner(method, arguments):
        recorded.append((method, arguments))
        if method == "generate":
            return 0, json.dumps(
                {"version": 1, "id": "x", "result": {"accepted": True, "job_id": "j-1", "caption": arguments["prompt"]}},
                ensure_ascii=False,
            ), ""
        if method == "job.cancel":
            return 4, json.dumps(
                {"version": 1, "id": "x", "error": {"code": "permission_denied", "message": "denied"}},
            ), ""
        return 3, "", "No reachable automation session"

    stdin = io.StringIO(
        json.dumps(INITIALIZE) + "\n" + json.dumps(INITIALIZED) + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "studio_generate", "arguments": {"prompt": "Şarkı ərzində", "duration": 15}}}, ensure_ascii=False)
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "studio_job_cancel", "arguments": {"job_id": "j-1"}}})
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "unknown_tool", "arguments": {}}})
        + "\n"
        + json.dumps({"jsonrpc": "2.0", "id": 13, "method": "unknown/method"})
        + "\n"
        + "{malformed\n"
    )
    stdout = io.StringIO()
    assert mcp.serve(stdin=stdin, stdout=stdout, runner=fake_runner) == 0
    replies = [json.loads(line) for line in stdout.getvalue().splitlines()][1:]
    assert len(replies) == 5

    assert recorded == [("generate", {"prompt": "Şarkı ərzində", "duration": 15}), ("job.cancel", {"job_id": "j-1"})]
    assert replies[0]["result"]["isError"] is False
    assert json.loads(replies[0]["result"]["content"][0]["text"])["caption"] == "Şarkı ərzində"
    assert replies[1]["result"]["isError"] is True
    assert json.loads(replies[1]["result"]["content"][0]["text"])["code"] == "permission_denied"
    assert replies[2]["error"]["code"] == -32602
    assert replies[3]["error"]["code"] == -32601
    assert replies[4]["error"]["code"] == -32700


def test_tool_requests_require_completed_initialization():
    tool = {"jsonrpc": "2.0", "id": "call", "method": "tools/call", "params": {"name": "studio_status"}}
    recorded = []

    def runner(method, arguments):
        recorded.append((method, arguments))
        return 0, "{}", ""

    replies = _roundtrip(
        [INITIALIZED, tool, INITIALIZE, tool, INITIALIZED, tool, INITIALIZE],
        runner,
    )
    assert [reply["error"]["code"] for reply in replies if "error" in reply] == [-32002, -32002, -32600]
    assert recorded == [("status", {})]


def test_request_envelopes_validate_id_version_and_params():
    ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    replies = _roundtrip(
        [
            {"method": "ping", "id": 2},
            dict(ping, id=True),
            dict(ping, id=None),
            dict(ping, method=None),
            dict(ping, params=None),
            dict(INITIALIZE, params={}),
            dict(ping, id="Türkçe"),
        ],
        runner=lambda *_: (0, "", ""),
    )
    assert [reply["error"]["code"] for reply in replies[:-1]] == [-32600] * 4 + [-32602] * 2
    assert all(reply["id"] is None for reply in replies[:3])
    assert replies[-1] == {"jsonrpc": "2.0", "id": "Türkçe", "result": {}}


def test_stdin_bounds_utf8_frames_and_recovers_to_next_request():
    ping = b'{"jsonrpc":"2.0","id":1,"method":"ping"}'
    padding = mcp.MAX_FRAME_BYTES - len(ping) - 1
    accepted = ping + b" " * padding + b"\n"
    rejected = ping + b" " * (padding * 2) + b"\n"
    malformed_utf8 = b'{"jsonrpc":"2.0","id":"\xff","method":"ping"}\n'
    non_json_number = b'{"jsonrpc":"2.0","id":NaN,"method":"ping"}\n'
    stdout = io.StringIO()
    assert mcp.serve(stdin=io.BytesIO(accepted + rejected + malformed_utf8 + non_json_number + accepted), stdout=stdout) == 0
    replies = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert [reply["error"]["code"] for reply in replies[1:4]] == [-32700] * 3
    assert replies[0] == replies[-1] == {"jsonrpc": "2.0", "id": 1, "result": {}}


def test_tools_validate_schema_before_starting_cli():
    invalid_calls = [
        ("studio_status", {"offset": 0}),
        ("studio_status", None),
        ("studio_models_info", {}),
        ("studio_models_info", {"model_id": ""}),
        ("studio_queue_list", {"offset": True}),
        ("studio_library_list", {"offset": -1}),
        ("studio_library_list", {"query": "x" * 129}),
        ("studio_generate", {"prompt": "music", "duration": 15.5}),
        ("studio_generate", {"prompt": "music", "duration": 601}),
        ("studio_generate", {"prompt": "music", "duration": 15, "instrumental": 1}),
        ("studio_generate", {"prompt": "music", "duration": 15, "seed": 2**31}),
    ]
    calls = [
        {"jsonrpc": "2.0", "id": index, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
        for index, (name, arguments) in enumerate(invalid_calls, 2)
    ]

    def unexpected_cli(*args):
        raise AssertionError(f"Invalid tool calls must not invoke the CLI: {args}")

    replies = _roundtrip([INITIALIZE, INITIALIZED, *calls], unexpected_cli)
    assert [reply["error"]["code"] for reply in replies[1:]] == [-32602] * len(invalid_calls)


def test_stdio_subprocess_with_fake_cli(tmp_path):
    # invoke_cli's first argument names this Python script. Use a real executable
    # on every platform so the fixture exercises the same shell-free process path.
    fake_py = tmp_path / "call"
    fake_py.write_text(
        "import json, sys\n"
        "method, raw = sys.argv[1], sys.argv[2]\n"
        "args = json.loads(raw)\n"
        "print(json.dumps({'version': 1, 'id': '1', 'result': {'method': method, 'args': args}}))\n",
        encoding="utf-8",
    )
    env = dict(os.environ, RESONANCE_CLI=sys.executable, PYTHONIOENCODING="latin-1", PYTHONUTF8="0")
    env.pop("RESONANCE_SMOKE_SESSION_DIR", None)
    payload = "".join(
        json.dumps(m, ensure_ascii=False) + "\n"
        for m in (
            INITIALIZE,
            INITIALIZED,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "studio_status", "arguments": {}}},
        )
    ).encode("utf-8")
    run = subprocess.run([sys.executable, str(BRIDGE)], input=payload, capture_output=True, env=env, cwd=tmp_path, timeout=20)
    assert run.returncode == 0, run.stderr.decode("utf-8", "replace")
    out = run.stdout.decode("utf-8")
    assert "\r" not in out
    replies = [json.loads(line) for line in out.splitlines()]
    assert len(replies) == 2
    inner = json.loads(replies[1]["result"]["content"][0]["text"])
    assert inner == {"method": "status", "args": {}}


def test_cli_timeout_returns_tool_error_and_session_stays_live(tmp_path, monkeypatch):
    (tmp_path / "call").write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("RESONANCE_CLI", sys.executable)
    monkeypatch.delenv("RESONANCE_SMOKE_SESSION_DIR", raising=False)
    replies = _roundtrip(
        [
            INITIALIZE,
            INITIALIZED,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "studio_status"}},
            {"jsonrpc": "2.0", "id": 3, "method": "ping"},
        ],
        runner=lambda method, arguments: mcp.invoke_cli(method, arguments, timeout=0.2),
    )
    assert replies[1]["result"] == {
        "isError": True,
        "content": [{"type": "text", "text": "resonance-cli timed out"}],
    }
    assert replies[2] == {"jsonrpc": "2.0", "id": 3, "result": {}}


def test_windows_cli_requires_executable_and_fits_command_line(monkeypatch):
    monkeypatch.setattr(mcp, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.delenv("RESONANCE_SMOKE_SESSION_DIR", raising=False)
    monkeypatch.setenv("RESONANCE_CLI", "resonance-cli.cmd")
    with pytest.raises(OSError, match="must select a native .exe"):
        mcp.invoke_cli("status", {})
    monkeypatch.setenv("RESONANCE_CLI", "resonance-cli.exe")
    with pytest.raises(OSError, match="Windows command-line limit"):
        mcp.invoke_cli("generate", {"prompt": "🎵" * 17_000, "duration": 15})
