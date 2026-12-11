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
MAX_FRAME = 64 * 1024
MAX_ARGUMENT_BYTES = 12 * 1024  # bounded native CLI argv, including UTF-8
SERVER_INFO = {"name": "resonance-studio-mcp", "version": "0.1.0"}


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
TOOL_SCHEMAS = {name: schema for name, _, _, schema in TOOLS}


def validate_arguments(name, arguments):
    schema = TOOL_SCHEMAS[name]
    properties = schema["properties"]
    if not set(schema.get("required", ())) <= set(arguments):
        return "Missing required tool argument"
    if not set(arguments) <= set(properties):
        return "Unknown tool argument"
    for key, value in arguments.items():
        rule = properties[key]
        kind = rule["type"]
        if kind == "boolean":
            if type(value) is not bool:
                return f"{key} must be boolean"
        elif kind == "integer":
            if type(value) is not int or not -(2**53-1) <= value <= 2**53-1:
                return f"{key} must be a bounded integer"
            if not rule.get("minimum", -(2**53-1)) <= value <= rule.get("maximum", 2**53-1):
                return f"{key} outside allowed range"
        elif kind == "string":
            if not isinstance(value, str) or "\x00" in value:
                return f"{key} must be a valid string"
            if not rule.get("minLength", 0) <= len(value) <= rule.get("maxLength", MAX_ARGUMENT_BYTES):
                return f"{key} outside allowed length"
    try:
        size = len(json.dumps(arguments, ensure_ascii=False).encode("utf-8"))
    except UnicodeError:
        return "Invalid Unicode argument"
    if size > MAX_ARGUMENT_BYTES:
        return "Tool arguments exceed size limit"
    return None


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


def handle_message(message: object, runner=invoke_cli) -> dict | None:
    if not isinstance(message, dict):
        return _rpc_error(None, -32600, "Invalid Request: expected JSON object")
    req_id = message.get("id")
    is_notification = "id" not in message
    method = message.get("method")
    valid_id = (is_notification or
                (type(req_id) is int and -(2**53-1) <= req_id <= 2**53-1) or
                (isinstance(req_id, str) and len(req_id) <= 128 and "\x00" not in req_id))
    if message.get("jsonrpc") != "2.0" or not valid_id or not isinstance(method, str) or not method:
        return _rpc_error(None, -32600, "Invalid JSON-RPC 2.0 request")

    # Notifications do not receive JSON-RPC responses.
    if is_notification:
        return None

    params = message.get("params")
    if params is None:
        params = {}
    elif not isinstance(params, dict):
        return _rpc_error(req_id, -32602, "Invalid params: expected object")

    if method == "initialize":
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
        error = validate_arguments(tool_name, arguments)
        if error:
            return _rpc_error(req_id, -32602, error)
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

    return _rpc_error(req_id, -32601, f"Method not found: {method}")


def serve(stdin=None, stdout=None, runner=invoke_cli) -> int:
    in_stream = stdin if stdin is not None else sys.stdin
    out_stream = stdout if stdout is not None else sys.stdout
    initialized = False
    initialization_requested = False
    while True:
        # Bounded readline, followed by bounded draining of oversized frames.
        raw_line = in_stream.readline(MAX_FRAME + 1)
        if not raw_line:
            break
        oversized = len(raw_line) > MAX_FRAME
        newline = b"\n" if isinstance(raw_line, bytes) else "\n"
        if oversized and not raw_line.endswith(newline):
            while raw_line and not raw_line.endswith(newline):
                raw_line = in_stream.readline(MAX_FRAME + 1)
        try:
            if isinstance(raw_line, bytes):
                raw_line = raw_line.decode("utf-8", errors="strict")
            oversized = oversized or len(raw_line.encode("utf-8")) > MAX_FRAME
        except UnicodeError:
            oversized = True
            raw_line = ""
        line = raw_line.strip()
        if oversized:
            reply = _rpc_error(None, -32600, "Request exceeds 64 KiB frame limit")
        elif not line:
            continue
        else:
            try:
                message = json.loads(line, parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Non-finite JSON number")))
            except (ValueError, RecursionError):
                reply = _rpc_error(None, -32700, "Parse error")
            else:
                method = message.get("method") if isinstance(message, dict) else None
                if method in ("tools/list", "tools/call") and not initialized:
                    reply = _rpc_error(message.get("id"), -32002, "Server not initialized") if "id" in message else None
                else:
                    reply = handle_message(message, runner=runner)
                    if method == "initialize" and reply and "result" in reply:
                        initialization_requested = True
                    if (method == "notifications/initialized" and initialization_requested
                            and "id" not in message and message.get("jsonrpc") == "2.0"):
                        initialized = True
        if reply is not None:
            # ASCII JSON escapes preserve Unicode semantics and cannot emit
            # lone surrogate code points to a strict UTF-8 stdout.
            out_stream.write(json.dumps(reply, ensure_ascii=True) + "\n")
            out_stream.flush()
    return 0


def main() -> int:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    return serve(stdin=getattr(sys.stdin, "buffer", sys.stdin))


if __name__ == "__main__":
    raise SystemExit(main())
