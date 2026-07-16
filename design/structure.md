```mermaid
---
config:
  layout: fixed
---
flowchart TB
    n1["Power Entry Module"] --> n2["Emergency Stop Push Button"]
    n2 --> n3["Circuit Breaker"]
    n3 --> n9["Terminal Block VAC"]
    n4["SSR 3"] --> n7["Silicone Heater Filter Brace"]
    n6["SSR 1"] --> n8["Silicone Heater Piston"]
    n9 --> n4 & n5["SSR 2"] & n6 & n11["AC/DC 24V"]
    n5 --> n10["Silicone Heater Chamber"]
    n12["Relay Output 1"] --> n6
    n13["Relay Output 2"] --> n5
    n14["Relay Output 3"] --> n4
    n15["4CRP Rosin Press Controller"] --> n17["Relay Output 2"] & n19["Relay Output 3"] & n16["Relay Output 1"]
    n8 <-->|Temp Sensor| n20["Analog Input 1"]
    n10 <-->|Temp Sensor| n21["Analog Input 2"]
    n7 <-->|Temp Sensor| n22["Analog Input 3"]
    n11 --> n23["24VDC Board Input"]
    n24["Analog Input 1"]
    n25["Analog Input 2"]
    n26["Analog Input 3"]
    n27["DC Motor Driver"]
    n28["Mini Hydraulic Power Pack"]

    n1@{ shape: rect}
    n13@{ shape: rect}
    n14@{ shape: rect}
    n15@{ shape: rect}
    n16@{ shape: rect}
    n17@{ shape: rect}
    n19@{ shape: rect}
    n20@{ shape: rect}
    n21@{ shape: rect}
    n22@{ shape: rect}
    n24@{ shape: rect}
    n25@{ shape: rect}
    n26@{ shape: rect}
    n27@{ shape: rect}
    n28@{ shape: rect}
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
    linkStyle 19 stroke:#D50000,fill:none
```
