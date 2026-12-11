"""Zero-dependency MCP stdio JSON-RPC 2.0 bridge for YoungLion Resonance Studio.

Forwards an explicit allowlist of typed tools to the native ``resonance-cli``
local session client. Never starts a model, HTTP server, or shell command.
Stdout carries JSON-RPC 2.0 lines only; diagnostics go to stderr.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

PROTOCOL_VERSION = "2025-03-26"
SERVER_INFO = {"name": "resonance-studio-mcp", "version": "0.1.0"}
MAX_FRAME_BYTES = 64 * 1024


def _obj_schema(properties: dict, required: list[str] | None = None) -> dict:
    schema: dict = {
        "type": "object",
        "properties": properties,
        "additionalProperties": False,
    }
    if required:
        schema["required"] = required
    return schema


TOOLS: tuple[tuple[str, str, str, dict], ...] = (
    (
        "studio_status",
        "status",
        "Get Resonance Studio queue counts, active job ID, pause state and worker state.",
        _obj_schema({}),
    ),
    (
        "studio_capabilities",
        "capabilities",
        "List enabled local session methods, protocol version and granted permissions.",
        _obj_schema({}),
    ),
    (
        "studio_hardware",
        "hardware.status",
        "Read the latest cached RAM, swap and optional NVIDIA GPU sample (non-blocking).",
        _obj_schema({}),
    ),
    (
        "studio_models_list",
        "models.list",
        "Discover installed DiT model directories and their default inference parameters.",
        _obj_schema({}),
    ),
    (
        "studio_models_info",
        "models.info",
        "Inspect checkpoint completeness, size, tensor count, dtypes and DiT defaults for one model.",
        _obj_schema(
            {"model_id": {"type": "string", "minLength": 1}},
            required=["model_id"],
        ),
    ),
    (
        "studio_queue_list",
        "queue.list",
        "List session jobs with optional pagination offset.",
        _obj_schema({"offset": {"type": "integer", "minimum": 0}}),
    ),
    (
        "studio_job_status",
        "job.status",
        "Get current status, model and progress for a job ID.",
        _obj_schema(
            {"job_id": {"type": "string", "minLength": 1}},
            required=["job_id"],
        ),
    ),
    (
        "studio_job_result",
        "job.result",
        "Get terminal status and canonical output file paths for a finished job (requires --automation-results).",
        _obj_schema(
            {"job_id": {"type": "string", "minLength": 1}},
            required=["job_id"],
        ),
    ),
    (
        "studio_job_diagnostics",
        "job.diagnostics",
        "Get canonical diagnostics JSON path for a finished job (requires --automation-results).",
        _obj_schema(
            {"job_id": {"type": "string", "minLength": 1}},
            required=["job_id"],
        ),
    ),
    (
        "studio_job_cancel",
        "job.cancel",
        "Cancel a waiting or running job by ID (requires --automation-control).",
        _obj_schema(
            {"job_id": {"type": "string", "minLength": 1}},
            required=["job_id"],
        ),
    ),
    (
        "studio_job_retry",
        "job.retry",
        "Retry a failed or cancelled job as a new queued job (requires --automation-control and --automation-generate).",
        _obj_schema(
            {"job_id": {"type": "string", "minLength": 1}},
            required=["job_id"],
        ),
    ),
    (
        "studio_queue_pause",
        "queue.pause",
        "Pause starting new queued jobs without interrupting active inference (requires --automation-control).",
        _obj_schema({}),
    ),
    (
        "studio_queue_resume",
        "queue.resume",
        "Resume pending queued jobs (requires --automation-control and --automation-generate).",
        _obj_schema({}),
    ),
    (
        "studio_library_list",
        "library.list",
        "List audio library entries with optional query, offset and limit (requires --automation-results).",
        _obj_schema(
            {
                "offset": {"type": "integer", "minimum": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                "query": {"type": "string", "maxLength": 128},
            }
        ),
    ),
    (
        "studio_generate",
        "generate",
        "Submit a new music generation job to the shared Studio queue (requires --automation-generate).",
        _obj_schema(
            {
                "prompt": {"type": "string", "minLength": 1},
                "duration": {"type": "integer", "minimum": 10, "maximum": 600},
                "model": {"type": "string"},
                "instrumental": {"type": "boolean"},
                "lyrics": {"type": "string"},
                "title": {"type": "string"},
                "seed": {"type": "integer"},
                "idempotency_key": {"type": "string", "minLength": 1, "maxLength": 128},
            },
            required=["prompt", "duration"],
        ),
    ),
)

TOOL_MAP: dict[str, str] = {name: method for name, method, _, _ in TOOLS}


def resolve_cli() -> str | None:
    explicit = os.environ.get("RESONANCE_CLI", "").strip()
    if explicit:
        return explicit
    exe = "resonance-cli.exe" if sys.platform.startswith("win") else "resonance-cli"
    here = Path(__file__).resolve().parent
    candidates = [
        here.parent.parent.parent / "bin" / exe,  # <prefix>/share/resonance-studio/mcp -> <prefix>/bin
        here.parent.parent / "MacOS" / exe,  # <bundle>/Contents/Resources/mcp -> <bundle>/Contents/MacOS
        here.parent / "build" / exe,
        here.parent / "build" / "Release" / exe,
        here / exe,
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return shutil.which(exe) or shutil.which("resonance-cli")


def invoke_cli(method: str, arguments: dict) -> tuple[int, str, str]:
    cli = resolve_cli()
    if not cli:
        raise FileNotFoundError(
            "resonance-cli executable not found; set RESONANCE_CLI or add resonance-cli to PATH"
        )
    cmd = [cli]
    smoke_dir = os.environ.get("RESONANCE_SMOKE_SESSION_DIR", "").strip()
    if smoke_dir:
        cmd.extend(["--smoke-session-directory", smoke_dir])
    cmd.extend(["call", method, json.dumps(arguments, ensure_ascii=False)])
    proc = subprocess.run(
        cmd,
        capture_output=True,
        shell=False,
        timeout=30,
    )
    return (
        proc.returncode,
        proc.stdout.decode("utf-8", errors="replace"),
        proc.stderr.decode("utf-8", errors="replace"),
    )


def _rpc_result(req_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_error(req_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


class Session:
    def __init__(self, runner):
        self.runner = runner
        self.initialize_replied = False
        self.ready = False

    def handle_message(self, message: object) -> dict | None:
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return _rpc_error(None, -32600, "Invalid Request: expected a JSON-RPC 2.0 object")
        req_id = message.get("id")
        is_notification = "id" not in message
        method = message.get("method")
        if not is_notification and type(req_id) not in (int, str):
            return _rpc_error(None, -32600, "Invalid Request: id must be a string or integer")
        if not isinstance(method, str) or not method:
            return _rpc_error(req_id, -32600, "Invalid Request: missing method")

        params = message.get("params", {})
        if is_notification:
            if method == "notifications/initialized" and self.initialize_replied and isinstance(params, dict):
                self.ready = True
            return None
        if not isinstance(params, dict):
            return _rpc_error(req_id, -32602, "Invalid params: expected object")

        if method == "initialize":
            if self.initialize_replied:
                return _rpc_error(req_id, -32600, "MCP session has already initialized")
            client_info = params.get("clientInfo")
            if (
                not isinstance(params.get("protocolVersion"), str)
                or not params["protocolVersion"]
                or not isinstance(params.get("capabilities"), dict)
                or not isinstance(client_info, dict)
                or not all(isinstance(client_info.get(key), str) and client_info[key] for key in ("name", "version"))
            ):
                return _rpc_error(req_id, -32602, "Initialize requires protocolVersion, capabilities and clientInfo")
            self.initialize_replied = True
            return _rpc_result(
                req_id,
                {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": SERVER_INFO,
                },
            )
        if method == "ping":
            return _rpc_result(req_id, {})
        if not self.ready:
            return _rpc_error(req_id, -32002, "MCP session is not initialized")
        return _handle_tool_request(req_id, method, params, self.runner)


def _handle_tool_request(req_id, method: str, params: dict, runner) -> dict:
    if method == "tools/list":
        tools_payload = [
            {"name": name, "description": desc, "inputSchema": schema}
            for name, _, desc, schema in TOOLS
        ]
        return _rpc_result(req_id, {"tools": tools_payload})
    if method == "tools/call":
        tool_name = params.get("name")
        if not isinstance(tool_name, str) or tool_name not in TOOL_MAP:
            return _rpc_error(req_id, -32602, f"Unknown tool: {tool_name}")
        arguments = params.get("arguments")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, dict):
            return _rpc_error(req_id, -32602, "Tool arguments must be an object")
        api_method = TOOL_MAP[tool_name]
        try:
            code, stdout, stderr = runner(api_method, arguments)
        except subprocess.TimeoutExpired:
            return _rpc_result(
                req_id,
                {"content": [{"type": "text", "text": "resonance-cli timed out"}], "isError": True},
            )
        except OSError as exc:
            return _rpc_result(
                req_id,
                {"content": [{"type": "text", "text": str(exc)}], "isError": True},
            )

        text = stdout.strip() or stderr.strip() or f"resonance-cli exited with status {code}"
        is_error = code != 0
        if stdout.strip():
            try:
                parsed = json.loads(stdout)
                if isinstance(parsed, dict):
                    if "error" in parsed:
                        is_error = True
                        text = json.dumps(parsed["error"], ensure_ascii=False)
                    elif "result" in parsed:
                        text = json.dumps(parsed["result"], ensure_ascii=False)
            except json.JSONDecodeError:
                pass
        return _rpc_result(
            req_id,
            {"content": [{"type": "text", "text": text}], "isError": is_error},
        )

    return _rpc_error(req_id, -32601, "Method not found")


def _invalid_json_constant(value: str) -> None:
    raise ValueError(f"Invalid JSON constant: {value}")


def serve(stdin=None, stdout=None, runner=invoke_cli) -> int:
    in_stream = stdin if stdin is not None else sys.stdin.buffer
    out_stream = stdout if stdout is not None else sys.stdout
    session = Session(runner)
    while raw_line := in_stream.readline(MAX_FRAME_BYTES + 1):
        newline = b"\n" if isinstance(raw_line, bytes) else "\n"
        if len(raw_line) > MAX_FRAME_BYTES:
            # Discard a rejected frame in bounded chunks before reading another request.
            while raw_line and not raw_line.endswith(newline):
                raw_line = in_stream.readline(MAX_FRAME_BYTES + 1)
            reply = _rpc_error(None, -32700, "MCP frame exceeds 64 KiB")
        else:
            try:
                line = raw_line.decode("utf-8") if isinstance(raw_line, bytes) else raw_line
                if not line.strip():
                    continue
                message = json.loads(line, parse_constant=_invalid_json_constant)
            except (ValueError, RecursionError):
                reply = _rpc_error(None, -32700, "Parse error: invalid UTF-8 JSON frame")
            else:
                reply = session.handle_message(message)
        if reply is not None:
            out_stream.write(json.dumps(reply) + "\n")
            out_stream.flush()
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    return serve()


if __name__ == "__main__":
    raise SystemExit(main())
