#!/usr/bin/env python3
"""
jlc_fab.py - Export the BOM and CPL (pick-and-place) CSVs in JLCPCB SMT assembly format.

Column layouts follow notes/Sample-BOM_JLCSMT.xlsx and notes/JLCSMT_Sample_CPL1.xlsx:
    BOM: Comment, Designator, Footprint, JLCPCB Part #（optional）
    CPL: Designator, Mid X, Mid Y, Layer, Rotation

The JLCPCB part number is resolved by searching JLCPCB's parts library for the
symbol's MPN, keeping exact MPN matches from the symbol's MANUFACTURER and taking
the one with the most stock. Lines with no confident match are left blank for
JLCPCB to match by hand. A review sheet (<project>-jlc-lookup.csv) records every
match, its library type and stock, and the LCSC numbers stored in the schematic
("JLCPCB PART #" / "LCSC Part Number"), which are not used. --offline skips the
search and uses those stored numbers instead.

DNP parts are left out of both files; positions use the drill/place origin,
matching the gerbers.

Usage:
    py scripts/jlc_fab.py                                   # writes fab/jlcpcb/
    py scripts/jlc_fab.py --project <path>.kicad_pro --kicad-cli <path> [--offline]
"""

import argparse
import csv
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from build import REPO_ROOT, find_kicad_cli, find_project

SEARCH_URL = ("https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/"
              "smtGood/selectSmtComponentList")
LCSC_FIELDS = ["JLCPCB PART #", "LCSC Part Number"]
BOM_HEADER = ["Comment", "Designator", "Footprint", "JLCPCB Part #（optional）"]
CPL_HEADER = ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"]
LOOKUP_HEADER = ["Designator", "Qty", "Value", "MPN", "Manufacturer", "JLCPCB Part #",
                 "JLCPCB Brand", "Library", "Stock", "Schematic LCSC", "Note"]


def natural_key(ref: str) -> tuple:
    return tuple(int(t) if t.isdigit() else t for t in re.split(r"(\d+)", ref))


def kicad(cli: str, args: list[str]) -> None:
    res = subprocess.run([cli, *args], capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"ERROR: kicad-cli {args[0]} {args[1]} failed:\n{res.stderr or res.stdout}")


def read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def export_symbols(cli: str, sch: Path, tmp: Path) -> list[dict[str, str]]:
    """One row per placed, non-DNP symbol (no grouping, so no reference ranges)."""
    out = tmp / "bom.csv"
    kicad(cli, ["sch", "export", "bom",
                "--fields", ",".join(["Reference", "Value", "Footprint", "MPN",
                                      "MANUFACTURER", *LCSC_FIELDS]),
                "--group-by", "",
                "--exclude-dnp",
                "--output", str(out), str(sch)])
    return read_csv(out)


def export_positions(cli: str, pcb: Path, tmp: Path) -> list[dict[str, str]]:
    out = tmp / "pos.csv"
    kicad(cli, ["pcb", "export", "pos",
                "--format", "csv", "--units", "mm", "--side", "both",
                "--use-drill-file-origin", "--exclude-dnp",
                "--output", str(out), str(pcb)])
    return read_csv(out)


def search_jlc(mpn: str) -> list[dict]:
    body = json.dumps({"keyword": mpn, "currentPage": 1, "pageSize": 25}).encode()
    req = urllib.request.Request(SEARCH_URL, data=body, headers={
        "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    return ((data.get("data") or {}).get("componentPageInfo") or {}).get("list") or []


# Words that say nothing about which company it is.
BRAND_NOISE = {"electronics", "elec", "electronic", "semiconductor", "semiconductors", "inc", "llc",
               "ltd", "co", "corp", "corporation", "components", "formerly", "industry", "industries",
               "technology", "technologies", "micro", "microelectronics", "the", "of"}


def same_maker(schematic: str, jlc: str) -> bool:
    """Loose manufacturer match: 'BELFUSE' ~ 'Bel Fuse', 'Stackpole Electronics Inc' ~
    'SEI(Stackpole Elec)', 'Aratas (Formerly Omron Components)' ~ 'Omron Electronics'."""
    def words(name: str) -> list[str]:
        return [w for w in re.findall(r"[a-z0-9]+", name.lower()) if w not in BRAND_NOISE]

    a, b = words(schematic), words(jlc)
    return bool(a and b) and (bool(set(a) & set(b)) or "".join(a) == "".join(b))


def resolve(mpn: str, manufacturer: str) -> tuple[dict | None, str]:
    """Pick the JLCPCB part for an MPN. Returns (part or None, note)."""
    if not mpn:
        return None, "no MPN on symbol"
    try:
        hits = search_jlc(mpn)
    except Exception as exc:  # network or API change: leave the line for manual matching
        return None, f"search failed: {exc}"
    finally:
        time.sleep(0.3)
    exact = [h for h in hits if (h.get("componentModelEn") or "").strip().upper() == mpn.upper()]
    if not exact:
        return None, "MPN not found in JLCPCB library"
    from_maker = [h for h in exact if same_maker(manufacturer, h.get("componentBrandEn") or "")]
    if not from_maker:
        others = sorted({h.get("componentBrandEn") or "?" for h in exact})
        return None, f"MPN only listed from other makers ({', '.join(others)})"
    best = max(from_maker, key=lambda h: h.get("stockCount") or 0)
    note = "out of stock at JLCPCB" if not best.get("stockCount") else ""
    return best, note


def schematic_lcsc(row: dict[str, str]) -> str:
    return "/".join(dict.fromkeys(v for f in LCSC_FIELDS if (v := row.get(f, "").strip())))


def build_bom(symbols: list[dict[str, str]], offline: bool) -> tuple[list[list[str]], list[list[str]]]:
    groups: dict[tuple, list[dict[str, str]]] = {}
    for row in symbols:
        footprint = row["Footprint"].split(":", 1)[-1]
        key = (row["Value"], footprint, row["MPN"].strip(), row["MANUFACTURER"].strip())
        if offline:
            key += (schematic_lcsc(row),)
        groups.setdefault(key, []).append(row)

    bom, lookup = [], []
    for key, rows in groups.items():
        value, footprint, mpn, manufacturer = key[:4]
        refs = ",".join(sorted((r["Reference"] for r in rows), key=natural_key))
        stored = "; ".join(dict.fromkeys(s for r in rows if (s := schematic_lcsc(r))))
        if offline:
            code = stored.split("/")[0] if stored else ""
            part, note = None, "offline: schematic field"
        else:
            part, note = resolve(mpn, manufacturer)
            code = part["componentCode"] if part else ""
            if part and 0 < (part.get("stockCount") or 0) < len(rows):
                note = f"JLCPCB stock {part['stockCount']} is below {len(rows)} per board"
        bom.append([value, refs, footprint, code])
        lookup.append([refs, str(len(rows)), value, mpn, manufacturer, code,
                       part.get("componentBrandEn", "") if part else "",
                       {"base": "Basic", "expand": "Extended"}.get(part.get("componentLibraryType"), "")
                       if part else "",
                       str(part.get("stockCount", "")) if part else "",
                       stored, note])
    order = lambda r: natural_key(r[1].split(",")[0])
    bom.sort(key=order)
    lookup.sort(key=lambda r: natural_key(r[0].split(",")[0]))
    return bom, lookup


def fmt_rotation(rot: str) -> str:
    angle = float(rot) % 360
    return str(int(angle)) if angle.is_integer() else f"{angle:g}"


def build_cpl(positions: list[dict[str, str]]) -> list[list[str]]:
    rows = [[p["Ref"],
             f"{float(p['PosX']):.4f}mm",
             f"{float(p['PosY']):.4f}mm",
             "Top" if p["Side"].lower() == "top" else "Bottom",
             fmt_rotation(p["Rot"])]
            for p in positions]
    rows.sort(key=lambda r: natural_key(r[0]))
    return rows


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    # utf-8-sig so Excel shows the full-width brackets in the BOM header correctly.
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export JLCPCB SMT assembly BOM and CPL CSVs.")
    parser.add_argument("--project", help="Path to the .kicad_pro (default: auto-detect).")
    parser.add_argument("--kicad-cli", help="Path to kicad-cli (default: auto-detect).")
    parser.add_argument("--output-dir", "-o", help="Output directory (default: fab/jlcpcb/).")
    parser.add_argument("--offline", action="store_true",
                        help="Use the schematic's stored LCSC numbers instead of searching JLCPCB.")
    args = parser.parse_args()

    cli = find_kicad_cli(args.kicad_cli)
    pro = find_project(args.project)
    proj = pro.stem
    sch, pcb = pro.with_suffix(".kicad_sch"), pro.with_suffix(".kicad_pcb")
    out_dir = Path(args.output_dir) if args.output_dir else REPO_ROOT / "fab" / "jlcpcb"
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        symbols = export_symbols(cli, sch, Path(tmp))
        positions = export_positions(cli, pcb, Path(tmp))

    bom, lookup = build_bom(symbols, args.offline)
    cpl = build_cpl(positions)

    warnings: list[str] = []
    bom_refs = {r["Reference"] for r in symbols}
    cpl_refs = {p["Ref"] for p in positions}
    if bom_refs - cpl_refs:
        warnings.append("in BOM but not CPL: " + ", ".join(sorted(bom_refs - cpl_refs, key=natural_key)))
    if cpl_refs - bom_refs:
        warnings.append("in CPL but not BOM: " + ", ".join(sorted(cpl_refs - bom_refs, key=natural_key)))
    for row in lookup:
        if row[10]:
            warnings.append(f"{row[0]} ({row[3] or row[2]}): {row[10]}")

    paths = {name: out_dir / f"{proj}-jlc-{name}.csv" for name in ("bom", "cpl", "lookup")}
    write_csv(paths["bom"], BOM_HEADER, bom)
    write_csv(paths["cpl"], CPL_HEADER, cpl)
    write_csv(paths["lookup"], LOOKUP_HEADER, lookup)
    matched = sum(1 for r in bom if r[3])
    print(f"BOM: {len(bom)} lines ({matched} with a JLCPCB part #), {len(bom_refs)} parts -> {paths['bom']}")
    print(f"CPL: {len(cpl)} placements -> {paths['cpl']}")
    print(f"Lookup review sheet -> {paths['lookup']}")
    for w in warnings:
        print(f"WARNING: {w}")


if __name__ == "__main__":
    main()
