# Project Development Log - Rosin Press Smart IO Board

This log serves as a chronological record of changes made to the repository, with **one entry per work session**. It tracks the **Why**, **What**, and **When** for each session so subsequent sessions can easily pick up context.

---

## Session Logs

### [2026-07-13 Session] Project Initialization & Initial Setup
* **Why**: To initialize the project repository, set up directories, and establish the initial CI/CD pipeline infrastructure.
* **What**: 
  * Initialized the project workspace directory and Git repository.
  * Configured Google Drive directories for cloud document synchronization.
  * Structured the initial CI/CD pipeline assets and build scripts.
* **Time Tracker Reference**: [entries.csv](file:///C:/Users/Asus%20TUF/Documents/Work_Files/Jan_Xtractor_Depot/Projects/rosin_press_smart_io_board/client_private/time/entries.csv) — `id: 45f581` (8h total: 14:00 - 22:00).

### [2026-07-14 Session] Infrastructure, Client Profiling, and CI/CD Refinement
* **Why**: To clean up project directory conventions, configure production API credentials for components, update the KiCad CI/CD workflow, and document the client's design boundaries.
* **What**:
  * **Directory Naming**: Renamed the local private folder to `client_private/` and updated [.gitignore](file:///C:/Users/Asus%20TUF/Documents/Work_Files/Jan_Xtractor_Depot/Projects/rosin_press_smart_io_board/.gitignore) and [track_time.py](file:///C:/Users/Asus%20TUF/Documents/Work_Files/Jan_Xtractor_Depot/Projects/rosin_press_smart_io_board/scripts/track_time.py) to match.
  * **DigiKey Tool**: Copied search tools from template, mapped path references to `client_private/`, integrated production API credentials, and ran validation.
  * **CI/CD Pipeline**: Copied and adapted the layout-aware [build.py](file:///C:/Users/Asus%20TUF/Documents/Work_Files/Jan_Xtractor_Depot/Projects/rosin_press_smart_io_board/scripts/build.py) and created [.github/workflows/ci.yml](file:///C:/Users/Asus%20TUF/Documents/Work_Files/Jan_Xtractor_Depot/Projects/rosin_press_smart_io_board/.github/workflows/ci.yml) (porting the successful runner configuration from `PO-CJC-0002-1` that automatically initializes global library tables).
  * **Client & Documentation**: Created [client_profile.md](file:///C:/Users/Asus%20TUF/Documents/Work_Files/Jan_Xtractor_Depot/Projects/rosin_press_smart_io_board/client_private/client_profile.md) (documenting specifications for Jan Warren / Xtractor Depot) and established this simplified [log.md](file:///C:/Users/Asus%20TUF/Documents/Work_Files/Jan_Xtractor_Depot/Projects/rosin_press_smart_io_board/log.md).
* **Time Tracker Reference**: [entries.csv](file:///C:/Users/Asus%20TUF/Documents/Work_Files/Jan_Xtractor_Depot/Projects/rosin_press_smart_io_board/client_private/time/entries.csv) — `id: 6225b9` (8h total: 14:00 - 22:00).

### [2026-07-15 Session] DFM Tooling, ODB++ Integration, and BOM Formatter
* **Why**: To format fabrication BOMs to matching Sierra Circuits' template format, export ODB++ packages, and establish a custom DFM capabilities checker.
* **What**:
  * **Sierra BOM**: Copied the Excel formatting tool `scripts/sierra_bom.py` and integrated it with `scripts/build.py`.
  * **ODB++ & Bundle**: Added ODB++ generation (`gen_odb`) and changed bundling to output `*-fab.zip`, `*-gerber.zip`, and `*-odb.zip` deliverables.
  * **DFM Checker**: Established a standalone `scripts/dfm_check.py` and preset bank (`preset/sierra_standard.json`) to check design constraints dynamically against stackup layer thickness.
  * **CI/CD**: Configured GitHub Actions `ci.yml` to publish all three zip packages upon Tag push.
