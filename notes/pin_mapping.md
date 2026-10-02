# ESP32-S3 Pin Mapping Configuration

This document specifies the pin assignment and signal direction/type from the perspective of the ESP32-S3 microcontroller for the 4CRP Rosin Press Smart IO Board.

> **Firmware link.** This file is the source of truth for the firmware repo
> (`rosin_press_smart_io_firmware`, sibling folder; GitHub
> `ccstack27/rosin_press_smart_io_firmware`). Its `docs/hardware_interface.md`
> mirrors this table against hardware tag `v1.0.0`. Any pin change here must be
> mirrored there in the same sitting.

## 1. SPI Bus (Shared)
*   **SPI MOSI / SDI** (GPIO1 / Pin 39): **Output** (Master Out Slave In)
*   **SPI MISO / SDO** (GPIO2 / Pin 38): **Input** (Master In Slave Out)
*   **SPI SCLK** (GPIO3 / Pin 15): **Output** (Serial Clock)

## 2. W5500 Ethernet Control Pins
*   **SCSn (Chip Select)** (GPIO4 / Pin 4): **Output**
*   **INTn (Interrupt)** (GPIO36 / Pin 29): **Input** (Interrupt active-low)
*   **RSTn (Reset)** (GPIO35 / Pin 28): **Output** (Reset active-low)

## 3. MAX31865 (x3) Temperature Sensor Control Pins
*   **nCS1 (Chamber CS)** (GPIO5 / Pin 5): **Output**
*   **nCS2 (Piston CS)** (GPIO6 / Pin 6): **Output**
*   **nCS3 (Filter Brace CS)** (GPIO7 / Pin 7): **Output**
*   **nDRDY1 (Chamber Data Ready)** (GPIO8 / Pin 12): **Input**
*   **nDRDY2 (Piston Data Ready)** (GPIO9 / Pin 17): **Input**
*   **nDRDY3 (Filter Brace Data Ready)** (GPIO10 / Pin 18): **Input**

## 4. INA219 Current Monitor I2C Interface
*   **SDA (I2C Data)** (GPIO11 / Pin 19): **Bidirectional** (Open-drain)
*   **SCL (I2C Clock)** (GPIO12 / Pin 20): **Bidirectional** (Usually output, but bidirectional to allow slave clock stretching)

## 5. DRV8701ERGET DC Motor Driver Pins
*   **SO (Current Sense Analog)** (GPIO13 / Pin 21): **Input** (Analog input to ADC)
*   **EN (Enable)** (GPIO14 / Pin 22): **Output**
*   **nFAULT (Fault)** (GPIO21 / Pin 23): **Input**
*   **nSLEEP (Sleep)** (GPIO47 / Pin 24): **Output**
*   **PH (Phase/Direction)** (GPIO48 / Pin 25): **Output**
*   **SNSOUT (Sense Comparator)** (GPIO41 / Pin 34): **Input**
## 6. Joystick Interface Pins
*   **JOY_IN1 (Joystick Output 1)** (GPIO15 / Pin 8): **Input** (Analog input to ADC)
*   **JOY_IN2 (Joystick Output 2)** (GPIO16 / Pin 9): **Input** (Analog input to ADC). Unused by firmware since 2026-10-02: only JOY_IN1 controls the pump, and the harness may leave J6.4 unconnected.

## 7. Heater Switch Outputs
Formerly "SSR Switch Outputs". The heaters changed from 120VAC switched by external Crydom DR2224D30U SSRs to 24VDC switched on-board by three low-side MOSFET channels rated 10A each (see `notes/heater_switch_circuit.md`). GPIO assignments are unchanged, and the `SSR_SIG` net names are retained so the schematic, netlist and HMI register map stay consistent.
*   **SSR_SIG1 (Chamber Heater)** (GPIO38 / Pin 31): **Output**
*   **SSR_SIG2 (Piston Heater)** (GPIO39 / Pin 32): **Output**
*   **SSR_SIG3 (Filter Brace Heater)** (GPIO40 / Pin 33): **Output**

## 8. Status Indicator LEDs
Both LEDs are driven low-side: the anode sits on +3V3 through a 330R series resistor and the GPIO sinks the current, so a **logic LOW lights the LED**.
*   **STAT_LED1 (D15)** (GPIO42 / Pin 35): **Output** (Active-low)
*   **STAT_LED2 (D16)** (GPIO45 / Pin 26): **Output** (Active-low)

## 9. Spare GPIO Header (J7 - Do Not Populate)
Six uncommitted GPIOs are routed to the J7 expansion header behind D17, an eight-line ESD array. J7 is laid out as a footprint only and is marked DNP in the current revision; the pins are unassigned in firmware and free for future use.
*   **SPARE1** (GPIO17 / Pin 10): **Unassigned** (J7 pin 1)
*   **SPARE2** (GPIO18 / Pin 11): **Unassigned** (J7 pin 2)
*   **SPARE3** (GPIO19 / Pin 13): **Unassigned** (J7 pin 3)
*   **SPARE4** (GPIO20 / Pin 14): **Unassigned** (J7 pin 4)
*   **SPARE5** (GPIO37 / Pin 30): **Unassigned** (J7 pin 5)
*   **SPARE6** (GPIO46 / Pin 16): **Unassigned** (J7 pin 6)

Note that GPIO19 and GPIO20 are the ESP32-S3's native USB D- and D+ pins, and GPIO46 is a strapping pin sampled at reset. Both constraints apply if these spares are ever populated.

J7 carries the six GPIOs only, with **no power or ground pins**. For an off-board signal, take GND from TP11 or J6.3 and +3V3 from TP4. +5V reaches a connector only at J6.1, the joystick supply behind polyfuse F2. A dry-contact input (for example the pump motor thermal switch, if it is ever monitored) needs just a GPIO with internal pull-up plus GND. Candidate for Rev B: add +3V3 and GND pins to J7.

