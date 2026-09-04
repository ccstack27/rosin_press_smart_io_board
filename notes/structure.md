# 4CRP Rosin Press System Structure

```mermaid
---
config:
  layout: fixed
---
flowchart TB
    n1["Power Entry Module"] --> n2["Emergency Stop Push Button"]
    n2 --> n3["Circuit Breaker PN: 5730-FAZ-D15/1-NA-L-SP-ND"]
    n3 --> n9["Terminal Block VAC PN: 277-3329-ND"]
    n4["SSR 3PN: DR2224D30U"] --> n7["Silicone Heater Filter Brace"]
    n6["SSR 1 PN: DR2224D30U"] --> n8["Silicone Heater Piston"]
    n9 --> n4 & n5["SSR 2 PN: DR2224D30U"] & n6 & n11["AC to DC 24V PN: 1866-3522-ND"]
    n5 --> n10["Silicone Heater Chamber"]
    n12["Relay Output 1"] -- "3-32V" --> n6
    n13["Relay Output 2"] -- "3-32V" --> n5
    n14["Relay Output 3"] -- "3-32V" --> n4
    n15["4CRP Rosin Press Controller"] --> n17["Relay Output 2"] & n19["Relay Output 3"] & n16["Relay Output 1"]
    n15 -- "0V - 5V" --> n27["DC Motor Driver"]
    n11 --> n23["24VDC Board Input"]
    n29["Joystick Paddle PN: GH7881-ND"] -- "0.5V - 4.5V" --> n15
    n30["HMI PN: MT8072iP"] -- ETH --> n15
    n27 --> n28["Mini Hydraulic Power Pack PN: HR080-R103-D45BK4W-160/160-1/8"]
    n8 -- Heat --> n31["PT100 3-Wire Temp Sensor"]
    n20["Analog Input 1"] <-- "4-20mA" --> n31
    n10 -- Heat --> n32["PT100 3-Wire Temp Sensor"]
    n7 -- Heat --> n33["PT100 3-Wire Temp Sensor"]
    n21["Analog Input 2"] <-- "4-20mA" --> n32
    n22["Analog Input 3"] <-- "4-20mA" --> n33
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
    linkStyle 0 stroke:#2962FF,fill:none
    linkStyle 1 stroke:#2962FF,fill:none
    linkStyle 2 stroke:#2962FF,fill:none
    linkStyle 3 stroke:#2962FF,fill:none
    linkStyle 4 stroke:#2962FF,fill:none
    linkStyle 5 stroke:#2962FF,fill:none
    linkStyle 6 stroke:#2962FF,fill:none
    linkStyle 7 stroke:#2962FF,fill:none
    linkStyle 8 stroke:#2962FF,fill:none
    linkStyle 9 stroke:#2962FF,fill:none
    linkStyle 17 stroke:#D50000,fill:none
    linkStyle 27 stroke:#D50000,fill:none
```