# Manufacturer Presets & AI Handover Instructions

This directory holds the DFM (Design for Manufacturability) capability profiles for target PCB fabrication houses.

## Directory Contents

* **`sierra_standard.json`**: The capability specifications for Sierra Circuits, mapping constraints like trace width and clearance dynamically based on the stackup layer copper thickness (copper weight).

## AI Handover Instructions

When performing automated checks or verifying PCB configurations:
1. Parse the board stackup copper thicknesses from the `.kicad_pcb` file (under `(setup (stackup ...))`).
2. Parse the project netclass constraints from the `.kicad_pro` file (under `net_settings.classes`).
3. Load the target manufacturer profile from this folder (e.g., `preset/sierra_standard.json`).
4. Perform the following comparisons:
   * **Drill Diameter**: Compare `via_drill` against `min_drill_diameter_mm`.
   * **Via Annular Ring**: Compute `(via_diameter - via_drill) / 2` and compare it against `min_annular_ring_mm`.
   * **Via Outer Diameter**: Compare `via_diameter` against `min_via_diameter_mm`.
   * **Layer-Dependent Trace Width**: For each copper layer thickness $T$ found in the stackup, find the matching entry in `trace_width_by_copper_thickness` where $T \le \text{max\_copper\_thickness\_mm}$. Compare the netclass `track_width` against that entry's `min_trace_width_mm`.
   * **Layer-Dependent Clearance**: Do the same for netclass `clearance` using `min_clearance_by_copper_thickness`.
5. Warn the user of any violations (e.g., opting for a $0.05\text{ mm}$ trace width on a layer with $0.035\text{ mm}$ copper, which requires a minimum of $0.1270\text{ mm}$).
