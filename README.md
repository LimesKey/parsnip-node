# parsnip-node

**A rugged Meshtastic LoRa node with a 1 W radio, dual-band GNSS and two 21700 cells on a
60 × 130 mm board.**

<p align="center">
  <picture>
    <source srcset="lib/img/render-spin.avif" type="image/avif">
    <img src="lib/img/render-spin.jpg" alt="parsnip-node v2 on a turntable: E-Ink module on the front, two 21700 cells on the back" width="540">
  </picture>
  <br><sub>Blender render (<a href="code/render/">code/render</a>) with two 21700 cells and the optional WeAct 3.7" E-Ink module on M2 standoffs under a clear top plate. The display mount is a mock-up, not part of the board yet (<a href="docs/display-mount.md">display-mount.md</a>).</sub>
</p>

<p align="center">
  ESP32-S3 · E22P-915M30S, 30 dBm · NEO-F10N, L1 + L5 · 2S 21700, MAX17320 BMS · USB-C PD in and out · 4 layers, KiCad
</p>

A self-contained Meshtastic node for outdoor use in Canada. An ESP32-S3 runs the mesh
firmware, an Ebyte E22P-915M30S (SX1262 + PA) transmits up to 30 dBm (1 W) at 915 MHz,
and a u-blox NEO-F10N receives GNSS on L1 and L5. Two 21700 Li-ion cells in series power
it and charge over USB-C PD or solar.

The aim is a node that non-technical people can use without a phone. The runtime target is
1 to 3 days with the receiver always on (not yet measured on v2). The USB-C, antenna,
solar, I2C, SPI expansion and LED ports have ESD or surge protection.

## Status (December 2026)

> [!NOTE]
> v2 has not been built yet, so nothing on this page is tested on hardware. v1 (single
> 18650, XIAO ESP32-C6, 55 × 100 mm) was built and field-tested; photos are at the
> [bottom](#v1-in-the-field).

- [x] Schematic complete, ERC 0 errors
- [x] Layout: 478 footprints placed, fully routed, DRC 0 errors
- [ ] Prototype run: 5 assembled boards from PCBWay (being quoted)
- [ ] Bring-up: PD controller image, rails, RF
- [ ] Meshtastic variant for this board
- [ ] Display mount and enclosure

The design log is in [JOURNAL.md](JOURNAL.md).

## Features

| Block | Implementation |
| --- | --- |
| Host | ESP32-S3-WROOM-1U-N16R8 (16 MB flash, 8 MB octal PSRAM), U.FL 2.4 GHz antenna. The footprint is the WROOM-1 land pattern, so the PCB-antenna module also fits. |
| LoRa | E22P-915M30S, 915 MHz, up to 30 dBm, SMA. An antenna-detect FET inhibits TX when no antenna is attached. |
| GNSS | NEO-F10N, L1 + L5 (NEO-M9N footprint-compatible fallback). Active antenna on SMA or U.FL, switched bias-tee, dual-band SAW, 6 dB pi pad. Coin-cell backup for hot starts. |
| Battery | 2S 21700 Li-ion in SMD holders on the back. MAX17320 fuel gauge, protection and cell balancing. |
| Charger | BQ25798 buck-boost NVDC charger with dual-input power mux (USB-C or solar). Regulated ~7-8.4 V system rail. |
| USB-C | TPS25751 PD controller. Sinks 5, 9 or 15 V at 3 A (45 W); sources 5 or 9 V at 3 A (27 W) from the cells. Its configuration lives in an EEPROM that is flashed once ([code/pd-config](code/pd-config/README.md)). TPD8S300 OVP/ESD on CC/SBU, liquid detection. USB 2.0 full speed to the ESP32-S3. |
| Rails | Two LM61460 low-EMI bucks (5 V, 3.3 V), synchronised 180° out of phase at 2 MHz. TPS25947-family eFuses on the 5 V and GNSS rails. |
| Sensors | LSM6DSV16X 6-axis IMU, QMC6309 magnetometer. |
| I/O | 16-pin GPIO expander header (TCAL9539), Qwiic and 2.54 mm I2C ports, SPI expansion, E-Ink header, 2 × WS2816B RGB LEDs plus an external LED port, debug UART. |
| Board | 60 × 130 mm, 4 layers, 1.6 mm, ENIG, black mask. |

All charger and battery-path parts are rated for 4S (caps 25 V minimum, mostly 50 V) even
though the pack is 2S.

## Architecture

<table>
  <tr>
    <td align="center" width="50%">
      <a href="lib/img/schematic-block-diagram.png"><img src="lib/img/schematic-block-diagram.png" alt="Block diagram" width="420"></a>
      <br><sub><b>Block diagram</b></sub>
    </td>
    <td align="center" width="50%">
      <a href="lib/img/schematic-power-tree.png"><img src="lib/img/schematic-power-tree.png" alt="Power tree" width="420"></a>
      <br><sub><b>Power tree</b></sub>
    </td>
  </tr>
</table>

Power flows cells → fuse → MAX17320 protection FETs → BQ25798 → **VSYS** (regulated,
not raw battery) → the 3.3 V and 5 V bucks. The 5 V rail feeds the E22P, the LED port and
the GNSS antenna bias. The GNSS module gets its own LDO and eFuse off 5 V. USB-C (through
the PD controller) and solar each have their own FET path into the charger, and the
first valid input wins.

## Schematic

The full schematic is [parsnip-schematic.pdf](parsnip-schematic.pdf) (12 pages: cover,
block diagram, power tree, then the circuit sheets). Click a page for full size.

To compare the two antenna paths, open the [LoRa front end](https://ecadforge.app/?url=https%3A%2F%2Fgithub.com%2FLimesKey%2Fparsnip-node%2Fblob%2Fmain%2Flora.kicad_sch&view=schematic) and
[GNSS antenna circuit](https://ecadforge.app/?url=https%3A%2F%2Fgithub.com%2FLimesKey%2Fparsnip-node%2Fblob%2Fmain%2Fgnss.kicad_sch&view=schematic) in separate browser tabs.

<table>
  <tr>
    <td align="center" width="33%">
      <a href="lib/img/schematic-mcu.png"><img src="lib/img/schematic-mcu.png" alt="ESP32-S3 MCU schematic" width="300"></a>
      <br><sub><b>ESP32-S3 MCU</b></sub>
    </td>
    <td align="center" width="33%">
      <a href="lib/img/schematic-lora.png"><img src="lib/img/schematic-lora.png" alt="LoRa front end schematic" width="300"></a>
      <br><sub><b>LoRa (E22P-915M30S)</b></sub>
    </td>
    <td align="center" width="33%">
      <a href="lib/img/schematic-gnss.png"><img src="lib/img/schematic-gnss.png" alt="GNSS and active antenna schematic" width="300"></a>
      <br><sub><b>GNSS (NEO-F10N)</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <a href="lib/img/schematic-rails.png"><img src="lib/img/schematic-rails.png" alt="5 V and 3.3 V buck regulators schematic" width="300"></a>
      <br><sub><b>5 V / 3.3 V bucks</b></sub>
    </td>
    <td align="center" width="33%">
      <a href="lib/img/schematic-charger.png"><img src="lib/img/schematic-charger.png" alt="Charger and power path schematic" width="300"></a>
      <br><sub><b>Charger / power path</b></sub>
    </td>
    <td align="center" width="33%">
      <a href="lib/img/schematic-bms.png"><img src="lib/img/schematic-bms.png" alt="BMS schematic" width="300"></a>
      <br><sub><b>BMS (MAX17320)</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="33%">
      <a href="lib/img/schematic-usb.png"><img src="lib/img/schematic-usb.png" alt="USB-C PD schematic" width="300"></a>
      <br><sub><b>USB-C / PD</b></sub>
    </td>
    <td align="center" width="33%">
      <a href="lib/img/schematic-peripherals.png"><img src="lib/img/schematic-peripherals.png" alt="Peripherals schematic" width="300"></a>
      <br><sub><b>Peripherals</b></sub>
    </td>
    <td align="center" width="33%">
      <a href="lib/img/schematic-connectors.png"><img src="lib/img/schematic-connectors.png" alt="Connectors schematic" width="300"></a>
      <br><sub><b>Connectors</b></sub>
    </td>
  </tr>
</table>

## PCB

<table>
  <tr>
    <td align="center" width="50%">
      <a href="lib/img/render-iso.png"><picture><source srcset="lib/img/render-iso.avif" type="image/avif"><img src="lib/img/render-iso.png" alt="PCB render, front at an angle" width="400"></picture></a>
      <br><sub><b>Front</b></sub>
    </td>
    <td align="center" width="50%">
      <a href="lib/img/render-iso-back.png"><picture><source srcset="lib/img/render-iso-back.avif" type="image/avif"><img src="lib/img/render-iso-back.png" alt="PCB render, back at an angle" width="400"></picture></a>
      <br><sub><b>Back</b></sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <a href="lib/img/render-top.png"><picture><source srcset="lib/img/render-top.avif" type="image/avif"><img src="lib/img/render-top.png" alt="PCB render, top" width="250"></picture></a>
      <br><sub><b>Top</b></sub>
    </td>
    <td align="center" width="50%">
      <a href="lib/img/render-bottom.png"><picture><source srcset="lib/img/render-bottom.avif" type="image/avif"><img src="lib/img/render-bottom.png" alt="PCB render, bottom" width="250"></picture></a>
      <br><sub><b>Bottom (21700 holders)</b></sub>
    </td>
  </tr>
</table>

- 60 × 130 mm, 4 layers, 1.6 mm total, 1 oz copper on all layers, ENIG
- Stackup (JLCPCB `JLC041611-7628` equivalent): F.Cu / 0.203 mm prepreg (εr 4.4) / In1 /
  1.03 mm core / In2 / 0.203 mm prepreg / B.Cu
- In1 is a solid GND reference for all RF. RF lines are 0.306 mm on F.Cu, 49 to 53 Ω
  field-solved with mask, mostly CPWG with GND via fences well under λ/20
- ~2100 vias (0.3 mm and 0.2 mm drill), most of them GND stitching
- The cell holders take most of the back, so everything above them is single-sided

## Building one

> [!WARNING]
> This is an uncertified prototype. The E22P transmits up to 30 dBm (1 W): keep transmit
> power and antenna gain within your local rules (ISED RSS-247 in Canada, FCC Part 15 in
> the US). The board holds two Li-ion cells in series; use two cells of the same model,
> bought together and at a similar charge.

| Item | Notes | Price |
| --- | --- | --- |
| PCB + assembly | [BOM](production/parsnip-bom.csv); 4 layers, impedance-controlled stackup | being quoted |
| 2 × Samsung 58E 21700 cells | [18650batterystore.com](https://www.18650batterystore.com/products/samsung-58e-21700-battery) | $40 CAD |
| 915 MHz antenna, SMA | TX stays off until one is attached | |
| Active GNSS antenna, L1 + L5, SMA | Powered by the board's switched bias-tee | |
| 2.4 GHz antenna, U.FL | For the ESP32-S3-WROOM-1U | |
| MS621FE rechargeable coin cell | GNSS backup. Solder tabs, not reflowable: fitted by hand after assembly | |
| WeAct 3.7" E-Ink module, 240 × 416 (optional) | [AliExpress](https://www.aliexpress.com/item/1005009712001279.html) | $25 CAD |

The USB-C PD controller starts in a safe mode with charging and output off until its
EEPROM holds a configuration, so first power has to come from the cells.
[code/pd-config](code/pd-config/README.md) explains how to generate and flash that image
(TI's licence keeps the image itself out of this repo).

Production files (Gerbers, BOM, pick-and-place) are in [production/](production/). They are
the 2026-11-18 set and predate the latest board changes; they will be re-exported and
tagged as a release when the prototype order is placed.

Datasheets for every IC, module and connector are in
[docs/datasheets/](docs/datasheets/), sources in
[SOURCES.md](docs/datasheets/SOURCES.md).

## ESP32-S3 GPIO map

GPIO numbers are ESP32-S3 GPIO, not module pins. Reference designators can change during
layout; the schematic is authoritative.

<details>
<summary><b>Show the pin map and I2C addresses</b></summary>

#### LoRa: E22P-915M30S

| Signal | GPIO |
| --- | --- |
| NSS | 10 |
| SCK | 12 |
| MOSI | 11 |
| MISO | 13 |
| BUSY | 14 |
| DIO1 | 4 |
| NRST | 40 |
| EN | 41 |

T/R switching comes from the module's DIO2 (`setDio2AsRfSwitch(true)`), not a GPIO.

#### GNSS: NEO-F10N

| Signal | GPIO |
| --- | --- |
| TXD (to host RX, UART1) | 1 |
| RXD (from host TX, UART1) | 2 |
| TIMEPULSE | 3 |
| EXTINT | 48 |

The module's I2C/SPI pins reach the host I2C bus only through solder jumpers, for the
NEO-M9N fallback. The F10N uses UART only.

#### Other

| Function | GPIO |
| --- | --- |
| I2C SDA / SCL (host bus) | 8 / 9 |
| I2C IRQ (PD controller, fuel gauge, GPIO expander) | 7 |
| E-Ink header: BUSY / RESET / D/C / CS | 5 / 6 / 18 / 17 |
| SPI expansion header CS | 38 |
| USB D- / D+ | 19 / 20 |
| UART0 TX / RX (debug header) | 43 / 44 |
| 32.768 kHz RTC crystal | 15 / 16 |
| BOOT | 0 |
| eFuse power-good: 5 V / GNSS 3.3 V | 39 / 42 |
| EMI sync clock gate | 47 |
| RGB LED data (via 5 V level shifter) | 46 |
| 5 V buck disable (high = off) | 21 |
| Octal PSRAM (reserved) | 35 / 36 / 37 |
| VDD_SPI strap (not connected) | 45 |

#### I2C addresses

| Bus | Device | Address |
| --- | --- | --- |
| Host (GPIO 8/9) | TPS25751 USB-PD controller | 0x20 |
| Host | MAX17320 fuel gauge | 0x36, 0x0B |
| Host | LSM6DSV16X IMU | 0x6A |
| Host | TCAL9539 GPIO expander | 0x74 |
| Host | QMC6309 magnetometer | 0x7C |
| PMIC (owned by the TPS25751) | BQ25798 charger | 0x6B |
| PMIC | M24512 EEPROM (PD config) | 0x50 |

</details>

## Firmware

The target is Meshtastic, from a fork tracked as the `firmware` submodule
([LimesKey/firmware](https://github.com/LimesKey/firmware)). The fork holds only the v1
(ESP32-C6) variant so far; the v2 variant, with the pin map above and the PA control lines,
gets written during bring-up. The GNSS is on UART1, which stock Meshtastic supports. The
radio hardware could also run MeshCore, but there is no port.

```bash
git clone --recurse-submodules https://github.com/LimesKey/parsnip-node.git
```

## Repository layout

| Path | Contents |
| --- | --- |
| `parsnip.kicad_pro` | KiCad project (KiCad 10.99 nightly format; stable 10.0 cannot open it) |
| `*.kicad_sch` | Schematic sheets: seven top-level sheets plus five sub-sheets under the MCU page |
| `parsnip.kicad_pcb` | Board |
| `parsnip-schematic.pdf` | The whole schematic as a 12-page PDF |
| `lib/` | Project symbols, footprints, 3D models and README images. The ESP32-S3-WROOM-1U model is Espressif's ([espressif/kicad-libraries](https://github.com/espressif/kicad-libraries), CC BY-SA 4.0) |
| `production/` | Gerbers, BOM, pick-and-place (the pre-order set, see [Building one](#building-one)) |
| `firmware/` | Meshtastic fork (submodule) |
| `code/pd-config/` | TPS25751 PD configuration and its one-time EEPROM flasher |
| `code/render/` | Blender scripts for the README renders |
| `code/3d/` | Generator for the J14 header's 3D model |
| `code/claude/` | Board settings for the KiCad review scripts (`pcb-skills` submodule) |
| `docs/datasheets/` | Datasheets for every IC, module and connector |
| `docs/fab/` | Fab notes, costing and order logs |
| `docs/DESIGN-INTENT.md` | The requirements the design is checked against |
| `docs/TODO.md` | Open work |
| `JOURNAL.md` | Design log |
| `v1/` | The previous single-cell board and its GNSS test code |

## v1 in the field

<table>
  <tr>
    <td align="center" width="33%">
      <img src="docs/img/pcb-front-table.avif" alt="Assembled v1 board on the bench" width="260">
      <br><sub><b>Assembled board</b></sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/img/pcb-outside.avif" alt="v1 during outdoor testing, front" width="260">
      <br><sub><b>Outdoor testing</b></sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/img/pcb-outside-back.avif" alt="v1 during outdoor testing, back" width="260">
      <br><sub><b>Outdoor testing, back</b></sub>
    </td>
  </tr>
</table>

## License

[CC BY-NC-SA 4.0](LICENSE)
