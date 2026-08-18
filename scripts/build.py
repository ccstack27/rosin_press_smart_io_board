#!/usr/bin/env python3
"""
build.py - One-command KiCad fabrication/documentation build (Mils & Copper Co.).

The main KiCad project lives in 01_design_files/ (see project_structure.md). This
script is codename-agnostic: it auto-discovers the single .kicad_pro there, so the
identical script works for every project, both locally and in CI (DRY - no
duplicated logic).

Treats every generated file as a build artifact: the entire build/ folder (at the
repo root) is wiped and regenerated on every run, so there is never a stale
Gerber/PDF/CSV to delete by hand. Only the .kicad_sch / .kicad_pcb design files
are source.

Usage:
    python scripts/build.py --phase preliminary
    python scripts/build.py --phase checked                 # gates on ERC/DRC
    python scripts/build.py --phase released --rev "v1.0"    # checked + zips fab package

Requires KiCad 10 (or 9) `kicad-cli` on PATH (or set KICAD_CLI, or --kicad-cli).
Standard library only for core features.

Optional Dependencies:
    - openpyxl (required by scripts/sierra_bom.py to generate Sierra Circuits Excel BOMs. 
      If openpyxl is not installed, the build script will skip the formatting step).
      Install: py -m pip install openpyxl
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

# --------------------------------------------------------------------------- #
# Repo layout
# --------------------------------------------------------------------------- #

REPO_ROOT = Path(__file__).resolve().parent.parent   # scripts/ -> project root
DESIGN_DIRNAME = "01_design_files"                    # where the KiCad project lives

# --------------------------------------------------------------------------- #
# Configuration - edit these to match your board conventions.
# --------------------------------------------------------------------------- #

# BOM columns pulled from the schematic (KiCad field tokens are literal here;
# no shell expansion happens because we pass argument lists, not shell strings).
BOM_FIELDS = "Reference,Value,Footprint,${QUANTITY},Part Number,Manufacturer"
BOM_LABELS = "Designator,Value,Footprint,Qty,Part Number,Manufacturer"
BOM_GROUP_BY = "Value,Footprint"

# Phase ordering. Each phase does everything the phases before it do.
PHASES = ["draft", "preliminary", "checked", "released"]
GATED_PHASES = {"checked", "released"}   # ERC/DRC violations fail the build here

# Windows install root, searched (newest version first) only if kicad-cli is not
# on PATH. Matches any installed KiCad (10.0, 9.0, ...) so you don't hardcode one.
WINDOWS_KICAD_ROOT = r"C:\Program Files\KiCad"

# Never searched when falling back to a one-level scan for the .kicad_pro:
# build outputs, vendor presets, private data, libraries, this script dir.
NOISE_DIRNAMES = {"build", "preset", "client_private", "libraries", "fab", "scripts"}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def find_kicad_cli(override: str | None) -> str:
    """Locate kicad-cli: --kicad-cli > $KICAD_CLI > PATH > Windows fallback."""
    for candidate in (override, os.environ.get("KICAD_CLI")):
        if candidate and Path(candidate).exists():
            return candidate
    on_path = shutil.which("kicad-cli")
    if on_path:
        return on_path
    root = Path(WINDOWS_KICAD_ROOT)
    if root.exists():
        def version_key(p: Path) -> tuple[int, ...]:
            try:
                return tuple(int(x) for x in p.parents[1].name.split("."))
            except ValueError:
                return (0,)
        clis = sorted(root.glob("*/bin/kicad-cli.exe"), key=version_key, reverse=True)
        if clis:
            return str(clis[0])
    sys.exit("ERROR: kicad-cli not found. Install KiCad or set KICAD_CLI.")


def _is_noise_dir(d: Path) -> bool:
    """True for directories that never hold the main design."""
    return (d.name in NOISE_DIRNAMES
            or d.name.startswith(".")
            or d.name.startswith("_restore_backup_")
            or d.name.endswith("-backups"))


def find_project(explicit: str | None) -> Path:
    """Return the .kicad_pro path: explicit > DESIGN_DIRNAME/ > repo root > one level down.

    Every glob is top-level only (non-recursive), so preset project files and the
    nested _restore_backup_*/ copies are never picked up by mistake.
    """
    if explicit:
        return Path(explicit).resolve()

    matches: list[Path] = []
    for search_dir in (REPO_ROOT / DESIGN_DIRNAME, REPO_ROOT):
        if search_dir.is_dir():
            matches = sorted(search_dir.glob("*.kicad_pro"))
            if matches:
                break

    # Fallback: the design lives in a codename-named subdirectory of the repo.
    if not matches:
        matches = sorted(f
                         for d in sorted(REPO_ROOT.iterdir())
                         if d.is_dir() and not _is_noise_dir(d)
                         for f in d.glob("*.kicad_pro"))

    if not matches:
        sys.exit(f"ERROR: no .kicad_pro found under {REPO_ROOT}. Use --project.")
    if len(matches) > 1:
        sys.exit(f"ERROR: multiple .kicad_pro files found: {matches}. Use --project.")
    return matches[0]


def read_text_vars(pro: Path) -> dict[str, str]:
    """Read the project's KiCad text variables (STATUS, REV, ...)."""
    try:
        data = json.loads(pro.read_text(encoding="utf-8"))
        return data.get("text_variables", {}) or {}
    except (OSError, json.JSONDecodeError):
        return {}


def run(cli: str, args: list[str], *, check: bool = True) -> int:
    """Run `kicad-cli <args>`, streaming output. Returns the exit code."""
    cmd = [cli, *args]
    print("  $", " ".join(cmd))
    result = subprocess.run(cmd)
    if check and result.returncode != 0:
        sys.exit(f"ERROR: kicad-cli exited {result.returncode} for: {' '.join(args)}")
    return result.returncode


# --------------------------------------------------------------------------- #
# Build steps
# --------------------------------------------------------------------------- #

def clean(build: Path) -> None:
    """Wipe and recreate build/ - this is what removes the manual-delete pain."""
    if build.exists():
        shutil.rmtree(build)
    build.mkdir(parents=True)
    print(f"[clean] fresh build dir: {build}")


def gen_schematic(cli: str, sch: Path, build: Path, proj: str) -> None:
    out = build / "schematic" / f"{proj}-schematic.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    print("[schematic] hierarchical PDF")
    run(cli, ["sch", "export", "pdf", "--output", str(out), str(sch)])


def gen_netlist(cli: str, sch: Path, build: Path, proj: str) -> None:
    out = build / "schematic" / f"{proj}.net"
    out.parent.mkdir(parents=True, exist_ok=True)
    print("[netlist]")
    run(cli, ["sch", "export", "netlist", "--output", str(out), str(sch)])


def gen_bom(cli: str, sch: Path, build: Path, proj: str, rev: str) -> None:
    out = build / "bom" / f"{proj}-bom.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    print("[bom] export")
    run(cli, [
        "sch", "export", "bom",
        "--fields", BOM_FIELDS,
        "--labels", BOM_LABELS,
        "--group-by", BOM_GROUP_BY,
        "--exclude-dnp",
        "--output", str(out),
        str(sch),
    ])

    # Format BOM to Sierra Circuits Excel format
    import subprocess
    sierra_bom_script = Path(__file__).resolve().parent / "sierra_bom.py"
    if sierra_bom_script.exists():
        cmd = [sys.executable, str(sierra_bom_script), "--input", str(out), "--rev", rev]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            print("  $ formatting to Sierra Circuits Excel format successful")
        else:
            if "openpyxl" in res.stderr:
                print("  $ formatting skipped: 'openpyxl' is not installed (expected in CI/CD)")
            else:
                print("  $ formatting failed:")
                print(res.stderr.strip() or res.stdout.strip())


def gen_gerbers(cli: str, pcb: Path, build: Path) -> None:
    out = build / "gerbers"
    out.mkdir(parents=True, exist_ok=True)
    print("[gerbers]")
    run(cli, ["pcb", "export", "gerbers", "--use-drill-file-origin",
              "--output", str(out), str(pcb)])


def gen_drill(cli: str, pcb: Path, build: Path) -> None:
    out = build / "drill"
    out.mkdir(parents=True, exist_ok=True)
    print("[drill]")
    run(cli, [
        "pcb", "export", "drill",
        "--format", "excellon",
        "--drill-origin", "plot",
        "--excellon-separate-th",
        "--generate-map",
        "--output", str(out) + os.sep,
        str(pcb),
    ])


def gen_pos(cli: str, pcb: Path, build: Path, proj: str) -> None:
    out = build / "pos" / f"{proj}-pos.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    print("[pos] export")
    run(cli, [
        "pcb", "export", "pos",
        "--format", "csv",
        "--units", "mm",
        "--side", "both",
        "--use-drill-file-origin",
        "--exclude-dnp",
        "--output", str(out),
        str(pcb),
    ])


def get_user_layers(pcb_path: Path) -> list[str]:
    """
    Parse the .kicad_pcb file to extract layer names.
    Returns canonical layer names that contain "User" (case-insensitive) in either
    their canonical name or their user-defined alias/display name.
    """
    user_layers: list[str] = []
    if not pcb_path.exists():
        return user_layers
    import re
    try:
        content = pcb_path.read_text(encoding="utf-8")
    except Exception:
        content = pcb_path.read_text(encoding="latin-1")

    layers_match = re.search(r'\(\s*layers\s*\n(.*?)\n\s*\)', content, re.DOTALL)
    if not layers_match:
        return user_layers

    layers_block = layers_match.group(1)
    pattern = re.compile(r'\(\s*\d+\s*"([^"]+)"\s*([a-zA-Z0-9_\.-]+)(?:\s*"([^"]+)")?\s*\)')
    for line in layers_block.splitlines():
        m = pattern.search(line)
        if m:
            canonical = m.group(1)
            alias = m.group(3) or ""
            if "user" in canonical.lower() or "user" in alias.lower():
                user_layers.append(canonical)
    return user_layers


def gen_fab_pdf(cli: str, pcb: Path, build: Path, proj: str) -> None:
    out = build / "fab-docs" / f"{proj}-fab.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    user_layers = get_user_layers(pcb)
    if not user_layers:
        print("[fab-docs] WARNING: No layers containing 'User' found in PCB file.")
        return

    layers_str = ",".join(user_layers)
    print(f"[fab-docs] exporting layers ({layers_str}) to a single PDF: {out}")
    run(cli, [
        "pcb", "export", "pdf",
        "--layers", layers_str,
        "--mode-multipage",
        "--black-and-white",
        "--include-border-title",
        "--output", str(out),
        str(pcb),
    ])


def run_checks(cli: str, sch: Path, pcb: Path, build: Path, gate: bool) -> None:
    """Run ERC + DRC to JSON reports. When gate=True, violations fail the build."""
    reports = build / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    exit_flag = ["--exit-code-violations"] if gate else []
    label = "gate" if gate else "report-only"
    print(f"[checks] ERC + DRC ({label})")

    erc = run(cli, ["sch", "erc", "--format", "json", *exit_flag,
                    "--output", str(reports / "erc.json"), str(sch)], check=False)
    drc = run(cli, ["pcb", "drc", "--format", "json", "--schematic-parity", *exit_flag,
                    "--output", str(reports / "drc.json"), str(pcb)], check=False)

    # kicad-cli returns exit code 5 when --exit-code-violations finds violations.
    if gate and (erc == 5 or drc == 5):
        sys.exit(
            f"ERROR: check gate failed (ERC exit {erc}, DRC exit {drc}). "
            f"See {reports}/erc.json and {reports}/drc.json."
        )


def gen_odb(cli: str, pcb: Path, build: Path, proj: str, status: str, rev: str) -> None:
    name = f"{proj}-{status}-{rev}-odb.zip".replace(" ", "_")
    out = build / name
    print(f"[odb] export: {name}")
    run(cli, [
        "pcb", "export", "odb",
        "--output", str(out),
        str(pcb),
    ])


def bundle(build: Path, proj: str, status: str, rev: str) -> tuple[Path, Path]:
    """Zip the deliverables: one full fab package, one gerber+drill package."""
    # 1. Full Fab Zip (contains all outputs)
    fab_name = f"{proj}-{status}-{rev}-fab.zip".replace(" ", "_")
    fab_zip_path = build / fab_name
    include_all = ["schematic", "bom", "gerbers", "drill", "pos", "fab-docs", "reports"]
    print(f"[bundle] {fab_name}")
    with zipfile.ZipFile(fab_zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for sub in include_all:
            folder = build / sub
            if not folder.exists():
                continue
            for f in sorted(folder.rglob("*")):
                # Avoid nesting zip file inside itself
                if f.is_file() and not f.name.endswith(".zip"):
                    zf.write(f, f.relative_to(build))

    # 2. Gerber Only Zip (contains only gerbers and drill files)
    gerber_name = f"{proj}-{status}-{rev}-gerber.zip".replace(" ", "_")
    gerber_zip_path = build / gerber_name
    include_gerber = ["gerbers", "drill"]
    print(f"[bundle] {gerber_name}")
    with zipfile.ZipFile(gerber_zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for sub in include_gerber:
            folder = build / sub
            if not folder.exists():
                continue
            for f in sorted(folder.rglob("*")):
                if f.is_file():
                    zf.write(f, f.relative_to(build))

    return fab_zip_path, gerber_zip_path


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

def main() -> None:
    parser = argparse.ArgumentParser(description="KiCad build/fab generator.")
    parser.add_argument("--phase", required=True, choices=PHASES)
    parser.add_argument("--project", help="Path to .kicad_pro (default: auto-detect in 01_design_files/).")
    parser.add_argument("--status", help="Override STATUS (default: from project vars).")
    parser.add_argument("--rev", help="Override REV (default: from project vars).")
    parser.add_argument("--kicad-cli", help="Path to kicad-cli.")
    args = parser.parse_args()

    cli = find_kicad_cli(args.kicad_cli)
    pro = find_project(args.project)
    proj = pro.stem
    sch = pro.with_suffix(".kicad_sch")
    pcb = pro.with_suffix(".kicad_pcb")
    for f in (sch, pcb):
        if not f.exists():
            sys.exit(f"ERROR: expected design file not found: {f}")

    text_vars = read_text_vars(pro)
    status = args.status or text_vars.get("STATUS", args.phase.upper())
    rev = args.rev or text_vars.get("REV", "rev0")

    build = REPO_ROOT / "build"      # always at the repo root, regardless of where the project sits
    phase_level = PHASES.index(args.phase)
    gate = args.phase in GATED_PHASES

    print(f"=== Building {proj}  phase={args.phase}  status={status}  rev={rev} ===")
    print(f"    project:   {pro}")
    print(f"    kicad-cli: {cli}")

    clean(build)

    # DRAFT and up: schematic outputs.
    gen_schematic(cli, sch, build, proj)
    gen_netlist(cli, sch, build, proj)
    gen_bom(cli, sch, build, proj, rev)

    # PRELIMINARY and up: PCB fabrication outputs.
    if phase_level >= PHASES.index("preliminary"):
        gen_gerbers(cli, pcb, build)
        gen_drill(cli, pcb, build)
        gen_pos(cli, pcb, build, proj)
        gen_fab_pdf(cli, pcb, build, proj)
        gen_odb(cli, pcb, build, proj, status, rev)

    # ERC/DRC always run to reports; only gate in CHECKED/RELEASED.
    run_checks(cli, sch, pcb, build, gate)

    # RELEASED: bundle the deliverable.
    if args.phase == "released":
        fab_zip, gerber_zip = bundle(build, proj, status, rev)
        print("=== Release packages generated: ===")
        print(f"    Full Fab package: {fab_zip}")
        print(f"    Gerber package:   {gerber_zip}")

    print("=== Build complete ===")


if __name__ == "__main__":
    main()
