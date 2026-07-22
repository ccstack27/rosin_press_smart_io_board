# Project Design: Rosin Press Smart IO Board

### System Overview
The Smart IO Board is a custom-designed printed circuit board engineered to act as the centralized controller for the Rosin Press. The design completely replaces the machine's previous off-the-shelf programmable logic controller architecture. Mounted inside a custom mounting enclosure, the board consolidates low-voltage system logic and interfaces directly with external components, such as heaters, sensors, and power units, using quick-disconnect terminal blocks to ensure modularity and ease of maintenance.

### Central Processing and Communications
At the core of the design is an industrial-grade microcontroller board that manages all control logic, sensor data processing, automated extraction sequences, and safety interlocks. The board interfaces with the machine operator via a touchscreen human-machine interface. The interface connects directly to the controller board and communicates over serial and network lines to control automated functions, such as pressure gain timing, auto-retract sequences, and temperature adjustments.

### Thermal Control and Solid-State Relay Interface
The board operates exclusively on low-voltage logic and signal levels. To switch the heating zones safely, the board outputs low-voltage logic control signals to command external, panel-mounted solid-state relays. All high-voltage mains delivery remains off-board to eliminate voltage hazards, simplify thermal dissipation, and comply with safety regulations. Temperature monitoring from each zone is done via temperature sensors routed to external transmitters that convert the readings to noise-immune current loop signals sent back to the board.

### Motion Control
The board directly integrates a high current motor driver circuit to control the brushed motor of the mini hydraulic power pack. The driver accepts an analog speed control signal from the microcontroller, which implements a firmware deadband around the neutral position to prevent motor drift or jitter. This bridges the operator speed inputs read from a Hall effect joystick paddle with automated speed and pressure controls, allowing the system to handle motor startup and stall currents under heavy hydraulic loads.

### Analog Front-End and Sensor Interface
To replace the programmable logic controller's bulky analog input modules, the board is designed with custom current loop receiver channels. These channels read inputs from the pressure transmitter and the external temperature transmitters. Each receiver channel includes protection and conditioning circuitry, featuring resettable fuses to protect the shunt resistors from overcurrent, low-pass filters to attenuate high-frequency noise, and transient voltage suppression and clamping diodes to protect the microcontroller analog-to-digital converter inputs from overvoltage spikes.

### Safety and System Boundaries
To maintain regulatory compliance and safety, all high-energy mains delivery and critical safety circuits remain strictly off-board. These external components include the power entry module, circuit breaker, main power supply, emergency stop pushbutton, solid-state relays, and the hydraulic power pack. The emergency stop pushbutton functions as a physical hardware disconnect that interrupts the entire power supply by cutting power directly from the mains. For logic-level protection, the motor's internal thermal switch is monitored by the microcontroller to trigger an immediate shutdown of the motor driver if an overheat condition occurs.
