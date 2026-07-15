#!/usr/bin/env python3
"""
dfm_check.py - Standalone DFM constraint checking script for KiCad 10.
Compares project netclass constraints against manufacturer capabilities based on stackup copper thickness.
"""

import os
import sys
import json
import re
import argparse
from pathlib import Path

# Force UTF-8 encoding for standard output and error to support terminal emojis on Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# Color terminal helpers
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
BOLD = "\033[1m"
RESET = "\033[0m"

def find_files() -> tuple[Path, Path]:
    """Auto-detect the single .kicad_pro and .kicad_pcb in repo root or 01_design_files/."""
    root = Path(__file__).resolve().parent.parent
    
    # Check 01_design_files first, then root
    design_dir = root / "01_design_files"
    search_dirs = [design_dir, root] if design_dir.is_dir() else [root]
    
    pro_files = []
    pcb_files = []
    
    for s_dir in search_dirs:
        pro_files = list(s_dir.glob("*.kicad_pro"))
        pcb_files = list(s_dir.glob("*.kicad_pcb"))
        if pro_files or pcb_files:
            break
            
    if not pro_files:
        sys.exit("ERROR: No .kicad_pro file found in design directories.")
    if len(pro_files) > 1:
        sys.exit(f"ERROR: Multiple .kicad_pro files found: {pro_files}")
    if not pcb_files:
        sys.exit("ERROR: No .kicad_pcb file found in design directories.")
    if len(pcb_files) > 1:
        sys.exit(f"ERROR: Multiple .kicad_pcb files found: {pcb_files}")
        
    return pro_files[0], pcb_files[0]

def extract_copper_thicknesses(pcb_path: Path) -> dict[str, float]:
    """Parse the board stackup copper thicknesses from the .kicad_pcb file S-expression."""
    thicknesses = {}
    if not pcb_path.exists():
        return thicknesses
        
    content = pcb_path.read_text(encoding="utf-8", errors="ignore")
    
    # Locate the stackup block using parenthesis balancing
    idx = content.find("(stackup")
    if idx == -1:
        return thicknesses
        
    paren_count = 0
    stackup_content = ""
    for char in content[idx:]:
        stackup_content += char
        if char == "(":
            paren_count += 1
        elif char == ")":
            paren_count -= 1
            if paren_count == 0:
                break
                
    # Parse layers by balancing parenthesis for each '(layer' block
    idx = 0
    while True:
        idx = stackup_content.find("(layer", idx)
        if idx == -1:
            break
        p_count = 0
        layer_block = ""
        for char in stackup_content[idx:]:
            layer_block += char
            if char == "(":
                p_count += 1
            elif char == ")":
                p_count -= 1
                if p_count == 0:
                    break
        
        name_match = re.search(r'layer\s*"([^"]+)"', layer_block)
        type_match = re.search(r'type\s*"([^"]+)"', layer_block)
        thick_match = re.search(r'thickness\s*([0-9\.]+)', layer_block)
        
        if name_match and type_match and thick_match:
            name = name_match.group(1)
            ltype = type_match.group(1)
            thick = float(thick_match.group(1))
            if ltype == "copper":
                thicknesses[name] = thick
                
        idx += len(layer_block)
            
    return thicknesses

def load_preset(preset_path: Path) -> dict:
    """Load the manufacturer capability profile JSON."""
    if not preset_path.exists():
        sys.exit(f"ERROR: Capability preset file not found: {preset_path}")
    try:
        return json.loads(preset_path.read_text(encoding="utf-8"))
    except Exception as e:
        sys.exit(f"ERROR: Failed to parse capability preset JSON: {e}")

def get_limit(limits_list: list, thickness: float, key: str) -> float | None:
    """Find the capability limit for a given copper thickness in the preset list."""
    # The list is sorted by max_copper_thickness_mm ascending
    sorted_limits = sorted(limits_list, key=lambda x: x["max_copper_thickness_mm"])
    for entry in sorted_limits:
        if thickness <= entry["max_copper_thickness_mm"]:
            return entry[key]
    # If it exceeds the maximum mapped thickness, default to the thickest limit
    if sorted_limits:
        return sorted_limits[-1][key]
    return None

def read_text_vars(pro_path: Path) -> dict[str, str]:
    """Read the project's KiCad text variables (FAB_PRESET, STATUS, etc.)."""
    try:
        data = json.loads(pro_path.read_text(encoding="utf-8"))
        return data.get("text_variables", {}) or {}
    except Exception:
        return {}

def main():
    parser = argparse.ArgumentParser(description="KiCad DFM Constraint Checker.")
    parser.add_argument("--preset", "-p", help="Path to manufacturer capabilities JSON (default: preset/sierra_standard.json or FAB_PRESET variable)")
    args = parser.parse_args()
    
    root_dir = Path(__file__).resolve().parent.parent
    
    # Resolve design files first to read project variables
    pro_path, pcb_path = find_files()
    
    # Read text variables from project to find target preset
    text_vars = read_text_vars(pro_path)
    has_preset_var = "FAB_PRESET" in text_vars
    fab_preset = text_vars.get("FAB_PRESET", "sierra_standard")
    
    # Resolve preset file
    if args.preset:
        preset_file = Path(args.preset)
    else:
        preset_file = root_dir / "preset" / f"{fab_preset}.json"
        
    preset_data = load_preset(preset_file)
    mfg_name = preset_data.get("manufacturer", "Unknown Manufacturer")
    caps = preset_data.get("capabilities", {})
    
    print(f"{BOLD}=== DFM Constraint Checker ==={RESET}")
    print(f"Manufacturer Profile: {BLUE}{mfg_name}{RESET} ({preset_file.name})")
    print(f"Project File:         {pro_path.name}")
    print(f"Board File:           {pcb_path.name}")
    print()
    
    if not has_preset_var and not args.preset:
        print(f"{YELLOW}⚠️  WARNING: 'FAB_PRESET' text variable not found in KiCad project settings.{RESET}")
        print(f"   To configure this, open KiCad, go to 'File -> Project Variables',")
        print(f"   and add a variable named 'FAB_PRESET' pointing to your preset (e.g., 'sierra_standard').")
        print(f"   Defaulting to '{fab_preset}' for this run.\n")
    
    # 3. Parse Stackup from .kicad_pcb
    copper_layers = extract_copper_thicknesses(pcb_path)
    if not copper_layers:
        print(f"{YELLOW}⚠️  WARNING: No copper stackup layers found in board file.{RESET}")
        print("Defaulting to standard outer layer thickness (0.035 mm).")
        copper_layers = {"F.Cu": 0.035, "B.Cu": 0.035}
    else:
        print(f"{BOLD}Board Copper Stackup:{RESET}")
        for layer, thick in copper_layers.items():
            print(f"  - {layer:<10}: {thick:.3f} mm ({thick*39.37:.2f} mils, {thick/0.035:.1f} oz copper weight)")
        print()

    # 4. Parse Netclasses from .kicad_pro
    try:
        pro_data = json.loads(pro_path.read_text(encoding="utf-8"))
        netclasses = pro_data.get("net_settings", {}).get("classes", [])
    except Exception as e:
        sys.exit(f"ERROR: Failed to read netclass settings from project file: {e}")
        
    if not netclasses:
        sys.exit("ERROR: No netclasses defined in project settings.")

    # 5. Perform Verifications
    violations_count = 0
    warnings_count = 0
    
    print(f"{BOLD}Checking Netclasses against capabilities...{RESET}")
    
    for nc in netclasses:
        nc_name = nc.get("name", "Unknown")
        print(f"\nNetclass: {BOLD}{nc_name}{RESET}")
        
        nc_track_width = float(nc.get("track_width", 0))
        nc_clearance = float(nc.get("clearance", 0))
        nc_via_dia = float(nc.get("via_diameter", 0))
        nc_via_drill = float(nc.get("via_drill", 0))
        nc_annular_ring = (nc_via_dia - nc_via_drill) / 2.0
        
        # Check standard drill diameter
        min_drill = caps.get("min_drill_diameter_mm", 0)
        if nc_via_drill < min_drill:
            print(f"  ❌ {RED}Via Drill ({nc_via_drill:.4f} mm) is below manufacturer minimum ({min_drill:.4f} mm){RESET}")
            violations_count += 1
        else:
            print(f"  ✅ Via Drill: {nc_via_drill:.4f} mm (Limit: >= {min_drill:.4f} mm)")
            
        # Check annular ring
        min_ring = caps.get("min_annular_ring_mm", 0)
        if nc_annular_ring < min_ring:
            print(f"  ❌ {RED}Via Annular Ring ({nc_annular_ring:.4f} mm) is below manufacturer minimum ({min_ring:.4f} mm){RESET}")
            print(f"     (Calculation: (Diameter {nc_via_dia:.4f} - Drill {nc_via_drill:.4f}) / 2 = {nc_annular_ring:.4f})")
            violations_count += 1
        else:
            print(f"  ✅ Via Annular Ring: {nc_annular_ring:.4f} mm (Limit: >= {min_ring:.4f} mm)")

        # Check via outer diameter
        min_via_dia = caps.get("min_via_diameter_mm", 0)
        if nc_via_dia < min_via_dia:
            print(f"  ❌ {RED}Via Diameter ({nc_via_dia:.4f} mm) is below manufacturer minimum ({min_via_dia:.4f} mm){RESET}")
            violations_count += 1
        else:
            print(f"  ✅ Via Diameter: {nc_via_dia:.4f} mm (Limit: >= {min_via_dia:.4f} mm)")

        # Check track width & clearance per copper thickness on each layer
        for layer, thick in copper_layers.items():
            # Track Width
            min_width = get_limit(caps.get("trace_width_by_copper_thickness", []), thick, "min_trace_width_mm")
            if min_width is not None:
                if nc_track_width < min_width:
                    print(f"  ❌ {RED}Layer '{layer}' ({thick:.3f} mm copper) track width ({nc_track_width:.4f} mm) is below minimum ({min_width:.4f} mm){RESET}")
                    violations_count += 1
                else:
                    if nc_track_width <= min_width * 1.1:
                        print(f"  ⚠️  {YELLOW}Layer '{layer}' track width ({nc_track_width:.4f} mm) is close to manufacturer limit ({min_width:.4f} mm){RESET}")
                        warnings_count += 1
                    else:
                        print(f"  ✅ Layer '{layer}' Track Width: {nc_track_width:.4f} mm (Limit: >= {min_width:.4f} mm)")
            
            # Clearance
            min_clear = get_limit(caps.get("min_clearance_by_copper_thickness", []), thick, "min_clearance_mm")
            if min_clear is not None:
                if nc_clearance < min_clear:
                    print(f"  ❌ {RED}Layer '{layer}' ({thick:.3f} mm copper) clearance ({nc_clearance:.4f} mm) is below minimum ({min_clear:.4f} mm){RESET}")
                    violations_count += 1
                else:
                    if nc_clearance <= min_clear * 1.1:
                        print(f"  ⚠️  {YELLOW}Layer '{layer}' clearance ({nc_clearance:.4f} mm) is close to manufacturer limit ({min_clear:.4f} mm){RESET}")
                        warnings_count += 1
                    else:
                        print(f"  ✅ Layer '{layer}' Clearance: {nc_clearance:.4f} mm (Limit: >= {min_clear:.4f} mm)")

    # 6. Print Report Summary
    print("\n" + "="*40)
    print(f"{BOLD}DFM Scan Report Summary:{RESET}")
    print(f"  Violations found: {RED if violations_count > 0 else GREEN}{violations_count}{RESET}")
    print(f"  Warnings found:   {YELLOW if warnings_count > 0 else GREEN}{warnings_count}{RESET}")
    print("="*40)
    
    if violations_count > 0:
        print(f"\n{RED}{BOLD}DFM check failed. Please adjust your Netclass settings to match the manufacturer's capabilities.{RESET}")
        sys.exit(1)
    else:
        print(f"\n{GREEN}{BOLD}DFM check passed successfully! All design constraints conform to manufacturer capabilities.{RESET}")
        sys.exit(0)

if __name__ == "__main__":
    main()
