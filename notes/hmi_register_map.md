# HMI Register Map — Modbus TCP Interface Contract

**Status:** Rev A, 2026-09-04. All six open assumptions confirmed by Jan — see
*Confirmed decisions* below. This map is the agreed contract and firmware may be
written against it.

This document is the complete interface between the 4CRP Smart IO Board and the
Weintek MT8072iP. The board owns every value listed here and serves them on
port 502; the HMI reads and writes them and supplies all labels, colours and
layout on its own. Neither side needs to know anything else about the other.

| Item | Value |
| :--- | :--- |
| Server (slave) | 4CRP Smart IO Board — ESP32-S3 + W5500 |
| Client (master) | Weintek MT8072iP |
| Protocol | Modbus TCP |
| TCP port | 502 |
| Unit / station ID | 1 |
| HMI driver | `MODBUS TCP/IP` (EasyBuilder Pro) |
| Word order | Big-endian, MSW first |

Derived from the screen functions supplied by Jan on 2026-09-04, cross-checked
against the board's actual I/O: three PT100 channels via MAX31865, three on-board
heater switch outputs (SSR_SIG1–3), one 4–20 mA pressure transmitter (AchieVe
0–3000 psig), and the DRV8701 hydraulic pump driver. Jan confirmed the HMI
addresses are free to change, so the map is laid out in clean blocks with room
to grow rather than inherited from the legacy CLICK C2-03CPU.

---

## Read before wiring anything up

### The Stop button on the screen is not an emergency stop

It is a software request travelling over a polled network. If the cable is
unplugged, the switch loses power, or the board hangs, it does nothing at all.
The red mushroom E-stop stays the sole safety device and stays a hardware mains
disconnect. Nothing in this document may be relied on to stop the press.

### Addresses here are 1-based — firmware offsets are 0-based

EasyBuilder Pro writes `4x0001`; the Modbus wire and `esp-modbus` both call that
offset `0`. Every address below is in EasyBuilder's 1-based form, so subtract one
when declaring the firmware register area. Getting this wrong shifts every value
by one position and reads as plausible-but-wrong data on every gauge at once.

---

## Commands — Coils (`0x`)

Read/write bit. FC01 read, FC05 write single, FC0F write multiple.

| Address | Function | Behaviour | Notes |
| :--- | :--- | :--- | :--- |
| `0x0001` | Stop — cuts all function | Latching | Board latches STOPPED: heaters off, pump disabled. Cleared only by `0x0009`. |
| `0x0002` | Chamber heater enable | Level | Arms zone 1 control loop. SSR_SIG1 / GPIO38. |
| `0x0003` | Piston heater enable | Level | Arms zone 2 control loop. SSR_SIG2 / GPIO39. |
| `0x0004` | Filter brace heater enable | Level | Arms zone 3 control loop. SSR_SIG3 / GPIO40. |
| `0x0005` | Auto start | Handshake | Begins the automatic pressure-gain cycle using `4x0004`–`4x0008`. |
| `0x0006` | Retract | Handshake | Drives the pump to full retract and ends any running cycle. |
| `0x0007` | Preset — load | Handshake | Loads the preset selected by `4x0009` into the live setpoints. |
| `0x0008` | Preset — save | Handshake | Writes the live setpoints into the preset selected by `4x0009`. |
| `0x0009` | Reset — clear stop and faults | Handshake | Only route out of the latched stop. Refused while a fault is still present. |
| `0x0010`–`0x0032` | *Reserved* | — | Settings screen and future commands. |

## Setpoints — Holding registers (`4x`)

Read/write word, 16-bit. FC03 read, FC10 write.

| Address | Setpoint | Unit / scale | Range | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `4x0001` | Chamber temperature setpoint | °F ×1 | 60–400 | Whole degrees, so the HMI's ± button steps the register by 1. |
| `4x0002` | Piston temperature setpoint | °F ×1 | 60–400 | As above. |
| `4x0003` | Filter brace temperature setpoint | °F ×1 | 60–400 | As above. |
| `4x0004` | Desired pressure | psi ×1 | 0–3000 | Target for the automatic cycle. Whole psi to match the ±1 psi control. |
| `4x0005` | Pressure gain — step | % ×10 | 0–1000 | 25 = 2.5 %. Percentage **of the desired pressure** in `4x0004` (D2). |
| `4x0006` | Pressure gain — interval | s ×10 | 1–6000 | 50 = 5.0 s between gain steps. |
| `4x0007` | Run time — minutes | min | 0–99 | Left pair of the 88:88 entry. |
| `4x0008` | Run time — seconds | s | 0–59 | Right pair. mm:ss confirmed (D1); two registers so the HMI does no arithmetic. |
| `4x0009` | Preset select | index | 1–8 | Selects which preset `0x0007` / `0x0008` act on. |
| `4x0010`–`4x0032` | *Reserved* | — | — | Settings screen. Block left contiguous so it can grow without renumbering. |

## Process values — Input registers (`3x`)

Read only word, 16-bit. FC04 read. Board writes; the HMI cannot.

| Address | Value | Unit / scale | Range | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `3x0001` | Chamber temperature | °F ×10, signed | ±3276.7 | 1874 = 187.4 °F. `-32768` means the reading is invalid. |
| `3x0002` | Piston temperature | °F ×10, signed | ±3276.7 | As above. |
| `3x0003` | Filter brace temperature | °F ×10, signed | ±3276.7 | As above. |
| `3x0004` | Hydraulic pressure | psi ×10 | 0–30000 | From the 4–20 mA transmitter. Finer than the setpoint so the bar graph moves smoothly. |
| `3x0005` | Pump motor current | mA | 0–65535 | DRV8701 sense / INA219. |
| `3x0006` | Time remaining — minutes | min | 0–99 | Countdown, mirrors the 88:88 entry format. |
| `3x0007` | Time remaining — seconds | s | 0–59 | As above. |
| `3x0008` | Cycle state | enum | 0–5 | 0 idle, 1 ramping, 2 holding, 3 retracting, 4 stopped, 5 fault. |
| `3x0009` | Active preset | index | 0–8 | Echoes which preset is loaded; 0 = manual. |
| `3x0010` | Firmware version | BCD | — | `0x0102` = v1.02. Lets the HMI show what it is talking to. |
| `3x0011` | Fault code | bitfield | — | Detail behind the `1x` fault bits, for the diagnostics screen. |
| `3x0012`–`3x0032` | *Reserved* | — | — | Future sensors. |

## Status — Discrete inputs (`1x`)

Read only bit. FC02 read. Board writes; the HMI cannot.

| Address | Status bit | Meaning when set |
| :--- | :--- | :--- |
| `1x0001` | Chamber heater on | Zone 1 output currently energised. |
| `1x0002` | Piston heater on | Zone 2 output currently energised. |
| `1x0003` | Filter brace heater on | Zone 3 output currently energised. |
| `1x0004` | Chamber RTD fault | Open or shorted PT100; `3x0001` is invalid. |
| `1x0005` | Piston RTD fault | As above for `3x0002`. |
| `1x0006` | Filter brace RTD fault | As above for `3x0003`. |
| `1x0007` | Pressure sensor fault | Loop current outside 4–20 mA: broken wire or shorted transmitter. |
| `1x0008` | Motor driver fault | DRV8701 nFAULT asserted — overcurrent, thermal, or undervoltage. |
| `1x0009` | Auto cycle running | A cycle started by `0x0005` is in progress. |
| `1x0010` | Retract in progress | Pump is returning to home. |
| `1x0011` | Target pressure reached | Measured pressure has met `4x0004`; hold phase has begun. |
| `1x0012` | System stopped | Latched stop is active. Reset with `0x0009`. |
| `1x0013` | Joystick active | Operator has manual control of the pump; automatic commands are ignored. |
| `1x0014`–`1x0032` | *Reserved* | — |

---

## Conventions both sides must honour

**Scaling.** Modbus carries whole 16-bit integers only — there are no decimals on
the wire. A value marked `×10` is multiplied by ten before sending and divided by
ten for display. Nothing enforces this: if the firmware scales by 10 and the HMI
object is set to 100, no error is raised and the screen calmly shows 18.7 °F on a
press that is about to scorch a filter.

**Invalid readings.** `-32768` in any temperature register means the sensor is
unreadable, paired with the matching fault bit. The HMI should show dashes, not a
number. Never let a failed sensor display as a plausible temperature.

**Command handshake.** Coils marked *handshake* are not momentary pulses. The HMI
writes `1`; the board acts and then writes the coil back to `0` to acknowledge. A
pulse the HMI clears itself can fall entirely between two polls and vanish — the
handshake cannot.

**Setpoint clamping.** The board clamps every incoming setpoint to the range in
the table and reports what it actually adopted. The HMI's own input limits are a
convenience for the operator, never the safety boundary.

**Link watchdog.** The board tracks time since the last valid Modbus request from
any client. Past the timeout it drops heaters and pump to a safe state on its
own. Any request resets it, so this needs no configuration on the HMI at all.

**Ownership.** The board is the sole authority on machine state. The HMI proposes;
the board disposes. Every command may be refused, and the refusal is visible in
the status bits.

---

## EasyBuilder Pro setup

1. **System Parameters → New Device/Server.** PLC type `MODBUS TCP/IP`, PLC I/F
   `Ethernet`.
2. Enter the board's static IP, port `502`, station `1`. Both ends need fixed
   addresses — there is no DHCP server in a standalone cabinet.
3. Bind each object to its address using the type prefixes above: `0x` for
   command buttons, `1x` for indicator lamps, `3x` for readouts and trends, `4x`
   for numeric entry fields.
4. For status lamps packed inside a register, use `4x_bit` or `3x_bit` rather
   than a separate register per lamp.
5. Prove the map with **Online Simulation** before the panel is mounted — it runs
   the screens on the PC against the real board over the real network.

A 5-port unmanaged switch belongs in the cabinet rather than a direct
board-to-HMI cable: the W5500 has no Auto MDI/MDIX, and the spare port lets a
laptop reach both devices without anyone unplugging the machine.

---

## Confirmed decisions

All six were put to Jan on 2026-09-04 and confirmed as drafted. Recorded here so
the reasoning survives, and so a later reader can tell a settled decision from an
assumption nobody ever checked.

- **D1 — The 88:88 run time is mm:ss.** Press cycles run in minutes, so `4x0007`
  is 0–99 minutes and `4x0008` is 0–59 seconds.
- **D2 — Pressure gain is a percentage of the desired pressure** in `4x0004`, not
  of full scale and not an absolute psi step. Each interval the ramp target
  advances by `4x0005` ÷ 10 percent of `4x0004`.
- **D3 — Stop cuts everything.** Heaters off *and* pump disabled, latched. Not
  hydraulics alone.
- **D4 — Eight presets, stored on the board.** They survive an HMI swap, and
  `0x0007` / `0x0008` stay in the map.
- **D5 — Per-zone heater control.** Three independent enables, no master switch.
- **D6 — The HMI blanks on comms loss.** A comms-fault banner plus readouts that
  show dashes rather than freezing on their last value. The board self-protects
  via the watchdog regardless; frozen stale numbers are worse than no numbers.

---

## Not yet mapped

- **Settings screen** — not built out on the HMI side. `4x0010`–`4x0032` and
  `0x0010`–`0x0032` are reserved for it.
- **Joystick** — manual pump control is board-local and deliberately does not
  route through the HMI. Only its active state is published (`1x0013`).
- **Status LEDs** (D15/D16, GPIO42/GPIO45) — board-local diagnostics, not
  published.
