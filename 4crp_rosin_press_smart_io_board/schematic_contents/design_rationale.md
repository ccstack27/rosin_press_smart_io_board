# Design Rationale: 4CRP Rosin Press Smart IO Board

### 1. Project Objective and System Architecture
The primary objective of the Smart IO Board is to completely replace the existing off-the-shelf AutomationDirect CLICK PLUS PLC and serve as the centralized, custom "brain" for the 4CRP Rosin Press. By transitioning from a bulky DIN-rail PLC architecture to a custom PCB, the design will consolidate field wiring, reduce cabinet clutter, and directly manage the machine's thermal control, hydraulic motion, and user interface systems.

### 2. Core Microcontroller and Communications
Because the board replaces the PLC, it will be built around a robust, industrial-grade **ESP32-S3 board** as the core microcontroller (MCU). This MCU will handle all digital logic, process sensor data, and manage communications with the external Weintek MT8072iP touchscreen HMI. The software will be written to support the system's automated functions, including pressure gain timing, auto-retract, and temperature control.

### 3. Power Management and Strict Isolation
The board design focuses exclusively on low-voltage 24VDC control logic and signal distribution. There is **no 120VAC routing on the PCB**. The board will only output low-voltage logic control signals to the Solid State Relays (SSRs). Since the SSRs are completely external and not integrated on the board, there is absolutely no VAC (high-voltage AC) on the PCB. We will not implement integration of SSRs directly on the PCB because of the limited availability of 30A SSRs that have a PCB footprint, as most of them are designed for external use. While SSRs are integrated into the Smart IO Board's overall control system, they will be mounted outside the PCB itself but within the same enclosure. This eliminates high-voltage creepage and clearance hazards, thermal management concerns, and safety-critical issues on the board. All high-voltage AC mains components (including the IEC320-C14 power entry, 15A circuit breaker, 24VDC MEAN WELL power supply, external SSRs, and the emergency stop button) remain strictly off-board.

### 4. Thermal Control and Heater Zones
The extraction process relies on three custom silicone heater zones: the Chamber (125W), the Piston (20W), and the Filter Brace (30W). These zones collectively draw 175W (approx. 1.46A) at 120VAC. To switch these loads, the project will not integrate power relays or SMD solid-state relays (SSRs) on the PCB. Instead, the board will only send low-level logic control signals (typically 5V or 24V DC logic level outputs) to external, panel-mounted industrial SSRs that perform the actual 120VAC switching off-board. Temperature monitoring from each zone is done via PT100 3-wire sensors routed to the board's low-voltage analog inputs.

### 5. Integrated Motion Control
Instead of using an external module, the Smart IO Board will directly integrate the logic and functionality of the Pololu JRK G2 motor controller. This integration allows the MCU to directly read the analog input from the Grayhill Hall-effect joystick paddle and drive the 24VDC HAWE mini hydraulic power pack, effectively bridging the operator's speed demands with automated pressure control.

### 6. Analog Sensor Conditioning
To replace the PLC's analog input modules, the board will incorporate custom analog front-end circuitry. This includes dedicated RTD-to-digital converters to process the 3-wire PT100 temperature sensors natively, as well as loop receivers to accurately read the industry-standard 4-20 mA signal coming from the AchieVe 3000 psig pressure transmitter. Incorporating these directly onto the PCB ensures high-resolution data acquisition while eliminating the need for expensive external signal conditioners.

