#!/usr/bin/env python3
"""Assemble the fork's Windows installer .exe on a Linux build host: app/desktop/scripts/make-fork-installer.py.

    python app/desktop/scripts/make-fork-installer.py [--makensis PATH] [--out DIR]

What it does:
  1. stages the payload (host dist + server, the pinned node.exe, the Control component staged by
     stage-control-cross.py, the launcher, the audit document and this fork's README) into a scratch folder;
  2. runs makensis (Debian's nsis + nsis-common work fine extracted into a user dir) over
     app/desktop/scripts/fork-installer.nsi, which produces a per-user NSIS installer exactly like the repo's
     own, minus the Windows-only Tauri shell step.

Output: Strata-<version>-fork-windows-x64-setup.exe in --out (default: download/ at the checkout root).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DESKTOP = HERE.parent          # app/desktop
APP = HERE.parents[1]          # app
REPO = HERE.parents[2]         # the checkout root
STAGE_FILES = ("fork-installer.nsi", "fork-launcher.cmd")

README = """Strata (this fork) - the App Host, Control and launcher of the tyam686 Strata fork.

WHAT THIS INSTALLS
  host\\      the App Host: the same Node server the desktop app's shell starts, with this fork's
             settings sync for the GSQ-RCO-IQ3_XXS model (the two "Faster ... on GSQ-RCO IQ3_XXS" switches
             in Expert settings, the reasoning defaults, the model-scoped launch recipe).
  control\\   the bundled CPython 3.12 and this fork's Terminal (setup, serve): the part that installs the
             model and writes the audited launch recipe (docs\\PERF_TABLE_AUDIT.md).
  node\\      the pinned Node.js 24.12.0 runtime.
  Strata.cmd starts the host and opens its page in the default browser.

FIRST RUN
  The engine is not inside the installer (the same rule the release installer follows: the engine is a
  per-card component).  The app offers the engine from its feed on first run.  THIS fork's engine changes
  (the sm_61 kernel-defaults table, the CUDA 12.8 DMA-batch port) are engine-source changes, so build the
  fork's engine on this PC with the CUDA 12 toolkit (Pascal support was dropped in CUDA 13):
     cmake -S engine -B build-sm61 -DSTRATA_EXPERIMENTAL_SM60=ON -DCMAKE_CUDA_ARCHITECTURES=61 ...
  (tools/packaging/build_cuda_windows.py is the repo's own Windows engine-build lane; the flags are the ones
  docs/OLDER_GPUS.md names).  The model's own audit - what is auto-applied for Qwen4-35B-A3B GSQ-RCO
  IQ3_XXS and why each item was kept, skipped or ported - is docs\\PERF_TABLE_AUDIT.md beside this file.

  Install the model through the app's Models page (Qwen4-35B-A3B, GSQ-RCO-IQ3_XXS): setup then writes the
  audited recipe automatically - the seven bit-exact speed switches, the KVA pair, k8v4 with the elastic
  KV, the prefill head-alias with its 960 MiB reserve, --adapt-async, the prompt-cache tail, and the
  reasoning effort low with a 768-token thinking budget.  Everything is visible and changeable in the app's
  Expert settings; turning a switch off removes it from the model's file.

UNINSTALL removes the program only; your models, engine components and settings
($LOCALAPPDATA\\Strata) stay, exactly as the release installer's uninstaller does.
"""


def makensis_tool(explicit: str | None) -> tuple[list[str], dict[str, str] | None]:
    """(command, env or None): makensis on PATH, or Debian's nsis + nsis-common extracted into a user dir
    (apt-get download nsis nsis-common; dpkg-deb -x both into ~/tools/debs/nsis-root), where NSISDIR must
    point the binary at the extracted data files."""
    extracted = Path.home() / "tools/debs/nsis-root/usr/bin/makensis"
    if explicit:
        command = [explicit]
        return (command, {"NSISDIR": str(exptracted.parent.parent / "share" / "nsis")} if Path(explicit).resolve() == extracted.resolve() else None)
    if shutil.which("makensis"):
        return ["makensis"], None
    if extracted.is_file():
        return [str(extracted)], {"NSISDIR": str(extracted.parent.parent / "share" / "nsis")}
    raise SystemExit("makensis not found: apt-get download nsis nsis-common, dpkg-deb -x both into "
                     "~/tools/debs/nsis-root, or pass --makensis")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--makensis", help="path to makensis (default: makensis on PATH, or the extracted Debian nsis)")
    ap.add_argument("--out", type=Path, default=REPO.parent / "download")
    ap.add_argument("--keep-stage", action="store_true")
    args = ap.parse_args()

    control = DESKTOP / "src-tauri" / "resources" / "control"
    node = DESKTOP / "src-tauri" / "resources" / "node" / "node.exe"
    for need, why in ((APP / "host" / "dist", "the built UI (npm --prefix app/host run build)"),
                      (APP / "host" / "server", "the host server"),
                      (control / "python", "the Control component (python app/desktop/scripts/stage-control-cross.py)"),
                      (node, "the Node sidecar (bash app/desktop/scripts/fetch-node.sh --target win-x64)"),
                      (REPO / "docs" / "PERF_TABLE_AUDIT.md", "the audit document")):
        if not need.exists():
            raise SystemExit(f"missing {need}: run {why} first")

    version = (control / "VERSION").read_text(encoding="utf-8").strip()
    staging = Path(tempfile.mkdtemp(prefix="strata-fork-installer-"))
    try:
        stage = staging / "stage"
        (stage / "host").mkdir(parents=True)
        shutil.copytree(APP / "host" / "dist", stage / "host" / "dist")
        shutil.copytree(APP / "host" / "server", stage / "host" / "server",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copy2(APP / "host" / "package.json", stage / "host" / "package.json")
        (stage / "node").mkdir()
        shutil.copy2(node, stage / "node" / "node.exe")
        shutil.copytree(control, stage / "control", ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        shutil.copy2(HERE / "fork-launcher.cmd", stage / "Strata.cmd")
        (stage / "docs").mkdir()
        shutil.copy2(REPO / "docs" / "PERF_TABLE_AUDIT.md", stage / "docs" / "PERF_TABLE_AUDIT.md")
        (stage / "README-FORK.txt").write_text(README, encoding="utf-8")

        args.out.mkdir(parents=True, exist_ok=True)
        tool, tool_env = makensis_tool(args.makensis)
        command = [*tool, f"-DSTAGE={stage}", f"-DVERSION={version}", "-NOCD", str(HERE / "fork-installer.nsi")]
        print(" ".join(command[:2]) + " ...")
        import os as _os
        done = subprocess.run(command, cwd=str(staging), env=({**_os.environ, **tool_env} if tool_env else None))
        if done.returncode:
            return done.returncode
        produced = list(staging.glob("Strata-*-fork-windows-x64-setup.exe"))
        if not produced:
            raise SystemExit("makensis reported success but wrote no installer")
        for path in produced:
            shutil.copy2(path, args.out / path.name)
            print(f"{args.out / path.name}  ({(args.out / path.name).stat().st_size:,} bytes)")
        return 0
    finally:
        if args.keep_stage:
            print(f"staging kept at {staging}")
        else:
            shutil.rmtree(staging, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
