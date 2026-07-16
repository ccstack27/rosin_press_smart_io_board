#!/usr/bin/env python3
"""
sierra_bom.py - Formats a raw KiCad BOM CSV file into a Sierra Circuits compatible Excel (XLSX) BOM.
Saves the formatted output to fab/sierra/.

Dependencies:
    - openpyxl (required for XLSX Excel generation)
    Install command:
        py -m pip install openpyxl
"""

import csv
import sys
import argparse
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description="Convert KiCad BOM CSV to Sierra Circuits Excel BOM.")
    parser.add_argument("--input", "-i", help="Path to input raw CSV BOM (default: auto-detected in build/bom/)")
    parser.add_argument("--output", "-o", help="Path to output Excel BOM (default: fab/sierra/<project>-sierra-bom.xlsx)")
    parser.add_argument("--project", "-p", help="Project name (default: auto-detect from input filename)")
    parser.add_argument("--rev", "-r", default="A", help="Revision (default: A)")
    parser.add_argument("--company", "-c", default="T-Bird Drones, Inc.", help="Company name (default: T-Bird Drones, Inc.)")
    args = parser.parse_args()

    # 1. Check for openpyxl dependency
    try:
        import openpyxl
        from openpyxl.styles import Font
    except ImportError:
        sys.exit(
            "ERROR: 'openpyxl' is required to generate the Sierra Circuits Excel BOM.\n"
            "Please install it locally by running:\n"
            "    py -m pip install openpyxl"
        )

    # 2. Resolve input file
    input_path = None
    if args.input:
        input_path = Path(args.input)
    else:
        # Auto-detect raw BOM CSV in build/bom/
        root_dir = Path(__file__).resolve().parent.parent
        bom_dir = root_dir / "build" / "bom"
        if bom_dir.exists():
            csv_files = list(bom_dir.glob("*-bom.csv"))
            # Filter out any already formatted ones or pick the first matching
            csv_files = [f for f in csv_files if "sierra" not in f.name]
            if csv_files:
                input_path = csv_files[0]
        
    if not input_path or not input_path.exists():
        sys.exit(f"ERROR: Raw BOM CSV not found. Please run KiCad build or specify --input explicitly. (Checked: {input_path})")

    # 3. Determine project name
    proj_name = args.project or input_path.name.replace("-bom.csv", "")

    # 4. Resolve output file
    output_path = None
    if args.output:
        output_path = Path(args.output)
    else:
        root_dir = Path(__file__).resolve().parent.parent
        output_path = root_dir / "fab" / "sierra" / f"{proj_name}-sierra-bom.xlsx"

    # Create parent output directory if needed
    output_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"Reading raw BOM: {input_path}")
    
    # Read the raw CSV BOM
    bom_data = []
    with open(input_path, mode="r", encoding="utf-8-sig") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            bom_data.append(row)

    print(f"Found {len(bom_data)} BOM items. Formatting to Sierra BOM...")

    # Create new workbook and sheet
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sierra Sample BOM"

    # Set up fonts
    font_regular = Font(name="Arial", size=10, bold=False)
    font_bold = Font(name="Arial", size=10, bold=True)

    # Write metadata rows (Rows 1 to 6 in Excel, 1-based indexing)
    metadata = [
        ["This is a sample BOM for  Sierra Circuits' online BOM pricing system. Please use this preferred format for your BOM that you upload."],
        ["Note: DNI applies to whole row. If only some specific locations of a given ITEM are not to be installed, please create two rows for that item and mark one as DNI."],
        [f"BOM: {proj_name}"],
        [f"Assembly Part Number/Revision: {args.rev}"],
        [f"Customer / Company Name: {args.company}"],
        []  # Empty row
    ]

    for r_idx, row_data in enumerate(metadata, start=1):
        if row_data:
            ws.cell(row=r_idx, column=1, value=row_data[0]).font = font_regular
        else:
            ws.append([])

    # Write headers (Row 7 in Excel)
    headers = [
        "Item #",
        "Quantity per board",
        "Manufacturer Part #",
        "Do Not Install",
        "Reference designators",
        "Vendor (optional)",
        "Vendor Part Number (optional)",
        "Value (optional)",
        "Size / Footprint  (optional)",
        "Part description/ specs (optional, but recommended)",
        "Manfacturer (optional)"
    ]
    
    for c_idx, header_val in enumerate(headers, start=1):
        cell = ws.cell(row=7, column=c_idx, value=header_val)
        cell.font = font_bold

    # Write BOM items (starting at Row 8)
    # KiCad columns: "Designator", "Value", "Footprint", "Qty", "Part Number", "Manufacturer"
    for item_idx, row in enumerate(bom_data, start=1):
        r_idx = item_idx + 7
        
        # Map values
        item_no = float(item_idx)
        qty = float(row.get("Qty", 1)) if row.get("Qty") else 1.0
        mpn = row.get("Part Number", "")
        dni = ""  # Left empty (DNP items excluded by default)
        designators = row.get("Designator", "")
        vendor = ""  # Optional, default empty
        vendor_pn = ""  # Optional, default empty
        val = row.get("Value", "")
        
        # If value is numeric, convert it to float if possible for nicer Excel representation
        try:
            val = float(val)
        except ValueError:
            pass
            
        footprint = row.get("Footprint", "")
        desc = ""  # Optional, default empty
        mfg = row.get("Manufacturer", "")

        row_values = [
            item_no,
            qty,
            mpn,
            dni,
            designators,
            vendor,
            vendor_pn,
            val,
            footprint,
            desc,
            mfg
        ]

        for c_idx, cell_value in enumerate(row_values, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=cell_value)
            cell.font = font_regular

    # Add the footer ("END OF BOM")
    end_row_idx = len(bom_data) + 7 + 1
    # Empty row
    ws.cell(row=end_row_idx, column=1, value="")
    # END OF BOM row
    ws.cell(row=end_row_idx + 1, column=1, value="END OF BOM").font = font_regular

    # Auto-adjust column widths based on the contents
    # We ignore metadata rows when calculating widths to avoid columns being extremely wide due to title/notes.
    for col in ws.columns:
        col_letter = openpyxl.utils.get_column_letter(col[0].column)
        max_len = 0
        # Only check from Row 7 downwards
        for cell in col[6:]:
            if cell.value:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    # Save to file
    wb.save(output_path)
    print(f"Successfully generated Sierra Circuits BOM at: {output_path}")

if __name__ == "__main__":
    main()
