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
    - pypdf (merges the color and black-and-white fab PDF exports into one file.
      If pypdf is not installed, the fab PDF is left as numbered part files).
      Install: py -m pip install pypdf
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
BOM_FIELDS = "Reference,Value,Footprint,${QUANTITY},MPN,MANUFACTURER,DPN,DISTRIBUTOR"
BOM_LABELS = "Designator,Value,Footprint,Qty,MPN,Manufacturer,DPN,Distributor"
BOM_GROUP_BY = "Value,Footprint"

# Fabrication PDF pages, in print order: (layer, colored). A layer is named by its
# canonical name (F.Cu, User.9) or its board alias (GND, User.ManufacturerNotes).
# Colored pages use the PCB Editor color theme; the rest print black and white.
FAB_PDF_PAGES = [
    ("F.Cu", True),
    ("GND", True),
    ("PWR", True),
    ("B.Cu", True),
    ("F.Silkscreen", False),
    ("F.Fab", False),
    ("User.FDNP", False),
    ("User.FTesting", False),
    ("User.DrillMap", False),
    ("User.DesignCalc", False),
    ("User.ManufacturerNotes", False),
    ("User.PhysicalStackup", False),
    ("User.MechDrawing1", False),
    ("User.MechDrawing2", False),
    ("User.MechDrawing3", False),
]
# Board-view pages also carry the outline; the documentation pages draw their own.
FAB_PDF_OUTLINE_LAYERS = {"F.Cu", "In1.Cu", "In2.Cu", "B.Cu", "F.SilkS", "F.Fab"}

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
    # White paper regardless of the color theme's background.
    run(cli, ["sch", "export", "pdf", "--no-background-color", "--output", str(out), str(sch)])


def gen_netlist(cli: str, sch: Path, build: Path, proj: str) -> None:
    out = build / "schematic" / f"{proj}.net"
    out.parent.mkdir(parents=True, exist_ok=True)
    print("[netlist]")
    run(cli, ["sch", "export", "netlist", "--output", str(out), str(sch)])


def gen_bom(cli: str, sch: Path, build: Path, proj: str, rev: str, company: str) -> None:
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
        if company:
            cmd += ["--company", company]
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


def get_layer_names(pcb_path: Path) -> dict[str, str]:
    """
    Parse the .kicad_pcb layer table. Returns a map from every name a layer is
    known by - its canonical name (F.SilkS, User.9) and its alias (F.Silkscreen,
    User.ManufacturerNotes) - to the canonical name kicad-cli expects.
    """
    names: dict[str, str] = {}
    if not pcb_path.exists():
        return names
    import re
    try:
        content = pcb_path.read_text(encoding="utf-8")
    except Exception:
        content = pcb_path.read_text(encoding="latin-1")

    layers_match = re.search(r'\(\s*layers\s*\n(.*?)\n\s*\)', content, re.DOTALL)
    if not layers_match:
        return names

    pattern = re.compile(r'\(\s*\d+\s*"([^"]+)"\s*([a-zA-Z0-9_\.-]+)(?:\s*"([^"]+)")?\s*\)')
    for line in layers_match.group(1).splitlines():
        m = pattern.search(line)
        if m:
            canonical, alias = m.group(1), m.group(3)
            names[canonical] = canonical
            if alias:
                names[alias] = canonical
    return names


def gen_fab_pdf(cli: str, pcb: Path, build: Path, proj: str) -> None:
    """Plot FAB_PDF_PAGES, in order, into one multipage PDF.

    kicad-cli applies --black-and-white and --common-layers to a whole export, so
    each run of pages sharing those settings is exported separately and the parts
    are merged afterwards (needs pypdf; without it the parts are kept as numbered
    PDFs).
    """
    out = build / "fab-docs" / f"{proj}-fab.pdf"
    out.parent.mkdir(parents=True, exist_ok=True)
    names = get_layer_names(pcb)

    pages: list[tuple[str, bool]] = []
    for layer, colored in FAB_PDF_PAGES:
        canonical = names.get(layer)
        if canonical:
            pages.append((canonical, colored))
        else:
            print(f"[fab-docs] WARNING: layer '{layer}' not found in PCB file; skipped.")
    if not pages:
        print("[fab-docs] WARNING: none of the FAB_PDF_PAGES layers exist in the PCB file.")
        return

    # Group consecutive pages that share the same plot settings.
    groups: list[tuple[bool, bool, list[str]]] = []
    for canonical, colored in pages:
        outline = canonical in FAB_PDF_OUTLINE_LAYERS
        if groups and groups[-1][0] == colored and groups[-1][1] == outline:
            groups[-1][2].append(canonical)
        else:
            groups.append((colored, outline, [canonical]))

    print(f"[fab-docs] exporting {len(pages)} pages to a single PDF: {out}")
    parts: list[Path] = []
    for n, (colored, outline, layers) in enumerate(groups, start=1):
        part = out.with_name(f"{out.stem}-part{n}.pdf")
        args = ["pcb", "export", "pdf",
                "--layers", ",".join(layers),
                "--mode-multipage",
                "--include-border-title"]
        if not colored:
            args.append("--black-and-white")
        if outline:
            args += ["--common-layers", "Edge.Cuts"]
        run(cli, [*args, "--output", str(part), str(pcb)])
        parts.append(part)

    if len(parts) == 1:
        parts[0].replace(out)
        return
    try:
        from pypdf import PdfWriter
    except ImportError:
        print("  $ merge skipped: 'pypdf' is not installed; pages left as numbered parts "
              "(install: py -m pip install pypdf)")
        return
    writer = PdfWriter()
    for part in parts:
        writer.append(str(part))
    with open(out, "wb") as fh:
        writer.write(fh)
    writer.close()
    for part in parts:
        part.unlink()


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
    gen_bom(cli, sch, build, proj, rev, text_vars.get("COMPANY", ""))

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
