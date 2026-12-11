#!/usr/bin/env python3
"""Stage the Control component for Windows FROM A LINUX BUILD HOST: app/desktop/scripts/stage-control-cross.py.

    python app/desktop/scripts/stage-control-cross.py            # stage src-tauri/resources/control for windows-x86_64
    python app/desktop/scripts/stage-control-cross.py --check-layout

Why this exists (this fork): package_terminal.py's rule is "an archive for a target must be built on that target"
because its locked install runs the *bundled* interpreter (the Windows python) - impossible on Linux. The locked
wheels are nevertheless platform-tagged files that pip can install for another platform from this host:
`pip install --platform win_amd64 --only-binary=:all: --require-hashes --target <dir>` verifies the same lock
hashes and lays the same file tree down, without executing a single Windows binary. This script therefore
reproduces package_terminal.py's Windows bundle layout step by step (same PBS interpreter pin, same lock, same
payload, launchers, sitecustomize, pip removal and stdlib pruning) and stages it exactly as stage-control.py
would, so the desktop installer can be assembled on Linux.

The one thing it cannot do is the runtime probe (`strata.py --version` under the Windows python) and
stage-control.py's `--check` run: no Windows interpreter executes here. The layout is checked instead
(--check-layout below), and the BUNDLE.json records "cross_staged": true so a later Windows-side
`stage-control.py --check` can re-verify the component in place.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools" / "packaging"))
import package_terminal as pt  # noqa: E402

TARGET = "windows-x86_64"
OUT = HERE.parent / "src-tauri" / "resources" / "control"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def install_locked_cross(lock: Path, site_packages: Path) -> dict[str, str]:
    """pip install the locked Windows wheels into `site_packages` from this Linux host: the same
    --require-hashes lock, the same --no-deps --only-binary=:all: rule, but --platform win_amd64 so the
    Windows wheels are laid down instead of run. Console-script stubs pip writes for THIS platform are
    removed (package_terminal.py's drop_build_path_launchers note: the `strata` launchers and
    `python -m <module>` replace them)."""
    site_packages.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="strata-cross-wheels-") as work:
        target = Path(work)
        command = [sys.executable, "-m", "pip", "install", "--isolated", "--no-cache-dir", "--no-warn-script-location",
                   "--require-hashes", "--no-deps", "--only-binary=:all:", "--target", str(target),
                   "--platform", "win_amd64", "--implementation", "cp", "--python-version", "3.12",
                   "-r", str(lock)]
        env = {**os.environ, "PIP_NO_INPUT": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PYTHONNOUSERSITE": "1",
               "PIP_CONFIG_FILE": os.devnull}
        for name in ("PYTHONHOME", "PYTHONPATH", "PIP_REQUIRE_VIRTUALENV", "PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL"):
            env.pop(name, None)
        subprocess.run(command, check=True, cwd=str(ROOT), env=env)
        installed = {}
        for dist in target.glob("*.dist-info"):
            name, _, version = dist.name.partition("-")
            installed[re.sub(r"[-_.]+", "-", name).lower()] = version
        for item in target.iterdir():
            if item.name == "bin" or item.name == "Scripts":        # this platform's console-script stubs
                continue
            shutil.move(str(item), str(site_packages / item.name))
    want = pt.lock_names(lock)
    missing = {k: v for k, v in want.items() if k not in installed}
    if missing:
        raise SystemExit(f"the cross install did not land every locked package: {missing}")
    return installed


def check_layout(folder: Path) -> int:
    """Everything stage-control.py's check() needs that does not run the Windows interpreter."""
    problems = []
    for need in (folder / pt.PYTHON_PINS[TARGET]["python"], folder / "strata.py", folder / "strata_control",
                 folder / "serve" / "server.py", folder / "BUNDLE.json", folder / "setup.py",
                 folder / "tools" / "strata_mcp.py", folder / "tools" / "iq_pack.py", folder / "data" / "draft_vocab.bin",
                 folder / "bin" / "strata.cmd", folder / "bin" / "strata-direct.ps1", folder / "VERSION"):
        if not need.exists():
            problems.append(f"missing {need}")
    record = json.loads((folder / "BUNDLE.json").read_text(encoding="utf-8")) if (folder / "BUNDLE.json").is_file() else {}
    for key in ("component", "version", "target", "python", "lock", "installed", "installer"):
        if key not in record:
            problems.append(f"BUNDLE.json has no {key}")
    if record.get("target") not in (None, TARGET):
        problems.append(f"the staged component is for {record.get('target')}, not {TARGET}")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print(f"layout ok: {record.get('component')} {record.get('version')} for {TARGET} "
          f"({len(record.get('installed') or {})} locked packages, cross-staged from Linux)")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--check-layout", action="store_true")
    ap.add_argument("--cache", default=None)
    args = ap.parse_args()
    if args.check_layout:
        return check_layout(args.out)

    pin = pt.PYTHON_PINS[TARGET]
    version = pt._source_version()
    commit = pt.build_commit(None)
    name = f"strata-terminal-{version}-{TARGET}"
    lock = pt.lock_for(TARGET)
    cache = Path(args.cache) if args.cache else Path(tempfile.gettempdir()) / "strata-packaging-cache"
    cache.mkdir(parents=True, exist_ok=True)

    staging = Path(tempfile.mkdtemp(prefix="strata-control-cross-"))
    root = staging / name
    root.mkdir(parents=True)
    try:
        print("fetching and unpacking the pinned Windows interpreter (python-build-standalone)")
        archive = pt.fetch_python(TARGET, cache)
        with tarfile.open(archive) as tf:
            tf.extractall(root, filter="data")
        py = root / pin["python"]
        if not py.exists():
            raise SystemExit(f"the archive did not produce {py}")

        print("copying the application")
        for item in pt.PAYLOAD:
            src = pt.source_of(item)
            dst = root / item
            if not src.exists():
                raise SystemExit(f"missing payload item: {item}")
            dst.parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, dst, ignore=pt.ignore)
            else:
                shutil.copy2(src, dst)
        tools_dir = root / "tools"
        tools_dir.mkdir(exist_ok=True)
        for item in pt.TOOLS_SUBSET:
            src = pt.ROOT / "tools" / item
            if not src.exists():
                raise SystemExit(f"missing tools module: {item}")
            shutil.copy2(src, tools_dir / item)
        installer = pt.add_installer(root)
        (root / "VERSION").write_text(version + "\n", encoding="utf-8")
        if commit:
            (root / "COMMIT").write_text(commit + "\n", encoding="utf-8")
        (root / "README.txt").write_text(pt._readme(version, TARGET), encoding="utf-8")

        bin_dir = root / "bin"
        bin_dir.mkdir(exist_ok=True)
        for launcher in ("strata.cmd", "strata-direct.ps1"):
            shutil.copy2(pt.ROOT / "bin" / launcher, bin_dir / launcher)

        print("installing the locked Windows wheels from this host (hashes checked by the same lock)")
        site_packages = root / "python" / "Lib" / "site-packages"
        installed = install_locked_cross(lock, site_packages)
        removed = pt.drop_build_path_launchers(root, staging, TARGET)
        pip_removed = pt.drop_pip(root, TARGET)
        print(f"  removed pip {pip_removed['version']} and its spare wheel ({len(pip_removed['paths'])} paths)")
        print(f"  wrote {pt.add_sitecustomize(root, TARGET)} (no _wmi in a Strata process)")
        stdlib_pruned = pt.prune_python_stdlib(root, TARGET)
        if stdlib_pruned:
            print(f"  pruned non-runtime stdlib bloat ({len(stdlib_pruned)} paths)")
        for cache_dir in list(root.rglob("__pycache__")):
            shutil.rmtree(cache_dir, ignore_errors=True)

        out = args.out.resolve()
        keep = [p for p in out.iterdir() if p.name == ".gitignore"] if out.exists() else []
        if out.exists():
            for child in out.iterdir():
                if child.name != ".gitignore":
                    shutil.rmtree(child, ignore_errors=True) if child.is_dir() else child.unlink()
        out.mkdir(parents=True, exist_ok=True)
        record = {
            "schema_version": 1, "component": "strata-control", "version": version, "target": TARGET,
            "python": {"version": pt.PYTHON_VERSION, "build": pt.PBS_RELEASE, "sha256": pin["sha256"]},
            "lock": {"file": lock.relative_to(pt.REPO).as_posix(), "sha256": sha256(lock),
                     "install": "pip install --platform win_amd64 --require-hashes --no-deps --only-binary=:all: (build time only, cross from Linux)"},
            "installed": installed,
            "launchers_removed": removed,
            "pip_removed": pip_removed,
            "archive": None,
            "cross_staged": True,
            "acquires_at_runtime": False,
            "installer": installer,
            "payload": list(pt.PAYLOAD),
            "tools_subset": list(pt.TOOLS_SUBSET),
        }
        (root / "BUNDLE.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
        for child in root.iterdir():
            shutil.move(str(child), str(out / child.name))
        print(f"staged strata-control {version} ({TARGET}) into {out}")
        print("  the Windows interpreter cannot be run here, so the runtime probe was skipped: run")
        print("  `python app/desktop/scripts/stage-control.py --check` on Windows to re-verify the component")
        return check_layout(out)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
