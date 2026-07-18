# Project Development Log - Rosin Press Smart IO Board

This log serves as a chronological record of changes made to the repository, with **one entry per work session**. It tracks the **Why**, **What**, and **When** for each session so subsequent sessions can easily pick up context.

---

## Activities & Changes Registry

| Timestamp | Activity / Change | Rationale (Why) | Next Session Agenda |
| :--- | :--- | :--- | :--- |
| 2026-07-13 | Initialized the project workspace directory and Git repository. Configured Google Drive directories for cloud document synchronization. Structured the initial CI/CD pipeline assets and build scripts. | To initialize the project repository, set up directories, and establish the initial CI/CD pipeline infrastructure. | |
| 2026-07-14 | local private folder renamed to `client_private/` and updated `.gitignore`. DigiKey search tools copied from template, production API credentials mapped. Adapted build.py and created ci.yml. Created client_profile.md. | To clean up project directory conventions, configure production API credentials for components, update the KiCad CI/CD workflow, and document the client's design boundaries. | |
| 2026-07-15 | Copied Sierra Excel BOM formatting tool. Added ODB++ generation and zip deliverables bundling. Established dfm_check.py and sierra_standard.json. Added mnc_standard_temp.kicad_wks to project template. Created local dev branch, staged sheet template, committed and pushed. Configured ci.yml. | To format fabrication BOMs to Sierra Circuits' template format, export ODB++ packages, establish the DFM checker, integrate sheet templates into the project template, and set up the active development branch. | |
| 2026-07-16 | Created KiCad project followed by creation of system structure (design blocks). | To initialize the KiCad project files and draft the high-level system blocks and connections for the board. | Proceed with schematic entry and component mapping. |
| 2026-07-17 | Started schematic entry. | To begin detailed design and connection of components on the board sheets. | Continue with system architecture. |

