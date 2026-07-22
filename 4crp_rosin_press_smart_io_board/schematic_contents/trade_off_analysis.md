# Trade-Off Analysis: Rosin Press Smart IO Board

This document outlines the design decisions and trade-off analyses made during the development of the custom Smart IO Board, updating the historical design considerations to match the final schematic implementation.

---

### 1. Central Controller: Custom MCU vs. Off-The-Shelf PLC

* **The Decision**: The design replaces the previous AutomationDirect CLICK PLUS PLC architecture with a custom industrial-grade ESP32-S3 microcontroller board integrated directly onto the Smart IO Board.
* **Pros**: This approach drastically reduces cabinet clutter, eliminates bulky DIN-rail I/O modules, and allows for a fully custom, centralized control unit that communicates directly with the Weintek touchscreen HMI. It also avoids the cost of purchasing individual PLC expansion modules for analog inputs and relay outputs.
* **Cons & Mitigation**: Replacing the PLC shifts the liability of the control logic from a proven, certified industrial PLC to custom firmware. To mitigate this risk, the firmware must be rigorously tested to match the previous system's safety and timing features. Furthermore, critical hardware safety nets (such as the mains Emergency Stop pushbutton) remain strictly external to the board as physical hardware disconnects.

---

### 2. 120VAC Heater Switching: Internal PCB Relays vs. External Solid-State Relays (SSRs)

* **The Decision**: The Smart IO Board rejects on-board 120VAC switching and internal relays, opting exclusively to output low-voltage DC logic control signals (relay outputs) to command external, panel-mounted 30A solid-state relays (SSRs, Sensata-Crydom DR2224D30U).
* **Pros**: Using external panel-mounted SSRs keeps all high-voltage AC mains components off-board. This eliminates safety-critical creepage and clearance hazards, trace heating, and thermal management concerns on the PCB. It ensures compliance with electrical safety guidelines and improves system serviceability.
* **Cons & Mitigation**: Mounting the SSRs externally inside the enclosure increases cabinet assembly complexity and requires additional wiring. To mitigate this, standard quick-disconnect terminal blocks are utilized for modular SSR control wiring, and the physical safety disconnect functions as a hardwired E-stop that cuts AC mains directly.

---

### 3. Motor Control: Integrated High-Current Driver vs. External Module

* **The Decision**: The board directly integrates a high-current DC motor driver circuit (using a Pololu Jrk G2 24v21 module or a discrete MOSFET H-bridge design) capable of handling a continuous output current of $\ge 20\text{ A}$ and short-term peak currents of up to $80\text{ A}$.
* **Pros**: This simplifies the wiring harness and creates a unified motion control system for the 24VDC HAWE mini hydraulic power pack. Integrating the driver directly onto the PCB allows the microcontroller to directly read joystick inputs and manage speed/direction without external module packages.
* **Cons & Mitigation**: The HAWE pump operations can draw up to 80A peak startup current under heavy 160-bar load, which can cause severe voltage transients and noise on the analog sensor loops. To mitigate this, a higher-power driver (such as the Jrk G2 24v21 or discrete MOSFETs) is selected to provide a safety margin over the prototype, and the PCB layout employs thick copper pours for heatsinking, separate ground planes, and robust transient suppression.

---

### 4. 120V Routing and Quick Disconnects

* **The Decision**: 120VAC routing on the PCB is completely rejected. Only low-voltage control signals (3-32VDC relay outputs) and sensor loops connect to the PCB, while the 120VAC heater power supply lines are routed strictly off-board to terminal blocks and external SSRs.
* **Pros**: Rejects 120VAC on the PCB, satisfying the strict safety rules that prohibit mains voltage on the control board. It prevents high-voltage noise from coupling into the sensitive 24VDC and 4-20mA analog sensor circuits.
* **Cons & Mitigation**: To still achieve the requirement of having the heaters easily removable, heavy-duty quick-disconnect plugs are mounted externally on the enclosure walls. These connect to the off-board solid-state relays, while the low-voltage temperature sensors connect directly to the Smart IO Board through dedicated low-voltage connectors.
