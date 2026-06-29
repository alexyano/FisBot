# FisBot — CAD & Mechanical Design

This folder contains all Fusion 360 CAD exports for FisBot's physical chassis, enclosure, and sensor mounts.
All files are exported in `.3mf` format from Fusion 360.

---

## Design Overview

FisBot is built around a tank-drive platform using a metal chassis frame with custom 3D-printed top and bottom shells.
The mechanical design was responsible for housing all electronics, mounting the drive system, and providing access points for sensors.

---

## Files

| File | Description |
|---|---|
| `Fisbot Bottom Platform Feb 18.3mf` | Base platform that mounts to the metal chassis. Houses the Arduino Mega, L298N motor driver, and main wiring harness. |
| `Fisbot Top Shell March 1.3mf` | Top enclosure shell. Provides cover for electronics and mounting surface for sensors and the flashlight. |
| `Top Test removing stuff.3mf` | Iterative test revision of the top shell — material removed to reduce weight and improve airflow for the exhaust fan. |
| `Metal Chassis Side 3D.3mf` | 3D model of the metal side chassis rail used as reference geometry for fitment of printed parts. |
| `Bolt_Part_FISBOT.3mf` | Custom fastener/standoff part designed specifically for FisBot's chassis assembly. |
| `waterlevel sensor.3mf` | Mounting bracket for the water level sensor, positioning it at the correct depth relative to the chassis floor. |

---

## Mechanical System

### Chassis
- Metal side rails form the structural frame of the robot
- Tank-drive configuration with two independently driven track sides
- Bottom platform printed to sit inside the metal frame, providing a flat electronics mounting surface

### Drive System
- Two DC motors driven by an **L298N dual H-bridge motor driver**
- Motors are mechanically coupled to the track system via the chassis rails
- Motor driver receives PWM signals from the Arduino Mega (pins 5 and 6) and direction signals (pins 22–25)
- Power fed directly from 12V battery to the L298N `VS` rail

### Power
- Main supply: 12V battery pack
- 12V rail feeds: L298N motor driver, exhaust fan
- 5V regulated rail from L298N onboard regulator feeds: Arduino Mega
- ESP32 powered independently via USB battery pack to isolate WiFi from motor supply noise

### Enclosure
- Top shell designed to be removable for electronics access
- Ventilation considered for the 4-pin exhaust fan mounted in the rear
- Sensor cutouts/mounts integrated into shell where possible (water level sensor bracket)

---

## Design Iterations

| Revision | Change |
|---|---|
| Bottom Platform Feb 18 | Initial platform layout |
| Top Shell March 1 | Finalised top enclosure with sensor positions |
| Top Test (removing stuff) | Weight reduction and airflow cutouts added |

---

## Tools
- **Fusion 360** — all modelling and assembly
- **Export format:** `.3mf` (preserves units, orientation, and colour)
- **Print material:** PLA (assumed standard FDM)
