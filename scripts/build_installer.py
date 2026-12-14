"""Build and verify a native IFW installer (thin by default). Run on the target OS.

Requires Qt >= 6.7, Qt IFW, a C++23 toolchain, an existing ACE-Step Git checkout; a portable Python prefix only for --offline. No upload or tag.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def run(*command, **kwargs):
    command = [str(c) for c in command]
    # Redirected Windows consoles may use cp1252. Log safely without altering argv.
    line = "> " + subprocess.list2cmdline(command)
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    print(line.encode(encoding, errors="backslashreplace").decode(encoding), flush=True)
    return subprocess.run(command, check=True, **kwargs)


def qualification_qpa(system=None):
    # Exercise the shipped native desktop plugin on desktop CI runners.
    # Linux runners are headless, so their staged payload needs offscreen.
    system = system or sys.platform
    return {"darwin": "cocoa", "win32": "windows"}.get(system, "offscreen")


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_commit(repo_root):
    result = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=False,
    )
    value = result.stdout.strip()
    return value if result.returncode == 0 and re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", value) else "unknown"


def project_version(repo_root):
    cmake = (Path(repo_root) / "CMakeLists.txt").read_text(encoding="utf-8")
    match = re.search(r"project\(\s*YoungLionResonanceStudio\s+VERSION\s+([0-9]+\.[0-9]+\.[0-9]+)", cmake)
    if not match:
        raise ValueError("Cannot determine CMake project version")
    return match.group(1)


def installer_filename(version, flavor, system=None, machine=None):
    system = system or sys.platform
    machine = (machine or platform.machine()).lower()
    if machine in ("amd64", "x86_64"):
        arch = "x86_64"
    elif machine in ("arm64", "aarch64"):
        arch = "arm64"
    else:
        raise ValueError(f"Unsupported installer architecture: {machine}")
    if system == "win32":
        platform_name, suffix = "Windows", ".exe"
        arch = "AMD64" if arch == "x86_64" else "ARM64"
    elif system == "darwin":
        platform_name, suffix = "Darwin", ".dmg"
    elif system.startswith("linux"):
        platform_name, suffix = "Linux", ".run"
    else:
        raise ValueError(f"Unsupported installer platform: {system}")
    return f"YoungLion-Resonance-Studio-{version}-{platform_name}-{arch}-{flavor}{suffix}"


def staged_size_inventory(stage):
    """Measure installed bytes by top-level category, not compressed estimates."""
    totals = {}
    for entry in stage.rglob("*"):
        if not entry.is_file() or entry.is_symlink():
            continue
        parts = entry.relative_to(stage).parts
        category = "/".join(parts[:min(3, len(parts)-1)]) or "."
        totals[category] = totals.get(category, 0) + entry.stat().st_size
    return {"total_bytes": sum(totals.values()), "categories": dict(sorted(totals.items()))}


def write_installer_metadata(package, *, version, commit, ace_revision, flavor, backend_mode, compiled_info,
                             bootstrap_info=None, installed_size=None):
    package = Path(package)
    digest = sha256_file(package)
    (package.parent / (package.name + ".sha256")).write_text(f"{digest}  {package.name}\n", encoding="utf-8")
    manifest = {
        "product": "YoungLion Resonance Studio",
        "version": version,
        "commit": commit,
        "ace_revision": ace_revision,
        "flavor": flavor,
        "backend_mode": backend_mode,
        "platform": sys.platform,
        "arch": platform.machine(),
        "filename": package.name,
        "size_bytes": package.stat().st_size,
        "sha256": digest,
        "compiled_backend": compiled_info,
        "qualification": "development-unsigned",
        "bootstrap": bootstrap_info,
        "installed_size": installed_size,
    }
    manifest_path = package.parent / (package.name + ".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest_path


def find_ifw_packages_dir(*roots):
    for root in roots:
        cpack_dir = Path(root) / "_CPack_Packages"
        if not cpack_dir.is_dir():
            continue
        for candidate in cpack_dir.rglob("packages"):
            if candidate.is_dir() and (candidate / "xyz.younglion.resonancestudio.studio").is_dir():
                return candidate
    return None


def generate_update_repo(ifw_root, packages_dir, repo_dir, *, version, commit):
    repogen_name = "repogen.exe" if os.name == "nt" else "repogen"
    repogen = Path(ifw_root) / "bin" / repogen_name
    if not repogen.is_file():
        raise RuntimeError(f"Qt IFW repogen not found: {repogen}")
    repo_dir = Path(repo_dir).absolute()
    if repo_dir.exists() or repo_dir.is_symlink():
        raise FileExistsError("Choose a new update repository directory; existing feed is never overwritten")
    repo_dir.parent.mkdir(parents=True, exist_ok=True)
    # Stage beside the destination so publication is a same-filesystem rename.
    with tempfile.TemporaryDirectory(prefix=".resonance-ifw-", dir=repo_dir.parent) as tmp:
        staged = Path(tmp) / "repository"
        run(repogen, "-p", packages_dir, staged)
        if not (staged / "Updates.xml").is_file():
            raise RuntimeError("repogen did not generate Updates.xml")
        files = {}
        for entry in sorted(staged.rglob("*")):
            if entry.is_symlink():
                raise RuntimeError("Unexpected symlink in IFW repository")
            if not entry.is_file():
                continue
            rel = entry.relative_to(staged).as_posix()
            files[rel] = {"size_bytes": entry.stat().st_size, "sha256": sha256_file(entry)}
        manifest = {
            "product": "YoungLion Resonance Studio",
            "version": version,
            "commit": commit,
            "qualification": "development-unsigned",
            "platform": sys.platform,
            "arch": platform.machine(),
            "files": files,
        }
        (staged / "repository-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        if repo_dir.exists() or repo_dir.is_symlink():
            raise FileExistsError("Repository destination appeared during generation")
        staged.rename(repo_dir)
    return repo_dir


def prepare_qualification_packages(packages, target, version):
    """Copy IFW components for the private upgrade fixture. Never publish this feed."""
    major, minor, patch = map(int, version.split("."))
    newer = f"{major}.{minor}.{patch+1}"
    shutil.copytree(packages, target)
    required = {"xyz.younglion.resonancestudio." + name for name in ("studio","runtime","mcp")}
    updated = set()
    for xml in target.glob("*/meta/package.xml"):
        tree = ET.parse(xml)
        node = tree.getroot().find("Version")
        if node is None or node.text != version:
            raise RuntimeError("Unexpected qualification package version: " + str(xml))
        node.text = newer
        tree.write(xml, encoding="utf-8", xml_declaration=True)
        updated.add(xml.parent.parent.name)
    if not required <= updated:
        raise RuntimeError("Missing qualification components: " + str(required - updated))
    return newer


def stage_upgrade_cli(packages, replacement):
    studio = packages / "xyz.younglion.resonancestudio.studio" / "data"
    name = "resonance-cli.exe" if os.name == "nt" else "resonance-cli"
    matches = list(studio.rglob(name))
    if len(matches) != 1 or matches[0].is_symlink() or not matches[0].is_file():
        raise RuntimeError("Expected one native CLI in the private Studio component")
    target = matches[0]
    digest = sha256_file(replacement)
    if sha256_file(target) == digest:
        raise RuntimeError("Upgrade must replace the CLI payload")
    shutil.copy2(replacement, target)
    return digest


def verify_notices(data, seed, bootstrap):
    notices = {"LICENSE": ROOT / "LICENSE", "runtime/ace-source/LICENSE": seed / "LICENSE"}
    if bootstrap is not None:
        licenses = list((bootstrap / "licenses").glob("*"))
        if not licenses:
            raise RuntimeError("Missing uv license notices")
        for source in licenses:
            notices["runtime/bootstrap/licenses/" + source.name] = source
    for name, source in notices.items():
        target = data / name
        if (not source.is_file() or not source.stat().st_size or not target.is_file()
                or target.read_bytes() != source.read_bytes()):
            raise RuntimeError(f"Missing or changed license notice: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python-prefix", type=Path, help="Portable runtime for explicit --offline builds")
    parser.add_argument("--offline", action="store_true", help="Include Python and all inference dependencies")
    parser.add_argument("--source-backend", action="store_true", help="Developer-only source installer; not for normal distribution")
    parser.add_argument("--max-setup-mib", type=int, default=200, help="Reject a thin installer above this size")
    parser.add_argument("--ace-repo", required=True, type=Path)
    parser.add_argument("--ace-revision", default="f36ff660abc7b03aba2d88524f42638e2826793b")
    parser.add_argument("--ifw-root", required=True, type=Path)
    parser.add_argument("--build-dir", type=Path, default=Path("build-installer"))
    parser.add_argument("--update-repo", type=Path, help="Optional Qt IFW update repository output directory")
    parser.add_argument("--parallel", type=int, default=2)
    parser.add_argument("--qualify", action="store_true",
                        help="Run installed setup/maintenance acceptance on a disposable native test account")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", args.ace_revision):
        parser.error("--ace-revision must be an immutable full commit hash")
    if args.parallel < 1:
        parser.error("--parallel must be positive")
    if args.qualify and (args.offline or args.source_backend):
        parser.error("Qualification requires the compiled lightweight setup")
    if args.offline != bool(args.python_prefix):
        parser.error("--offline and --python-prefix must be supplied together")
    if args.max_setup_mib < 1:
        parser.error("--max-setup-mib must be positive")
    prefix = args.python_prefix.expanduser().resolve() if args.python_prefix else None
    repo = args.ace_repo.expanduser().resolve()
    ifw = args.ifw_root.expanduser().resolve()
    build = args.build_dir.expanduser().resolve()
    python_rel = Path("python.exe") if os.name == "nt" else Path("bin/python3")
    if prefix is not None and (not (prefix / python_rel).is_file() or (prefix / "pyvenv.cfg").exists()):
        parser.error("A relocatable native Python prefix is required, not a venv")
    executable = "binarycreator.exe" if os.name == "nt" else "binarycreator"
    if not (ifw / "bin" / executable).is_file():
        parser.error("Qt Installer Framework binarycreator not found")
    build.mkdir(parents=True, exist_ok=True)
    # git archive excludes local secrets, models, .git and untracked files.
    # The exact ACE source snapshot remains reproducible.
    with tempfile.TemporaryDirectory(prefix="resonance installer ", dir=build) as tmp:
        temporary = Path(tmp)
        archive = temporary / "ace.zip"
        run("git", "-C", repo, "archive", "--format=zip", "-o", archive, args.ace_revision)
        seed = temporary / "ace-source"
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(seed)
        (seed / ".resonance-ace-revision").write_text(args.ace_revision + "\n", encoding="utf-8")
        bootstrap = temporary / "bootstrap"
        if not args.offline:
            run(sys.executable, ROOT / "scripts/prepare_bootstrap.py", "--output", bootstrap)
        compiled = temporary / "compiled-backend"
        if not args.source_backend:
            run(sys.executable, ROOT / "scripts/compile_backend.py", "--output", compiled,
                "--parallel", args.parallel)
        run("cmake", "-S", ROOT, "-B", build, "-DCMAKE_BUILD_TYPE=Release",
            "-DBUILD_TESTING=ON", "-DRESONANCE_INSTALLER=ON",
            f"-DRESONANCE_OFFLINE_RUNTIME={'ON' if args.offline else 'OFF'}",
            f"-DRESONANCE_BOOTSTRAP_DIR={bootstrap if not args.offline else ''}",
            f"-DRESONANCE_SOURCE_BACKEND={'ON' if args.source_backend else 'OFF'}",
            f"-DRESONANCE_COMPILED_BACKEND={compiled if not args.source_backend else ''}",
            f"-DRESONANCE_PYTHON_PREFIX={prefix or ''}", f"-DRESONANCE_ACE_SOURCE={seed}",
            f"-DCPACK_IFW_ROOT={ifw}")
        run("cmake", "--build", build, "--config", "Release", "--parallel", args.parallel)
        run("ctest", "--test-dir", build, "-C", "Release", "--output-on-failure")
        # Run the Windows Qt deploy tool before moving the payload to the Unicode test path.
        stage = temporary / "staged kurulum ə"
        deploy_stage = temporary / "staged-runtime" if os.name == "nt" else stage
        run("cmake", "--install", build, "--config", "Release", "--prefix", deploy_stage)
        if deploy_stage != stage:
            deploy_stage.rename(stage)
            required_qt = ("Core", "Gui", "Multimedia", "Network", "Widgets")
            missing = [f"Qt6{module}.dll" for module in required_qt
                       if not (stage / "bin" / f"Qt6{module}.dll").is_file()]
            if missing:
                raise RuntimeError("Windows staged Qt libraries missing: " + ", ".join(missing))
        data = (stage / "resonance-studio.app/Contents/Resources" if sys.platform == "darwin"
                else stage / "share/resonance-studio")
        if not args.source_backend:
            # Verify the installed payload, not the build source tree.
            run(sys.executable, ROOT / "scripts/compile_backend.py", "--output", data, "--verify-only")
            expected = {"__init__.py", "local_worker.py", "runtime_setup.py", "model_download.py"}
            if {p.name for p in (data / "backends/ace_step").glob("*.py")} != expected:
                raise RuntimeError("Unexpected first-party Python source in staged installation")
            if {p.name for p in (data / "mcp").glob("*.py")} != {"__init__.py", "resonance_mcp.py"}:
                raise RuntimeError("Unexpected MCP Python source in staged installation")
            if sys.platform == "darwin" and (stage / "resonance-studio.app/Contents/MacOS/backends").exists():
                raise RuntimeError("Unexpected developer backend in macOS bundle")
        installed_prefix = data / "runtime/python"
        if args.offline:
            run(installed_prefix / python_rel, "-E", "-s", data / "runtime/check_runtime.py",
                "--expected-prefix", installed_prefix, "--ace-source", data / "runtime/ace-source",
                "--worker", data / "backends/ace_step/local_worker.py")
        elif installed_prefix.exists():
            raise RuntimeError("Thin installer unexpectedly contains Python")
        if not args.offline:
            native_uv = data / "runtime/bootstrap" / ("uv.exe" if os.name == "nt" else "uv")
            info = json.loads((native_uv.parent / "bootstrap.json").read_text(encoding="utf-8"))
            if sha256_file(native_uv) != info["executable_sha256"]:
                raise RuntimeError("Staged bootstrap digest mismatch")
            run(native_uv, "--version", timeout=15)
        # Exercise the staged native binaries with the packaged Qt deployment.
        native_dir = (stage / "resonance-studio.app/Contents/MacOS" if sys.platform == "darwin" else stage / "bin")
        exe = ".exe" if os.name == "nt" else ""
        environment = dict(os.environ, QT_QPA_PLATFORM=qualification_qpa())
        for name in ("QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH"):
            environment.pop(name, None)
        run(native_dir / ("resonance-cli" + exe), "--help", env=environment, timeout=30)
        if os.name == "nt":
            run(sys.executable, ROOT / "scripts/verify_supervisor.py",
                native_dir / "resonance-setup-supervisor.exe", timeout=60)
        run(native_dir / ("resonance-studio" + exe), "--smoke-test", "--automation-generate",
            "--automation-control", "--automation-results", "--cli-smoke-test",
            native_dir / ("resonance-cli" + exe), env=environment, timeout=60)
        # The installer itself contains no test-only command-line hooks.
        run("cmake", "-S", ROOT, "-B", build, "-DBUILD_TESTING=OFF")
        run("cmake", "--build", build, "--config", "Release", "--parallel", args.parallel)
        # Measure the production build (not the earlier test-enabled stage).
        production_stage = temporary / "production-stage"
        run("cmake", "--install", build, "--config", "Release", "--prefix", production_stage)
        verify_notices(production_stage / data.relative_to(stage), seed, None if args.offline else bootstrap)
        installed_size = staged_size_inventory(production_stage)
        print("Installed payload bytes:", installed_size["total_bytes"])
        flavor = "offline" if args.offline else "setup"
        out = build / "installers" / (flavor + "-source" if args.source_backend else flavor)
        out.mkdir(parents=True, exist_ok=True)
        # Never re-label an installer left behind by an earlier build.
        for old in out.iterdir():
            if old.is_file() and (old.suffix.lower() in (".run", ".exe", ".dmg")
                                  or old.name.endswith((".sha256", ".manifest.json"))):
                old.unlink()
        run("cpack", "--config", build / "CPackConfig.cmake", "-C", "Release", "-G", "IFW", "-B", out)
        packages = [p for p in out.iterdir() if p.is_file() and p.suffix.lower() in (".run",".exe",".dmg")]
        if len(packages) != 1:
            raise RuntimeError("IFW must produce exactly one native installer")
        version = project_version(ROOT)
        commit = git_commit(ROOT)
        if commit == "unknown":
            raise RuntimeError("Cannot bind installer to a source commit")
        canonical = out / installer_filename(version, flavor)
        if packages[0].suffix.lower() != canonical.suffix.lower():
            raise RuntimeError("IFW installer format does not match target platform")
        if packages[0] != canonical:
            packages[0].rename(canonical)
        packages = [canonical]
        compiled_info = (
            json.loads((compiled / "compiled-backend.json").read_text(encoding="utf-8"))
            if not args.source_backend and (compiled / "compiled-backend.json").is_file()
            else None
        )
        backend_mode = "source" if args.source_backend else "compiled"
        for package in packages:
            size = package.stat().st_size
            print(f"{package.name}: {size / 1048576:.2f} MiB")
            if not args.offline and size > args.max_setup_mib * 1048576:
                raise RuntimeError("Thin installer exceeds size budget")
            write_installer_metadata(
                package,
                version=version,
                commit=commit,
                ace_revision=args.ace_revision,
                flavor=flavor,
                backend_mode=backend_mode,
                compiled_info=compiled_info,
                bootstrap_info=(json.loads((bootstrap / "bootstrap.json").read_text(encoding="utf-8"))
                                if not args.offline else None),
                installed_size=installed_size,
            )
        if args.qualify:
            pkg_dir = find_ifw_packages_dir(out, build)
            if pkg_dir is None:
                raise RuntimeError("IFW package directory missing for acceptance")
            test_packages = temporary / "qualification-packages"
            upgrade_version = prepare_qualification_packages(pkg_dir, test_packages, version)
            run("cmake", "--build", build, "--config", "Release", "--target", "qualification-cli")
            replacement = Path((build / "qualification-cli-Release.txt").read_text(encoding="utf-8"))
            upgrade_digest = stage_upgrade_cli(test_packages, replacement)
            test_repo = generate_update_repo(ifw, test_packages, temporary / "qualification-feed",
                                             version=upgrade_version, commit=commit)
            run(sys.executable, ROOT / "scripts/verify_installer.py", "--installer", canonical,
                "--local-repo", test_repo, "--upgrade-version", upgrade_version,
                "--upgrade-cli-sha256", upgrade_digest, "--bootstrap-python",
                "--report-output", canonical.with_name(canonical.name + ".qualification.json"))
        if args.update_repo:
            pkg_dir = find_ifw_packages_dir(out, build)
            if pkg_dir is None:
                raise RuntimeError("CPack IFW packages directory not found for update repository generation")
            repo_out = generate_update_repo(
                ifw, pkg_dir, args.update_repo, version=version, commit=commit,
            )
            print("IFW update repository:", repo_out)
        print("Installer output:", out)
        print("Verify installation, repair and uninstall on a clean target machine before distribution.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
