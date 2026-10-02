# 4CRP Rosin Press System Structure

> **Revision note (2026-09-08).** The three heater zones changed from 120VAC
> pads switched by external Crydom DR2224D30U solid-state relays to 24VDC
> elements switched on the Smart IO Board by three low-side MOSFET channels
> (10 A each). The SSRs and their AC feed from the mains terminal block are
> removed; the heaters now draw from the MEAN WELL 24VDC supply. See
> `heater_switch_circuit.md`.

```mermaid
---
config:
  layout: fixed
---
flowchart TB
    n1["Power Entry Module"] --> n2["Emergency Stop Push Button"]
    n2 --> n3["Circuit Breaker PN: 5730-FAZ-D15/1-NA-L-SP-ND"]
    n3 --> n9["Terminal Block VAC PN: 277-3329-ND"]
    n9 --> n11["AC to DC 24V PN: 1866-3522-ND"]
    n11 --> n38["Heater 24VDC Feed - 15A Fuse"]
    n38 --> n39["Heater Power Input P5"]
    n15["4CRP Rosin Press Controller"] --> n16["Heater Switch 1 Q3"] & n17["Heater Switch 2 Q4"] & n19["Heater Switch 3 Q5"]
    n39 --> n16 & n17 & n19
    n16 -- "24VDC Switched" --> n10["Silicone Heater Chamber"]
    n17 -- "24VDC Switched" --> n8["Silicone Heater Piston"]
    n19 -- "24VDC Switched" --> n7["Silicone Heater Filter Brace"]
    n15 -- "PH / EN PWM" --> n27["DC Motor Driver"]
    n11 --> n23["24VDC Board Input"]
    n29["Joystick Paddle PN: GH7881-ND"] -- "0.5V - 4.5V" --> n15
    n30["HMI PN: MT8072iP"] -- ETH --> n15
    n27 --> n28["Mini Hydraulic Power Pack PN: HR080-R103-D45BK4W-160/160-1/8"]
    n8 -- Heat --> n31["PT100 3-Wire Temp Sensor"]
    n20["Analog Input 1"] <-- "3-Wire RTD" --> n31
    n10 -- Heat --> n32["PT100 3-Wire Temp Sensor"]
    n7 -- Heat --> n33["PT100 3-Wire Temp Sensor"]
    n21["Analog Input 2"] <-- "3-Wire RTD" --> n32
    n22["Analog Input 3"] <-- "3-Wire RTD" --> n33
    n34["24VDC Board Input"] --> n15
    n24["Analog Input 1"] --> n15
    n25["Analog Input 2"] --> n15
    n26["Analog Input 3"] --> n15
    n37["Analog Input 4"] --> n15
    n36["Pressure Sensor PN: LPPT25-20-3000H"] <-- "4-20mA" --> n37

    style n1 color:#000000,fill:transparent,stroke:#000000
    style n2 color:#000000,stroke:#000000
    style n3 color:#000000,stroke:#000000
    style n9 stroke:#000000
    style n15 color:#000000,fill:transparent,stroke:#000000
    linkStyle 0,1,2,3 stroke:#2962FF,fill:none
    linkStyle 4,5,9,10,11,12,13,14,16,26 stroke:#D50000,fill:none
```