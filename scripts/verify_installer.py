"""Opt-in native IFW acceptance suite; no production feed or existing install is touched.

Run on the target OS, preferably a disposable clean account or VM.
Reports are written under gpu-validation, with no models or installer binaries.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import shutil
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
STUDIO = "xyz.younglion.resonancestudio.studio"
RUNTIME = "xyz.younglion.resonancestudio.runtime"
MCP = "xyz.younglion.resonancestudio.mcp"
FLAGS = ["--accept-licenses", "--default-answer", "--confirm-command"]


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_local_repo(root):
    root = root.resolve()
    manifest = json.loads((root / "repository-manifest.json").read_text(encoding="utf-8"))
    if manifest.get("platform") != sys.platform or manifest.get("arch", "").lower() != platform.machine().lower():
        raise ValueError("Local update repository platform or architecture mismatch")
    entries = manifest.get("files", {})
    actual = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise ValueError("Symlink in update repository")
        if path.is_file() and path.name != "repository-manifest.json":
            actual.add(path.relative_to(root).as_posix())
    if actual != set(entries) or "Updates.xml" not in actual:
        raise ValueError("Update repository inventory mismatch")
    for name in actual:
        p = root / name
        item = entries[name]
        if p.stat().st_size != item["size_bytes"] or sha256_file(p) != item["sha256"]:
            raise ValueError("Update repository checksum mismatch: " + name)
    return manifest


def bundle_executable(path):
    if path.is_file():
        return path
    bundle = path / "Contents"
    import plistlib
    with (bundle / "Info.plist").open("rb") as stream:
        name = plistlib.load(stream)["CFBundleExecutable"]
    if Path(name).name != name:
        raise ValueError("Invalid bundle executable name")
    return bundle / "MacOS" / name


def installed_paths(prefix):
    if sys.platform == "darwin":
        return (prefix / "resonance-studio.app/Contents/MacOS",
                prefix / "resonance-studio.app/Contents/Resources",
                bundle_executable(prefix / "ResonanceMaintenanceTool.app"))
    suffix = ".exe" if os.name == "nt" else ""
    return prefix / "bin", prefix / "share/resonance-studio", prefix / ("ResonanceMaintenanceTool"+suffix)


def installed_versions(prefix):
    xml = prefix / "components.xml"
    if not xml.is_file():
        raise RuntimeError("Maintenance component database missing")
    root = ET.parse(xml).getroot()
    return {e.findtext("Name"): e.findtext("Version") for e in root.findall(".//Package")}


def check_studio(native, env, log, timeout):
    """Probe the installed GUI event loop through its read-only session."""
    suffix = ".exe" if os.name == "nt" else ""
    cli = [str(native / ("resonance-cli" + suffix)), "status"]
    studio = [str(native / ("resonance-studio" + suffix)), "--automation"]
    # Keep Unix socket names short, including on macOS. Never reuse a live session.
    with tempfile.TemporaryDirectory(prefix="rs-", dir=None if os.name == "nt" else "/tmp") as temp, log.open("wb") as stream:
        isolated = dict(env, TMPDIR=temp, TMP=temp, TEMP=temp)
        def status():
            return subprocess.run(cli, env=isolated, stdout=subprocess.PIPE, stderr=stream, timeout=12)
        if status().returncode != 3:
            raise RuntimeError("Expected an unused local Studio endpoint")
        process = subprocess.Popen(studio, env=isolated, stdout=stream, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + min(timeout, 60)
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"Studio exited during startup ({process.returncode})")
                reply = status()
                if reply.returncode == 3:
                    time.sleep(0.25)
                    continue
                reply.check_returncode()
                state = json.loads(reply.stdout)["result"]
                if (state.get("pending") != 0 or state.get("active_job_id") != "" or
                        state.get("worker_running") is not False or process.poll() is not None):
                    raise RuntimeError("Unexpected installed Studio session state")
                return
            raise TimeoutError("Installed Studio did not answer the CLI status request")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installer", required=True, type=Path)
    parser.add_argument("--local-repo", type=Path, help="Verified local development IFW repository")
    parser.add_argument("--upgrade-cli-sha256", help="Expected digest of the private replacement CLI")
    parser.add_argument("--upgrade-version", help="Expected component version after actual local update")
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--report-output", type=Path, help="Write a separate artifact-bound qualification report")
    parser.add_argument("--bootstrap-python", action="store_true", help="Exercise actual managed CPython download; no inference dependencies")
    args = parser.parse_args()
    installer = args.installer.resolve()
    if not installer.is_file() or args.timeout < 1:
        parser.error("Existing installer and positive timeout required")
    if bool(args.upgrade_version) != bool(args.upgrade_cli_sha256):
        parser.error("--upgrade-version and --upgrade-cli-sha256 must be supplied together")
    if args.upgrade_version and not args.local_repo:
        parser.error("--upgrade-version requires --local-repo")
    repo = args.local_repo.resolve() if args.local_repo else None
    if repo:
        verify_local_repo(repo)
    sidecar = installer.with_name(installer.name + ".manifest.json")
    manifest = json.loads(sidecar.read_text(encoding="utf-8"))
    if manifest.get("flavor") != "setup" or manifest.get("backend_mode") != "compiled":
        parser.error("Only compiled lightweight setup is accepted")
    if manifest.get("filename") != installer.name or manifest.get("size_bytes") != installer.stat().st_size or manifest.get("sha256") != sha256_file(installer):
        parser.error("Installer sidecar does not match selected artifact")
    if manifest.get("platform") != sys.platform or manifest.get("arch", "").lower() != platform.machine().lower():
        parser.error("Installer target does not match host")
    if installer.stat().st_size > 200 * 1048576:
        parser.error("Installer exceeds setup size budget")
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    suite = ROOT / "gpu-validation" / ("installer-" + stamp)
    suite.mkdir(parents=True)
    prefix = suite / "Resonance Studio ə"
    user = suite / "user-data"
    user.mkdir()
    sentinels = [user / name for name in ("checkpoint-fixture", "audio-fixture", "settings-fixture")]
    for p in sentinels:
        p.write_bytes(b"must survive")
    report = {"schema": 1, "installer": installer.name, "commit": manifest.get("commit"),
              "platform": sys.platform, "arch": platform.machine(),
              "size_bytes": installer.stat().st_size, "sha256": manifest["sha256"], "cases": [],
              "upgrade_kind": "distinct-cli-payload" if args.upgrade_version else None}
    env = dict(os.environ, HOME=str(user), USERPROFILE=str(user), XDG_CONFIG_HOME=str(user / "config"),
               XDG_DATA_HOME=str(user / "data"), XDG_CACHE_HOME=str(user / "cache"),
               QT_QPA_PLATFORM={"darwin":"cocoa","win32":"windows"}.get(sys.platform,"offscreen"), PYTHONDONTWRITEBYTECODE="1")
    for name in ("QT_PLUGIN_PATH","QT_QPA_PLATFORM_PLUGIN_PATH","LD_LIBRARY_PATH","DYLD_LIBRARY_PATH",
                 "PYTHONHOME","PYTHONPATH","VIRTUAL_ENV","CONDA_PREFIX","RESONANCE_WORKER_DIR"):
        env.pop(name, None)
    def save():
        (suite / "installer-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    def case(name, fn):
        try:
            fn()
            report["cases"].append({"name":name,"status":"PASS"})
        except Exception as exc:
            report["cases"].append({"name":name,"status":"FAIL","reason":str(exc)})
            save()
            raise
        save()
    def run(name, cmd, *, environment=None):
        log_path = suite / (name + ".log")
        try:
            with log_path.open("wb") as stream:
                subprocess.run([str(x) for x in cmd], env=environment or env, stdout=stream,
                               stderr=subprocess.STDOUT, timeout=args.timeout, check=True)
        except (subprocess.SubprocessError, OSError):
            with log_path.open("rb") as stream:
                stream.seek(max(0, log_path.stat().st_size - 4096))
                tail = stream.read().decode("utf-8", errors="replace")
            print(f"Installer command failed ({name}). Last log output:", file=sys.stderr, flush=True)
            for line in tail.splitlines():
                print("  " + line, file=sys.stderr, flush=True)
            raise
    # Cache path stays ASCII even when installation root contains Unicode.
    with tempfile.TemporaryDirectory(prefix="rs-ifw-cache-") as cache:
        common = FLAGS + ["--cp", cache]
        mounted = None
        try:
            executable = installer
            if sys.platform == "darwin":
                mounted = suite / "mounted"
                mounted.mkdir()
                subprocess.run(["hdiutil","attach",str(installer),"-readonly","-nobrowse",
                                "-mountpoint",str(mounted)],check=True,timeout=120)
                bundles = list(mounted.glob("*.app"))
                if len(bundles) != 1:
                    raise RuntimeError("Expected one installer application bundle")
                executable = bundle_executable(bundles[0])
            case("install", lambda: run("install",[executable,*common,"--root",prefix,"install",STUDIO,RUNTIME,MCP]))
            native,data,maintenance = installed_paths(prefix)
            suffix = ".exe" if os.name == "nt" else ""
            entries = [user / "data/applications" / (name + ".desktop") for name in
                       ("xyz.younglion.ResonanceStudio", "ResonanceMaintenanceTool")]
            def check_launchers():
                for entry, binary in zip(entries, [native / "resonance-studio", maintenance]):
                    text = entry.read_text(encoding="utf-8")
                    assert f'Exec="{binary}"' in text and "Terminal=false" in text
                    icon = next(line[5:] for line in text.splitlines() if line.startswith("Icon="))
                    assert (user / "data/icons/hicolor/scalable/apps" / (icon + ".svg")).is_file()
                    if shutil.which("desktop-file-validate"):
                        run(entry.stem, ["desktop-file-validate", entry])
            if sys.platform.startswith("linux"):
                case("xdg-launchers", check_launchers)
            def check_payload():
                assert not (data / "runtime/python").exists(), "Bundled Python in thin setup"
                if os.name == "nt":
                    assert (native/"resonance-setup-supervisor.exe").is_file()
                assert (data / "compiled-backend.json").is_file()
                assert (data / "runtime/ace-source/acestep").is_dir()
                bootstrap = data / "runtime/bootstrap"
                info = json.loads((bootstrap / "bootstrap.json").read_text(encoding="utf-8"))
                uv = bootstrap / ("uv"+suffix)
                assert sha256_file(uv) == info["executable_sha256"]
                run("bootstrap-version",[uv,"--version"])
                expected = {"__init__.py","local_worker.py","model_download.py","runtime_setup.py"}
                assert {p.name for p in (data/"backends/ace_step").glob("*.py")} == expected
            case("payload", check_payload)
            if args.bootstrap_python:
                def bootstrap_python():
                    uv = data / "runtime/bootstrap" / ("uv"+suffix)
                    managed = user / "runtime/interpreters"
                    boot_env = {k:v for k,v in env.items() if not k.startswith("UV_")}
                    boot_env.update(UV_PYTHON_INSTALL_DIR=str(managed),
                                    UV_CACHE_DIR=str(user/"runtime/uv-cache"), UV_NO_CONFIG="1")
                    run("bootstrap-python",[uv,"python","install","--no-bin","3.12"],environment=boot_env)
                    result = subprocess.check_output([str(uv),"python","find","--managed-python","3.12"],
                                    env=boot_env, text=True, timeout=60).strip()
                    interpreter = Path(result).resolve(strict=True)
                    assert interpreter.is_relative_to(managed.resolve()), "External interpreter selected"
                    worker = data/"backends/ace_step/local_worker.py"
                    check = subprocess.run([str(interpreter),"-E","-s","-B","-u",str(worker)],
                               input=b'{"op":"shutdown"}\n',env=boot_env,capture_output=True,
                               timeout=60,check=True)
                    assert json.loads(check.stdout.splitlines()[0]) == {"event":"ready","protocol_version":1}
                    run("bootstrap-venv",[interpreter,"-E","-s","-B","-m","venv",user/"runtime/test-venv"],environment=boot_env)
                    report["managed_python"] = subprocess.check_output([str(interpreter),"--version"],
                                        env=boot_env,text=True,timeout=15).strip()
                case("bootstrap-python",bootstrap_python)
            else:
                report["cases"].append({"name":"bootstrap-python","status":"NOT TESTED","reason":"Network test not requested"})
            case("cli",lambda:run("cli",[native/("resonance-cli"+suffix),"--help"]))
            case("studio", lambda: check_studio(native, env, suite / "studio.log", args.timeout))
            report["studio_probe"] = "installed-gui-cli-status"
            def remove():
                run("remove-mcp",[maintenance,*common,"remove",MCP])
                assert not (data/"mcp/resonance_mcp.py").exists()
            case("remove-mcp",remove)
            if repo:
                repo_flags = common + ["--ar",repo.as_uri()]
                case("check-updates",lambda:run("check-updates",[maintenance,*repo_flags,"check-updates"]))
                def reinstall():
                    run("reinstall-mcp",[maintenance,*repo_flags,"install",MCP])
                    assert (data/"mcp/resonance_mcp.py").is_file()
                case("reinstall-mcp",reinstall)
                if args.upgrade_version:
                    def upgrade():
                        cli = native / ("resonance-cli" + suffix)
                        before = sha256_file(cli)
                        if before == args.upgrade_cli_sha256:
                            raise RuntimeError("CLI already matches the update")
                        previous = installed_versions(prefix)
                        assert previous.get(STUDIO) != args.upgrade_version, "Not a genuine version change"
                        run("update",[maintenance,*repo_flags,"update"])
                        after = installed_versions(prefix)
                        assert after.get(STUDIO) == args.upgrade_version
                        digest = sha256_file(cli)
                        if digest != args.upgrade_cli_sha256:
                            raise RuntimeError("Installed CLI does not match the update payload")
                        run("updated-cli", [cli, "--help"])
                        run("updated-version", [cli, "--version"])
                        output = (suite / "updated-version.log").read_bytes().split()
                        if not output or output[-1] != args.upgrade_version.encode("ascii"):
                            raise RuntimeError("Unexpected CLI version after update")
                        check_studio(native, env, suite / "updated-studio.log", args.timeout)
                        report["cli_sha256_before"] = before
                        report["cli_sha256_after"] = digest
                    case("upgrade",upgrade)
                else:
                    report["cases"].append({"name":"upgrade","status":"NOT TESTED","reason":"No expected upgrade version"})
            else:
                report["cases"].append({"name":"reinstall/update","status":"NOT TESTED","reason":"No local repository supplied"})
            case("purge",lambda:run("purge",[maintenance,*common,"purge"]))
            def preserved():
                if sys.platform.startswith("linux"):
                    assert not any(entry.exists() for entry in entries), "Owned launcher left after purge"
                assert all(p.read_bytes()==b"must survive" for p in sentinels)
                # On Windows IFW can remove its running maintenance executable
                # from a child process after the purge command returns.
                deadline = time.monotonic() + (20 if os.name == "nt" else 0)
                while True:
                    leftovers = sorted(p.relative_to(prefix).as_posix()
                                       for p in prefix.rglob("*") if p.is_file() or p.is_symlink())
                    if not leftovers:
                        break
                    if time.monotonic() >= deadline:
                        raise RuntimeError("Installation left files behind: " + ", ".join(leftovers[:20]))
                    time.sleep(0.25)
                assert not (native/("resonance-studio"+suffix)).exists()
            case("preservation",preserved)
        except Exception as exc:
            report["error"] = str(exc)
            print(f"Installer qualification failed: {exc}", file=sys.stderr, flush=True)
        finally:
            if mounted:
                subprocess.run(["hdiutil","detach",str(mounted)],check=False,timeout=120)
            save()
    archive = suite.with_suffix(".zip")
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as zipped:
        for p in suite.iterdir():
            if p.is_file() and p.suffix in (".json",".log"):
                zipped.write(p,p.name)
    if args.report_output:
        with args.report_output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2)
    print(archive)
    return 1 if report.get("error") or any(c["status"]=="FAIL" for c in report["cases"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
