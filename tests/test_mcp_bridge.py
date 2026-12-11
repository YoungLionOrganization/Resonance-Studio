"""Contract tests for the zero-dependency MCP stdio JSON-RPC bridge."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys

from mcp import resonance_mcp as mcp

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "mcp" / "resonance_mcp.py"


def _roundtrip(messages, runner):
    stdin = io.StringIO("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in messages))
    stdout = io.StringIO()
    assert mcp.serve(stdin=stdin, stdout=stdout, runner=runner) == 0
    return [json.loads(line) for line in stdout.getvalue().splitlines()]


def test_initialize_ping_and_tools_list():
    replies = _roundtrip(
        [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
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
        '{"jsonrpc":"2.0","id":0,"method":"initialize"}\n'
        + '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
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


def test_stdio_subprocess_with_fake_cli(tmp_path):
    fake_py = tmp_path / "fake_cli.py"
    fake_py.write_text(
        "import json, sys\n"
        "method, raw = sys.argv[2], sys.argv[3]\n"
        "args = json.loads(raw)\n"
        "print(json.dumps({'version': 1, 'id': '1', 'result': {'method': method, 'args': args}}, ensure_ascii=False))\n",
        encoding="utf-8",
    )
    if os.name == "nt":
        wrapper = tmp_path / "fake_cli.cmd"
        wrapper.write_text(f'@echo off\r\n"{sys.executable}" "{fake_py}" %*\r\n', encoding="utf-8")
    else:
        wrapper = tmp_path / "fake_cli.sh"
        wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake_py}" "$@"\n', encoding="utf-8")
        wrapper.chmod(0o755)

    env = dict(os.environ, RESONANCE_CLI=str(wrapper), PYTHONIOENCODING="latin-1", PYTHONUTF8="0")
    payload = "".join(
        json.dumps(m, ensure_ascii=False) + "\n"
        for m in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "studio_status", "arguments": {}}},
        )
    ).encode("utf-8")
    run = subprocess.run([sys.executable, str(BRIDGE)], input=payload, capture_output=True, env=env, timeout=20)
    assert run.returncode == 0, run.stderr.decode("utf-8", "replace")
    out = run.stdout.decode("utf-8")
    assert "\r" not in out
    replies = [json.loads(line) for line in out.splitlines()]
    assert len(replies) == 2
    inner = json.loads(replies[1]["result"]["content"][0]["text"])
    assert inner == {"method": "status", "args": {}}


def test_mcp_rejects_uninitialized_invalid_and_oversized_requests():
    calls = []
    runner = lambda *args: (calls.append(args) or (0, "{}", ""))
    init = '{"jsonrpc":"2.0","id":1,"method":"initialize"}\n'
    notification = '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
    call = '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"studio_status"}}\n'
    oversized = "x" * (mcp.MAX_FRAME * 2) + "\n"
    malformed = '{"jsonrpc":"1.0","id":true,"method":"ping"}\n'
    invalid = '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"studio_generate","arguments":{"prompt":"x","duration":true}}}\n'
    extra = '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"studio_status","arguments":{"unexpected":1}}}\n'
    stdout = io.StringIO()
    mcp.serve(io.StringIO(call + init + notification + oversized + malformed + invalid + extra + call),
              stdout, runner)
    replies = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert replies[0]["error"]["code"] == -32002
    assert replies[2]["error"]["code"] == -32600
    assert replies[3]["error"]["code"] == -32600
    assert replies[4]["error"]["code"] == -32602
    assert replies[5]["error"]["code"] == -32602
    assert calls == [("status", {})]


def test_mcp_rejects_invalid_unicode_and_argument_sizes():
    assert mcp.validate_arguments("studio_generate", {"prompt": "\ud800", "duration": 15})
    assert mcp.validate_arguments("studio_generate", {"prompt": "ə"*10000, "duration": 15})
    assert mcp.validate_arguments("studio_generate", {"prompt": "x", "duration": 601})
    assert mcp.validate_arguments("studio_generate", {"prompt": "x"})
    assert mcp.validate_arguments("studio_generate", {"prompt": "x", "duration": 15}) is None


def test_mcp_binary_stream_rejects_malformed_utf8_and_recovers():
    stdout = io.StringIO()
    stdin = io.BytesIO(b'{"jsonrpc":"2.0","id":1,"method":"\xff"}\n'
                       b'{"jsonrpc":"2.0","id":2,"method":"ping"}\n')
    mcp.serve(stdin, stdout, lambda *_: (0, "{}", ""))
    replies = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert replies[0]["error"]["code"] == -32600
    assert replies[1]["id"] == 2
