# 24 VDC Heater Switch Circuit — Rev C Design Spec

**Status:** design spec, not yet entered into the schematic.
**Supersedes:** the three external Crydom DR2224D30U AC SSRs.
**Sheet:** `ssr_switch_circuit.kicad_sch` → rename to `heater_switch_circuit.kicad_sch`.

> **Rev C (2026-09-09).** The board-wide MOSFET is the **Infineon
> IAUC100N04S6L025ATMA1** — the part already fitted as U9–U12 in the DRV8701
> H-bridge — now used for Q3/Q4/Q5 here as well. Seven switches, one part
> number, one footprint (PG-TDSON-8), one reel.
>
> Rev B briefly specified the Toshiba TPH1400ANH,L1Q for the same purpose. That
> is **withdrawn**: it is not a logic-level device (V<sub>GS(th)</sub> max 4 V,
> R<sub>DS(on)</sub> characterised at 10 V only), so it required a 12 V gate
> rail the board does not have, and at 13.6 mΩ it failed the H-bridge's
> documented ≤3 mΩ requirement outright. §12 records the comparison.
>
> Against Rev A this restores the +5 V gate drive and the 10 A per channel
> design point, and deletes U22 and TP27. The one item *worse* than Rev A — the
> IAUC is a **40 V** part behind a TVS rated to clamp at **42.1 V** — was
> **resolved on 2026-09-11**: the heater element in series with D7 bounds the
> drain near 30 V. See §5.2, and §5.7 for the input change that underpins it.

Jan moved the three heater zones from 120 VAC to 24 VDC and asked for the
external SSRs to be eliminated. Switching therefore moves onto the board. This
document specifies a three-channel, 10 A per channel, low-side switch stage.

---

## 1. Requirements

| Item | Value |
|---|---|
| Channels | 3, independent |
| Load | Resistive silicone pad heaters, off-board |
| Supply | 24 VDC nominal (20–26 V operating, 36 V abs max) |
| Current | 10 A per channel continuous (240 W per zone capability) |
| Control | ESP32-S3 GPIO38 / GPIO39 / GPIO40 (existing `SSR_SIG1-3`) |
| Fail-safe | Output OFF while the MCU is in reset or unpowered |
| Isolation | None required — heaters and board share one 24 V SELV domain |

**Heater ratings are still unconfirmed.** The manufacturer has not returned
specs. The previous 120 VAC pads were Chamber 125 W, Piston 20 W, Filter Brace
30 W. At 24 VDC those become 5.21 A, 0.83 A and 1.25 A. The 10 A per channel
design point covers any pad up to 240 W, giving roughly 2x headroom on the
chamber if the wattage is preserved. If a zone returns above 240 W, revisit.

## 2. System constraint — the supply, not the switch, sets the ceiling

| | |
|---|---:|
| Power supply | 480 W |
| Hydraulic motor | **360 W (15 A)** — design figure, decided 2026-09-25 |
| Logic and sensors | ~15 W |
| **Available for heaters, pump running** | **105 W → 4.4 A total at 24 V** |
| **Available for heaters, pump idle** | **465 W → 19.4 A total at 24 V** |

**Pump current fixed at 15 A (2026-09-25).** This replaces the ~190 W (7.9 A)
planning figure and closes the discrepancy with
`hydraulic_pack_motor_control.txt`, whose ≥20 A figure is the *driver* rating,
not the motor's draw. The earlier 275 W / 11.5 A heater budget below assumed the
190 W motor and no longer holds.

Each channel is built for 10 A, but the heaters share the supply with the pump.
**While the pump runs, all three zones together cannot exceed ~4.4 A** — less
than the chamber zone alone (5.21 A at 125 W). With the pump idle the budget is
~19.4 A. Firmware must stagger zone activation, and shed or duty-limit heater
load while the pump runs, so the sum stays inside the supply. The heater feed is fused at 15 A — above the supply's usable budget
and below the connector rating, so the fuse protects the wiring without
nuisance-tripping.

If Jan's final heater ratings put total demand above 275 W, the power supply
must grow. That is a cabinet and cost change, not a board change.

**Firmware decision (2026-10-02).** Mandatory staggering is **overridden** for
the initial firmware. All four high loads (three heater zones and the pump) may
run at once, as the board stress test requires. In its place, firmware provides
a configurable **power cap per load**: a maximum on-time share per heater zone
and a maximum PWM duty for the pump, all defaulting to 100 % (uncapped). Above
the budget in the table, the supply can reach its current limit. The 24 V rail
then sags, and the MCU (fed from the same rail) may brown out and reset to the
safe, all-off state. The 15 A heater feed fuse still bounds total heater
current. Details are in the firmware repo, `docs/decisions.md`.

**Designer's note (2026-09-08).** The 480 W supply was chosen with roughly 20%
margin over the design load and is expected to sit near 50% of its rating in
normal operation, since heaters duty-cycle rather than draw continuously once a
zone reaches setpoint. The staggering rule above therefore bites mainly at cold
start, when all three zones call for full power simultaneously.

## 3. Topology

Low-side N-channel MOSFET per channel, gate driven from the existing **+5 V**
rail through a non-inverting driver. The ESP32-S3 sources 3.3 V logic only; the
UCC27517 translates that to a 5 V gate, which is the IAUC's characterised drive
point. See §5.3.

```
  +24V_HTR ─────┬─────────────────► P(n).1 ──┐
                │                            │
              [D(n)]  SMCJ26A            [ HEATER ]   (off-board)
                │                            │
              GND_HTR                        │
                                    P(n).2 ◄─┘
                                        │
                                    ┌───┴───┐ drain
   GPIO ──────► [U(n)] ──[100R]──┬──┤ Q(n)  │
   (3.3V)     UCC27517           │  │IAUC100│
              (+5V rail)      [100k] │N04S6L │
                                 │  └───┬───┘ source
                                GND     │
                                     GND_HTR
```

Why low-side rather than high-side: no charge pump is needed, the gate reference
is board ground, and with heaters and board on one 24 V rail there is nothing
left for a high-side switch's isolation to buy. The cost is that the pad sits at
+24 V while idle — acceptable at SELV, and mitigated by the per-pad thermal
cutoff in §6.

## 4. Bill of materials

Availability checked against DigiKey on 2026-09-08, and re-checked for the
Rev B switch part on 2026-09-09, via `scripts/digikey_search.py`.

| Ref | Part | DigiKey PN | Stock | Qty 1 | Function |
|---|---|---|---:|---:|---|
| Q3, Q4, Q5 | **IAUC100N04S6L025ATMA1** (40 V, 2.56 mΩ, PG-TDSON-8) | 448-IAUC100N04S6L025ATMA1TR-ND | 20,000 T&R | $0.3966 | Low-side switch |
| U18, U19, U20 | UCC27517**DBVT** (SOT-23-5, 250 reel) | 296-30370-2-ND | 10,725 | $0.5952 | 3.3 V → 5 V gate driver |
| P2, P3, P4 | TE 282841-2 (5.0 mm, ~16 A) | A98342-ND | 21,963 | $1.2400 | Heater output |
| P5 | TE 282841-2 | A98342-ND | 21,963 | $1.2400 | Heater +24 V input |
| R67–R69 | 10 Ω 0402 | — | — | — | Gate series / dV-dt damping |
| R70–R72 | 10 kΩ 0402, Vishay CRCW040210K0FKED | 541-10.0KLDKR-ND | — | — | Gate-source pulldown, at the FET (§5.3) |
| C62–C64 | 100 nF 0402 | — | — | — | Gate driver decoupling |
| D7, D9, D11 | SMCJ26A — **restore, deleted in working tree** | — | — | — | Field terminal TVS, cathode on drain / pin 2 |
| D8, D10, D12 | LED 0603 — **existing, retained** | — | — | — | Zone indicator |
| R48, R51, R54 | LED series — **existing, revalue** | — | — | — | See §5.4 |

Approximately $2.21 per channel for switch, driver and connector. No gate rail
regulator — the existing +5 V rail is sufficient.

Q3/Q4/Q5 keep their designators — same function, new part. The 2N7002 is
replaced outright; at 115 mA it was only ever driving an SSR control input.

The IAUC100N04S6L025ATMA1 is the board-wide MOSFET as of 2026-09-09; the same
part number and footprint already serve U9–U12 in the DRV8701 H-bridge. One
symbol, one footprint, one 3D model and one line on the BOM cover all seven
switches — and all three already exist in the library, since the H-bridge uses
them today.

**Optional, recommended.** Restores the diagnostics an integrated smart switch
would have given, and makes the register map's zone-state bits real rather than
a command echo:

| Ref | Part | Function |
|---|---|---|
| U21 | INA219 (same MPN as the existing pressure-loop part, different I2C address) | Total heater current on the common +24 V feed |
| R73 | Shunt, value TBD from the INA219 range | Sense element |

Because the supply budget forces zones to be staggered anyway (§2), a single
common sensor yields per-zone information naturally — the current delta when a
zone is commanded identifies that zone.

## 5. Calculations

### 5.1 Conduction loss

The IAUC100N04S6L025 is a 2.56 mΩ part — lower than either candidate it
replaces — in a PG-TDSON-8 rated 62 W at T<sub>c</sub>. The Rev A 10 A per
channel design point holds comfortably.

| | |
|---|---:|
| R<sub>DS(on)</sub> max at 25 °C, V<sub>GS</sub> = 10 V | 2.56 mΩ @ 50 A |
| R<sub>DS(on)</sub> at 25 °C, V<sub>GS</sub> = 4.5 V | 2.90 mΩ typ, **3.60 mΩ max** @ 50 A (Infineon datasheet) |
| R<sub>DS(on)</sub> hot, ≈2× at 150 °C, 5 V drive | ≈7.2 mΩ (2 × 3.60 mΩ max) |
| P at 10 A | **≈0.72 W** |
| Package P<sub>d</sub> | 62 W (T<sub>c</sub>) |

Against the loads actually expected, if the pads keep their 120 VAC wattages:

| Zone | Old rating | Current at 24 V | Loss at 7.2 mΩ |
|---|---:|---:|---:|
| Chamber | 125 W | 5.21 A | 0.20 W |
| Piston | 20 W | 0.83 A | 0.005 W |
| Filter brace | 30 W | 1.25 A | 0.01 W |

Thermally uneventful in every zone, with the full 10 A of headroom intact. The
§11 dependency on the manufacturer's final wattages stops being load-bearing —
any pad up to 240 W per zone is covered, subject only to the §2 supply budget.

**Closed 2026-09-25:** R<sub>DS(on)</sub> at V<sub>GS</sub> = 4.5 V is 2.90 mΩ
typical, 3.60 mΩ maximum (I<sub>D</sub> 50 A, T<sub>j</sub> 25 °C) per the Infineon
IAUC100N04S6L025 datasheet. The table above now uses the 3.60 mΩ maximum; the
earlier ≈1.5× estimate (3.84 mΩ) was slightly pessimistic and the conclusion
is unchanged.

### 5.2 Voltage margin — **resolved 2026-09-11, route (a)**

The IAUC100N04S6L025 is a **40 V** device. The field-terminal TVS `SMCJ26A`
(D7/D9/D11 — cathode on the drain / terminal pin 2, anode on GND) is specified at:

| | |
|---|---:|
| Reverse standoff | 26 V |
| Breakdown, min | 28.9 V |
| Clamping, max @ I<sub>PP</sub> = 35.7 A | 42.1 V |

Read as a bare number 42.1 V exceeds the 40 V rating. **It is not reached on the
rail-borne path**, because the heater element sits in series between the +24 V
node and D7 and limits the current D7 can draw.

D1 now sits immediately downstream of the main input fuse with every branch
behind it (§5.7), so the +24 V node feeding the heaters is itself clamped at
42.1 V worst case — it previously was not. Modelling the SMCJ26A as V<sub>BR</sub>
28.9 V with dynamic resistance R<sub>d</sub> = (42.1 - 28.9) / 35.7 = 0.37 ohm
and solving for the drain node fed through the heater:

| Zone | R<sub>heater</sub> | I through D7 | **Drain clamp** | Margin to 40 V |
|---|---:|---:|---:|---:|
| Chamber (125 W) | 4.6 ohm | ~2.6 A | **~30.0 V** | 10.0 V |
| 10 A design point | 2.4 ohm | ~4.7 A | **~30.7 V** | 9.3 V |

D7 never approaches the 35.7 A that produces the 42.1 V figure, because the
heater will not pass it. The drain sits near **30 V against a 40 V part** —
roughly 25 % margin.

**Resolution — route (a), accepted.** The credible surge current at the field
terminal is bounded by the heater resistance, not by the TVS rating, and the
bound is calculable rather than estimated. The consolidation onto the IAUC
stands.

**Residual, stated explicitly.** A transient injected *directly on the heater
return cable* bypasses the heater resistance and can drive D7 to the full
42.1 V. That path is not covered by the argument above; route (b), the IAUC's
E<sub>AS</sub> rating, would have to carry it. **E<sub>AS</sub> is still
unverified** — infineon.com was unreachable on 2026-09-09 and again on
2026-09-11. The linear R<sub>d</sub> model is also an approximation of a
non-linear device.

The optional catch diode (§5.8, not yet written) reduces D7's routine duty to
abnormal events only; it does **not** affect this calculation, since during a rail surge the
drain is pulled to the rail regardless of the catch diode.

> **D7/D9/D11 are missing from the working-tree sheet.** Committed `HEAD` has
> them; the in-progress Rev C edit of `ssr_switch_circuit.kicad_sch` deleted all
> three. They must be restored — this section's resolution depends on them.

### 5.3 Gate drive

Unchanged from Rev A, and the reason the Rev B part was withdrawn.

The ESP32-S3 sources **3.3 V logic only**. The IAUC is logic level —
V<sub>GS(th)</sub> max 2.0 V, with R<sub>DS(on)</sub> characterised at **4.5 V**
as well as 10 V — but 3.3 V is not a characterised point, and driving a 10 A
channel from an unspecified R<sub>DS(on)</sub> is not a design. The gate is
therefore driven from the **+5 V rail** through a UCC27517, which does three
jobs, only one of which is "driver":

1. **Level shift.** 3.3 V in, 5 V out, putting the gate at the datasheet point.
   The UCC27517's inputs are TTL-referenced independently of its own
   V<sub>DD</sub> — **confirmed 2026-09-09: V<sub>IL</sub> 1 V,
   V<sub>IH</sub> 2.4 V, supply range 4.5–18 V** — so a 3.3 V input drives it
   with 0.9 V of margin while it runs on 5 V. Most 5 V CMOS buffers have
   V<sub>IH</sub> above 3.3 V and cannot do this.
2. **Polarity.** The 5-pin package brings out both IN+ and IN−, so polarity is
   set by wiring: drive **IN+** and tie **IN− to GND** for non-inverting, which
   holds the output low when the input is low and keeps the channel off while
   the MCU is in reset. **Confirm the pin numbering on the datasheet.** A
   discrete 2N7002-plus-pull-up level shifter is cheaper but **inverting** — it
   would energise a 5 A heater whenever the MCU was held in reset. Do not use
   one.
3. **Impedance.** A low-impedance gate node holds the FET hard off against
   dV/dt and leakage.

Speed is not why it is there. Heater control is a thermal loop at hertz, and
Q<sub>g</sub> = 34 nC needs microamps at that rate against the driver's 4 A
source/sink capability; the 10 Ω series resistor
with C<sub>iss</sub> ≈ 2019 pF gives an RC of roughly 20 ns, so the edges are
set mainly by the driver. That is instantaneous relative to the loop; at a
few switchings per second the faster edge has no thermal or EMI consequence
worth slowing it for.

**Gate-source pulldown: R70–R72, 10 kΩ (fitted 2026-09-25).** The driver covers
the MCU-in-reset case itself: its inputs have internal pull-downs, and with IN−
tied to GND a floating or low IN+ holds OUT low. What it cannot cover is an
unpowered driver, and that happens on **every power-up**: +24 V reaches the
heater and the drain before the buck brings up +5 V, so for that interval the
gate would float while the rising drain couples charge onto it through
C<sub>gd</sub>. V<sub>GS(th)</sub> is at most 2.0 V and falls with temperature. The
same applies to a failed +5 V rail with +24 V present. TI's typical application
omits the resistor because it assumes a powered driver.

Value: 10 kΩ rather than 100 kΩ, for a firmer hold-off. It discharges
C<sub>iss</sub> ≈ 2 nF in ~20 µs (100 kΩ: ~200 µs) and costs 0.5 mA / 2.5 mW
while the gate is driven. With the 10 Ω series resistor it forms a divider
that leaves the gate at 5.00 × 10 000 / 10 010 = **4.995 V**, so the drive level
is unaffected. Placed from the FET side of R67–R69 to source, about 4.5 mm from
the gate pad; it carries no switching current, so that distance is not critical.

### 5.4 LED indicator

Retain the existing arrangement — +24 V through R48/R51/R54 into the LED, cathode
to the drain node. The LED lights when the switch actually pulls the output low,
so it confirms the switch operated rather than merely that the GPIO was
commanded. Verify the resistor still gives 2–3 mA against the new drain node.

### 5.5 Copper (IPC-2221, 1 oz outer, 20 °C rise)

| Path | Current | Minimum width |
|---|---:|---:|
| Per-channel heater path | 10 A | **4.7 mm** — use ≥5 mm or pour |
| Common +24 V heater feed from P5 | 15 A (fuse-limited) | **8.3 mm** — pour |

Inner-layer routing needs roughly 2.5× these widths, so keep heater current on
outer layers or in a dedicated pour.

**Thermal pad.** The PG-TDSON-8 drain pad is the thermal path out of the die.
At §5.1's dissipation there is ample margin, so this is ordinary good practice
rather than a constraint: pour the drain on `F.Cu` and stitch it down with a via
field under the pad.

### 5.6 Ground

Run a dedicated `GND_HTR` return from P5.1 to the three FET sources, star-joined
to board ground at a single point immediately adjacent to P5. **Heater return
must not share the plane the three MAX31865 front ends reference** — 10 A of
chopped current on that plane will wreck RTD accuracy.

Gate driver ground ties to board ground. The resulting V<sub>GS</sub> offset is
the I·R drop across the star link — roughly 20 mV at 10 A through 2 mΩ,
negligible against a 5 V drive — but keep the link short and low impedance.

### 5.7 Input protection — fuse into the main path (2026-09-11)

**The original defect was not the fuse/TVS order.** It was that F3 (PPTC) sat in
the **logic branch only**, so the motor and heater branches tapped the raw `+24V`
node upstream of both F3 and D1 and were behind neither. Moving D1 upstream of
F3 was considered and **rejected**: a TVS fails short, and a fused-TVS branch
fails *silently* — the fuse opens on a transient and the board runs unprotected
with no indication.

The fuse moves into the main path instead, ahead of D1, with every branch
downstream of both:

```
P1.2 -- F3 [15 A blade] --+-- D1 (SMCJ26A) -- GND
                          +-- motor branch (H-bridge)
                          +-- buck branch (logic)

P5.1 ---------------------- heater feed, own terminal + off-board 15 A fuse
```

If F3 opens the board is dead — a loud failure, diagnosed in seconds. This
depends on the heater feed genuinely arriving on its own terminal P5; today the
netlist has `P2.1/P3.1/P4.1` on the internal `+24V` net fed from P1, which would
put 20 A through a 13.5 A connector (§5.7.2).

#### 5.7.1 Starting current is set by the supply, not the motor

`notes/hydraulic_pack_motor_control.txt:69` gives up to **80 A** for a startup
stall under pressure. **That current cannot occur on this machine.** The 480 W
supply is a 20 A source at 24 V; its current limit (typically 105-120 %) caps
total board draw at roughly **21-24 A** regardless of demand. The motor simply
accelerates more slowly under the reduced torque.

**Design figure: 20 A starting current** (agreed 2026-09-11). This supersedes the
80 A figure for all fusing and connector work. The 80 A number remains valid as a
*motor* characteristic and still governs the H-bridge's peak-current requirement,
where the drive stage must not fault during the limited interval.

#### 5.7.2 Sizing

With the heater feed split onto P5, P1 carries motor + logic only:

| | Current | % of 15 A |
|---|---:|---:|
| Nominal (motor 15 A design figure + logic) | 15.6 A | **104 %** |
| ~~Nominal (motor 190 W + logic)~~ — superseded 2026-09-25 | ~~8.5 A~~ | ~~57 %~~ |
| Worst case (motor 300 W) | 13.1 A | 87 % |
| Starting, supply-limited | 20 A | 133 % |
| Hard fault, supply-limited | ~21-24 A | 140-160 % |

| Ref | Part | DigiKey PN | Stock | Qty 1 | Function |
|---|---|---|---:|---:|---|
| F3 | Littelfuse **0287015.PXCN** — 15 A ATOF blade, 32 VDC, 1000 A interrupting | F4200-ND | 53,613 | $0.4400 | Main input fuse, replaceable |
| — | Keystone **3557-2** — THM blade holder, 30 A, vertical | 36-3557-2-ND | 224,785 | $1.0900 | Takes ATO/ATC and MINI |

At 133 % the SAE J1888 envelope requires the fuse **not** to open within 30
minutes, so a 1-2 s start is a non-event. **Verify against the Littelfuse
datasheet** — littelfuse.com returned HTTP 403 on 2026-09-11 and the figures
above are the J1888 envelope, not the measured curve.

**An ATOF blade fuse is not "quick-blow"** in the glass-fuse sense; its J1888
characteristic is deliberately moderate, which is what lets it ride through the
20 A start. A true fast-acting 15 A fuse would nuisance-trip. The consequence to
accept: fault clearing is slow (minutes), because the supply's limit sits close
to the fuse rating. The supply's current limit is the fast protection; F3 makes
the disconnection permanent, local and replaceable.

#### 5.7.3 D1 stays unidirectional

`SMCJ26A` is unidirectional; `SMCJ26CA` is the bidirectional part.
`project_design.kicad_sch` described D1 as bidirectional, which was wrong and is
corrected. Under reverse polarity a unidirectional TVS conducts forward and
shorts the reversed supply — now through F3, which clears it. The heater and
motor branches have no reverse-polarity protection either way, since they tap
ahead of D2.

#### 5.7.4 Open

- The PPTC is removed, so the buck branch has no dedicated overcurrent device.
  Decide between a small series fuse and the LMR33630's internal limit.
- **15 A pump figure (2026-09-25) breaks F3 and P1.** Motor + logic is 15.6 A
  continuous: 104 % of the 15 A F3 and 116 % of P1's 13.5 A rating. F3 must
  step up (20 A blade: 78 %) and P1 needs a connector rated above ~20 A, or
  the pump figure must come down. Not yet resolved.
- **P1 is a 282837-2, rated 13.5 A**, 28-16 AWG. It must carry motor + logic
  only (8.5 A nominal, 20 A starting) for that rating to hold. If the heater feed
  stays on the internal `+24V` net, P1 sees 20 A continuous and is over rating.
- Confirm whether the MEAN WELL current-limits or hiccups into a dead short.
  Under hiccup the fuse may never accumulate enough I^2t to open.

### 5.8 Catch diode (2026-09-11)

One per zone, across the heater at the field terminal: **cathode to +24 V
(P5.1), anode to drain (P5.2)**, placed physically across the two connector pins
so the freewheel loop closes at the connector.

| Ref | Part | DigiKey PN | Stock | Qty 1 | Package |
|---|---|---|---:|---:|---|
| D18, D19, D20 | **PMEG6030EP,115** (Nexperia) — 60 V, 3 A low-Vf Schottky | 1727-5218-2-ND | 87,000 | $0.1868 | SOD-128 |

**All three library assets are stock KiCad — nothing to import:**

| | |
|---|---|
| Symbol | `Diode:PMEG6030EP` |
| Footprint | `Diode_SMD:D_SOD-128` (assigned by the symbol) |
| 3D model | `${KICAD10_3DMODEL_DIR}/Diode_SMD.3dshapes/D_SOD-128.step` |

Chosen over the SMC and SMA alternatives on area, at equal ratings:

| Footprint | Courtyard | Area | Part |
|---|---|---:|---|
| D_SMC | 9.8 x 6.7 mm | 66 mm^2 | B360-13-F |
| D_SMB | 7.3 x 4.5 mm | 33 mm^2 | B260-13-F |
| D_SMA | 7.0 x 3.5 mm | 25 mm^2 | B160-13-F (1 A only) |
| **D_SOD-128** | **6.3 x 3.0 mm** | **19 mm^2** | **PMEG6030EP** |
| SOD-123W | 4.5 x 2.2 mm | 10 mm^2 | PMEG6020ER (2 A) |

| Parameter | Required | PMEG6030EP | Margin |
|---|---:|---:|---:|
| V<sub>R</sub> | 42.1 V (D1 clamp, §5.2) | 60 V | 1.4x |
| I<sub>F</sub> peak, turn-off | 10 A (1.25 us) | I<sub>FSM</sub> 50 A (8.3 ms half sine) | 5x |
| I<sub>F</sub> average | ~12 mA | 3 A (delta 0.5, 20 kHz) | large |

Average current is negligible because the freewheel decays in
tau = L/R = 3 uH / 2.4 ohm = 1.25 us; even at 1 kHz PWM that is a 0.13 % duty.
**Schottky, not a pn rectifier** — forward recovery on an ordinary rectifier
passes the leading edge of the turn-off transient before it clamps.

Does not affect §5.2: during a rail surge the drain is pulled to the rail
whether or not the catch diode is fitted. Its function is to keep routine
turn-off energy out of D7/D9/D11 and out of the FET's avalanche.

**Depends on the PWM decision.** At bang-bang or <=1 Hz the part is optional; at
kHz PWM it is not. Unresolved — see §11.

## 6. Protection

| Layer | Element | Location |
|---|---|---|
| Transient | SMCJ26A per channel (existing D7/D9/D11) | Board, field terminal |
| Overcurrent | 15 A fuse on the common heater feed | Off-board, cabinet, ahead of P5 |
| Thermal runaway | One-shot thermal cutoff in series with each pad | Off-board, at the heater |
| Reset | UCC27517 holds OUT low (IN+ pull-down, IN− tied to GND); 10 kΩ gate pulldown R70–R72 holds the FET off while the driver is unpowered (§5.3) | Board |
| Firmware | Link watchdog drops heaters on comms loss (already specified) | Firmware |

The thermal cutoff is not optional. Every semiconductor switch in this class
fails shorted, and `D3` in the register map — stop cuts heaters — is a software
path only. The cutoff is the one protection layer that survives a welded switch,
a hung MCU and a firmware bug simultaneously.

## 7. Designators and test points

Next free designators, from the current schematic: **U18**, **P5**, **R67**,
**C62**, **TP23**. Q3/Q4/Q5, D7–D12, P2/P3/P4 and R48/R51/R54 are reused.
Rev C adds no designators beyond Rev A: the +5 V rail already exists, so there
is no gate rail regulator and no test point for one.

New test points:

| Ref | Name | Node |
|---|---|---|
| TP23 | `TP_HTR1_D` | Q3 drain / P2.2 |
| TP24 | `TP_HTR2_D` | Q4 drain / P3.2 |
| TP25 | `TP_HTR3_D` | Q5 drain / P4.2 |
| TP26 | `TP_HTR_24V` | +24V_HTR at P5.1 |

## 8. Interface impact

The HMI register map needs no structural change — `SSR_SIG1-3` semantics are
identical. Three consequential edits:

1. **Wording.** Coils `0x0002`–`0x0004` and discrete inputs `1x0001`–`1x0003`
   say "SSR". They are now on-board heater outputs.
2. **Firmware power rule.** ~~Total energised heater current must stay within the
   ~11.5 A supply budget, so zones must be staggered.~~ The 11.5 A figure
   assumed the 190 W motor. The current budget is §2 (~19.4 A pump idle, ~4.4 A
   pump running). On 2026-10-02 mandatory staggering was overridden in favour
   of configurable per-load power caps (§2, *Firmware decision*).
3. **Zone state bits.** `1x0001`–`1x0003` are command echoes. The optional
   INA219 in §4 was not fitted on Rev A (designator U21 went to a heater
   MOSFET), so there is no per-zone current feedback.

## 9. Documents this change invalidates

| File | What is now wrong |
|---|---|
| `notes/system_overview.txt` §2 | "operate at 120VAC", "commands solid-state relays" |
| `notes/structure.md` | Mermaid diagram routes heaters from the AC terminal block through three DR2224D30U SSRs |
| `design_rationale.kicad_sch` §3, §4 | 30 A SSR availability rationale; "175 W at 120 VAC"; off-board switching justification |
| `project_design.kicad_sch` | "three solid-state relay driver outputs"; the Heater Switching paragraph describing 2N7002 drivers into 30 A SSRs |
| `power_analysis.kicad_sch` | Heater load moves onto the 24 V rail; 125 W chamber figure pending new ratings |
| `pin_mapping.md` §7 | Heading "SSR Switch Outputs" |
| `notes/hmi_register_map.md` | "SSR" wording per §8 |
| `power_analysis.kicad_sch` | Heater load moves onto the 24 V rail; no gate rail change, since +5 V already exists |

The H-bridge and `motor_driver.kicad_sch` are **untouched** by Rev C — U9–U12
keep the part they already have, and `hydraulic_pack_motor_control.txt`'s
"R<sub>DS(on)</sub> ≤ 3 mΩ" requirement continues to be met at 2.56 mΩ.

`project_design.kicad_sch`'s claim that no mains voltage is present anywhere on
the board remains true, and gets stronger — mains now stops at the power supply.

## 10. Verification path

1. Enter the schematic changes; rename the sheet.
2. Import symbol, footprint and 3D model for UCC27517 (SOT-23-5) and
   TE 282841-2 (5.0 mm) into `xd-000-001_footprint_library` — neither is
   currently in the library. **No MOSFET import is needed:** the
   `Mosfet_Infineon_IAUC100N04S6L025ATMA1` symbol, footprint and 3D model are
   already in the library and already placed as U9–U12, so Q3/Q4/Q5 reuse them
   directly.
3. Update PCB from schematic; re-place the heater block away from the RTD front
   ends; pour the heater paths per §5.5.
4. `py scripts/build.py --phase checked` — must return 0 ERC, 0 DRC, 0 parity.
5. Regenerate the Sierra BOM and fabrication outputs.

## 11. Open dependency

Heater wattage per zone is still unconfirmed by the manufacturer. This spec is
sized for 10 A per channel, covering any pad up to 240 W. Two thresholds matter:

- **Above 240 W in one zone** — revisit switch and connector sizing.
- **Above 275 W total across three zones** — the 480 W supply is insufficient
  and must be resized, along with the cabinet wiring gauge.

## 12. Rev C — board-wide MOSFET consolidation

Decision of 2026-09-09: the **IAUC100N04S6L025ATMA1** becomes the single MOSFET
across the design — Q3/Q4/Q5 on this sheet joining U9–U12 in the DRV8701
H-bridge. Seven switches, one part number, one footprint, all three library
assets already present.

### Why not the TPH1400ANH,L1Q

Rev B specified the Toshiba part for the same consolidation. It was withdrawn on
two counts:

| | IAUC100N04S6L025 | TPH1400ANH,L1Q |
|---|---|---|
| R<sub>DS(on)</sub> max @ 10 V | **2.56 mΩ** | 13.6 mΩ |
| R<sub>DS(on)</sub> spec points | **4.5 V and 10 V** | 10 V only |
| V<sub>GS(th)</sub> max | **2.0 V** | 4.0 V |
| V<sub>DS</sub> | 40 V | 100 V |
| Package | PG-TDSON-8, 62 W (T<sub>c</sub>) | 8-SOP Advance, 48 W (T<sub>c</sub>), 1.6 W (T<sub>a</sub>) |
| Price, T&R | **$0.3966** (20,000) | $0.4842 (10,000) |

1. **Not logic level.** With V<sub>GS(th)</sub> up to 4 V and R<sub>DS(on)</sub>
   quoted only at 10 V, a +5 V gate leaves it barely enhanced. It would have
   needed a 12 V rail the board does not have — against an ESP32-S3 that sources
   3.3 V. The IAUC is characterised at 4.5 V and works off the existing +5 V
   rail through the UCC27517 already in the BOM.
2. **It fails the H-bridge requirement.** `hydraulic_pack_motor_control.txt` §4
   calls for **≥20 A continuous, 80 A peak, R<sub>DS(on)</sub> ≤ 3 mΩ**. At
   13.6 mΩ the Toshiba part dissipates ~10.9 W per device at 20 A and ~17 W at
   25 A, which a 5×5 mm package cannot shed — θ<sub>JA</sub> would have to be
   ≈9 °C/W. The IAUC meets the requirement at 2.56 mΩ and is what is fitted
   today.

The Toshiba part's one advantage was its 100 V rating. That is worth something
here — see §5.2 — but not at 5.3× the conduction loss and a gate rail the design
does not have.

**Note.** A TPH1400ANH,L1Q had been placed as **U1** on
`motor_driver.kicad_sch` earlier in the day; it was removed during the
2026-09-09 session and no schematic now references the part. The only residue is
the `MOSFET_TPH1400ANH_L1Q` entry at `sym-lib-table:21`, which should be deleted
— it is also a fourth instance of the absolute `C:/Users/Asus TUF/...` URI
defect open on lines 18–20 since 2026-08-26.

### Open items created by this decision

1. ~~**TVS versus the 40 V rating (§5.2).**~~ **Closed 2026-09-11** by route (a):
   the heater element in series with D7 bounds the drain near 30 V. One residual
   — a transient injected directly on the heater return cable — still needs the
   IAUC's E<sub>AS</sub>, which remains unverified.
2. ~~**R<sub>DS(on)</sub> at V<sub>GS</sub> = 4.5 V (§5.1).**~~ **Closed 2026-09-25:**
   3.60 mΩ max, 2.90 mΩ typ; loss table updated.
3. **UCC27517 pinout (§5.3).** Input threshold is confirmed (V<sub>IH</sub>
   2.4 V); the IN+/IN− pin numbering for non-inverting wiring is not.
4. ~~**`sym-lib-table:21`.**~~ **Closed 2026-09-25:** the `MOSFET_TPH1400ANH_L1Q`
   entry and its files are deleted, and every library URI is now project-relative.

## 13. Field interface protection map (2026-09-09)

Every connector that leaves the board, and what protects it. Compiled while
evaluating the TI TVS2700DRV flat-clamp as a board-wide TVS.

| Connector | Sheet | Carries | Protection today | Verdict |
|---|---|---|---|---|
| P1 | `buck_converter_ldo` | 24 V board supply in | D1 SMCJ26A + F3 polyfuse | Keep SMCJ — bulk energy at the port |
| P2/P3/P4, P5 | `ssr_switch_circuit` ×3 | Heater outputs and feed, 24 V | D7/D9/D11 SMCJ26A | **Swap to TVS2700** — see §5.2 |
| J2 | `pressure_sensor_circuit` | 4–20 mA loop | D6 SMCJ26A + F1 polyfuse | Swap — tight clamp helps the INA219 |
| J6 | `joystick_receiving_circuit` | Grayhill 0.5–4.5 V | D13/D14 BAT54S + F2 polyfuse | Adequate as drawn |
| J1 | `ethernet` | RJ45 | SI-46001-F integrated magnetics | Isolated |
| J8 | `esp32s3` | USB-C | U4 USBLC6-2SC6 + D17 D3V3X8U9LP3810 | Adequate |
| J7 | `esp32s3` | 6-pin SWD/debug header | none | Internal — acceptable |
| **J3 ×3** | `rtd_sensor_circuit` ×3 | **PT100 3-wire ×3 = 9 field wires** | **none** | ❌ **Gap** |
| **M1** | `motor_driver` | **Hydraulic pump motor** | **none** | ❌ **Gap** |

### The two gaps

> **Decision 2026-09-25: released without protection on either gap.** Both
> interfaces ship as drawn for this revision — no clamps or series resistance on
> the nine RTD wires, no TVS or snubber across `M1`. Accepted as a known risk;
> revisit on the next board revision or on any field failure at these pins.

1. **RTD inputs.** Three 3-pin terminals run off-board to PT100 sensors and
   straight into three MAX31865 converters — precision parts with no input
   protection of their own, and the most sensitive nodes on the board. Every
   other field interface has something; these have nothing.
2. **Motor terminals.** `M1` is drawn as a `Motor:Motor_DC` symbol but carries
   the footprint `terminal_p2_282837_2`, so it is a real 2-pin field terminal.
   An inductive load switched at up to 80 A peak, with the **40 V** H-bridge
   FETs sitting directly on those pins, and no TVS or snubber anywhere.

### The TVS2700DRV is not a board-wide answer

| | SMCJ26A | TVS2700DRV |
|---|---:|---:|
| Standoff / breakdown min | 26 V / 28.9 V | 27 V / 29.3 V |
| **Clamp max** | 42.1 V | **34.1 V** |
| **Peak pulse, 10/1000 µs** | **35.7 A** | 4 A |
| Peak power | 1500 W | 120 W |
| Package | DO-214AB (SMC) | 6-WSON 2×2, exposed pad |
| Price / stock | $0.198 / 102k | $0.324 / 93k |

The 34.1 V clamp against a 40 V FET is a genuine 15% margin and resolves §5.2
without needing a surge-current argument or an avalanche rating. But the part
carries 9× less surge current, and a TVS only works where its standoff sits
above the working voltage and its clamp below the protected part's limit:

- **24 V-class field pins** (heaters, pressure loop) — TVS2700 is the right fit.
- **P1, the power port** — keep the SMCJ26A. It faces the cabinet wiring, and
  nothing downstream of it is a 40 V part, so 1500 W → 120 W buys nothing.
  TI's own guidance is a Zener TVS at the port for bulk energy with a flat-clamp
  downstream for precision, not one in place of the other.
- **RTD inputs** — a 27 V part is useless here. The MAX31865 inputs sit near
  ground with an absolute maximum around 3.6 V; they need low-voltage clamps or
  series resistance into rail diodes, as D13/D14 already do on the joystick.
- **Motor terminals** — need **bidirectional** protection, since the H-bridge
  reverses and the pins see both polarities. TVS2700 is unidirectional and would
  forward-conduct on the reverse half; 4 A / 120 W is also undersized for
  inductive energy.

It is not a 2-pin diode: 6-WSON with an exposed pad, so symbol, footprint and 3D
model all have to be created in `xd-000-001_footprint_library`. Confirm the
pinout on import.
