# ESP32-S3 Pin Mapping Configuration

This document specifies the pin assignment and signal direction/type from the perspective of the ESP32-S3 microcontroller for the 4CRP Rosin Press Smart IO Board.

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
*   **JOY_IN2 (Joystick Output 2)** (GPIO16 / Pin 9): **Input** (Analog input to ADC)

## 7. SSR Switch Outputs
*   **SSR_SIG1 (Chamber Heater)** (GPIO38 / Pin 31): **Output**
*   **SSR_SIG2 (Piston Heater)** (GPIO39 / Pin 32): **Output**
*   **SSR_SIG3 (Filter Brace Heater)** (GPIO40 / Pin 33): **Output**

