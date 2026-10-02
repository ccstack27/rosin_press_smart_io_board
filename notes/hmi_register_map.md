# HMI Register Map — moved

On 2026-10-02 the Modbus TCP contract between the Smart IO Board and the
Weintek MT8072iP moved to the firmware repo, which now owns it:

**`rosin_press_smart_io_firmware` → `docs/hmi_register_map.md`**
(sibling folder `../rosin_press_smart_io_firmware/`, GitHub
`ccstack27/rosin_press_smart_io_firmware`, private)

The content (Rev A, confirmed by Jan 2026-09-04) moved unchanged. The last
hardware-repo copy is in git history at tag `v1.0.0`.

The hardware facts it depends on (SSR_SIG1–3 on GPIO38–40, the three MAX31865
channels, the INA219 pressure loop, the DRV8701) remain defined here in
`pin_mapping.md` and the schematic.
