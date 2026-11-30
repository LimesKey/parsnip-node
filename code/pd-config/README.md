# TPS25751 (U5) configuration image

U5's straps (ADCIN1 = PD_LDO_3V3 -> decode 7, ADCIN2 = GND -> decode 0) select
**SafeMode, I2C index #1 (0x20)** (TPS25751 datasheet SLVSH93A Table 8-6, p45). In
SafeMode the sink path stays off and PD stays disabled until a configuration loads,
either from U21 (M24512, 0x50 on I2C_PMIC) or pushed by a host. U21 ships blank, so on
a fresh board USB-C neither charges nor sources: **first power has to come from the
cells**, and this folder is how U21 gets its image.

| File | What | In git |
| --- | --- | --- |
| `parsnip.json` | The tool project (questionnaire answers + every register). Re-import it to regenerate. | yes |
| `decode.py` | Decodes a `.json` or `.bin` back into named fields; `--bq` prints the BQ25798 transaction table; `--set` edits fields by name. | yes |
| `test_decode.py` | Self-check of the parsers (`python3 test_decode.py`). | yes |
| `fetch-ti-assets.sh` | Fetches the TI register XML that `decode.py` reads. | yes |
| `flasher/flasher.ino` | One-time ESP32-S3 loader + U21 writer. | yes |
| `image/` | Tool output: `*_lowRegion.bin/.c`, `*_fullFlash.bin/.c`, `*_raw.json`, `*_vif.xml`. | **no** |
| `ti/` | TI register XML. | **no** |
| `flasher/pd_image.h` | `xxd` of the two images. | **no** |

**Licence.** The tool is under TI's *Application Customization Tool Source and Binary
Code Internal Use License* (SRAS 2714, accepted 2026-11-29 with the separate TI firmware
licence). It allows internal use only and grants no right to distribute the Licensed
Materials or use them in production without a separate TI agreement. The images embed
TI's patch firmware, and this repo is public, so `image/`, `ti/` and `pd_image.h` are
gitignored and the README tells you how to regenerate them. `parsnip.json` is settings
data only.

## How it was generated

- Tool: **USBCPD Application Customization Tool v2.0.2** (TI Gallery, web), user guide
  SLUUDH4. Device **TPS25751** (not TPS25751A: U5 is TPS25751DREFR and an A image carries
  a different ROM patch). Base firmware **TPS2X7XX_F809.11.66**. Generated 2026-11-29.
- Driven with Patchright. Steps to regenerate:
  1. Open <https://dev.ti.com/gallery/view/USBPD/USBCPD_Application_Customization_Tool/ver/2.0.2/>,
     accept both licences, pick **TPS25751**.
  2. **Import Settings** -> `parsnip.json` -> tick **Include Advanced Configuration data
     from imported file** (without it only the questionnaire comes back and the IO Config
     fixes below are lost) -> Import File.
  3. **Export Settings** -> file name `parsnip` -> **Export All**. Unzip into `image/`.
  4. Check it: `python3 decode.py image/parsnip_TPS25751_F8091166_lowRegion.bin --diff parsnip.json`
     must show only fields the JSON doesn't carry (all `(new)`), and `--bq` must report
     `42 I2C events (record 0x62 says 42)`.
- How `parsnip.json` was made: the questionnaire answers below, then Advanced
  Configuration, then these IO Config edits (the custom dropdowns don't take scripted
  clicks, so they were applied to the export and re-imported):

  ```sh
  python3 decode.py EXPORT.json --out parsnip_edit.json \
    --set "0x5C:GPIO 1:GPIO Mapped Event=0" --set "0x5C:GPIO 1:Output Enable=0" \
    --set "0x5C:GPIO 6:GPIO Mapped Event=0" --set "0x5C:GPIO 6:Output Enable=0" \
    --set "0x5C:GPIO 7:GPIO Mapped Event=0" --set "0x5C:GPIO 7:Output Enable=0" \
    --set "0x5C:GPIO 2:GPIO Mapped Event=155" \
    --set "0x5C:GPIO 3:GPIO Mapped Event=33" --set "0x5C:GPIO 3:Output Enable=0" \
    --set "0x5C:GPIO 3:Interrupt Enable=1" \
    --set "0x5C:GPIO 11:Output Enable=0"
  ```

  Re-exporting after the import gave an empty `--diff` against `parsnip_edit.json`, so the
  tool kept every edit.

### Image layout (read off the tool's output; TI does not document it)

- `lowRegion.bin` (14 336 B) is what PBMs loads. Its app-config records start at 0x9A, each
  one `0F <reg> 00 <len-1> <data>`. After them comes a 16-bit lookup table, then the I2C
  controller event table: `<event> <op> <idx> <payload>`, op `0x6n` = write of n bytes
  (register, then data big-endian).
- `fullFlash.bin` (31 744 B) is what goes in U21: a 2 KiB header whose first word
  (0x00000800) points at a copy of `lowRegion` at 0x800. The decoder gives identical output
  for both files.

## Settings that differ from the tool defaults

The board fact column was checked with `knet.py parsnip-merged.net around ...` on
2026-11-29.

### Questionnaire

| # | Question | Default | Set | Why | Source |
| --- | --- | --- | --- | --- | --- |
| 1 | Configuration | DRP + BQ + 5 V DCDC | same | Matches the board. VBUS -> U5 PPHV -> Q7/Q8 (ACDRV1) -> U8 VBUS, +5V on PP5V. | knet U5, Q7, Q8 |
| 2 | Max source power | 100 W | **27 W** (5 V/3 A, 9 V/3 A) | OTG must stay inside what 2S can supply. 27 W / ~0.9 eff = 30 W = 5 A at 5.9 V (2.95 V/cell). 30 W needs 5 A at 6.5 V and 36 W needs it at 7.8 V, which a 2S pack can't hold through its discharge. PD power rules: PDP 27 W = 5 V/3 A + 9 V/3 A. | BQ25798 IOTG_BAT 4.8-5.3 A (Electrical Characteristics), TODO "OTG 30-40 W" |
| 3 | Sink power | 100 W | **45 W** (5/9/15 V at 3 A) | Charge at 2.66 A x 8.4 V = 22 W plus system covers it with margin. 15 V -> 8.4 V buck is efficient. 20 V adds nothing, because the 3 A input limit binds first. | DESIGN-INTENT charge 2.66 A |
| 4 | Preferred power role | Sink | Sink (unchanged) | See Open question 3. | |
| 5 | USB speed | unanswered | **USB 2** | D+/D- go to the ESP32-S3 USB (FS). | CLAUDE.md, USB topology |
| 6 | Data role | DRP | **Device (UFP)** | The ESP32-S3 is USB device-only. Accept DR_Swap to UFP, refuse to DFP. | CLAUDE.md "NVMe ... device-only" |
| 7 | BC1.2 | No | No (unchanged) | BC1.2 scrapped. GPIO4/5 are the liquid-detect LD1/LD2, not D+/D-. | CLAUDE.md Settled, knet U5.26/27 |
| 8 | Liquid detection | No | **Yes** | Q1-Q4 + R28-R31 (100k up / 1M down) on SBU1/2 is TI's circuit. IO Config fixed below. | ds 9.2.2.2 Fig 9-9, Table 9-3 (p52) |
| 9/10 | VID / PID | - | TI 0x0451 / 0x0000 | No USB-IF VID. | Open question 9 |
| 11 | Charger | - | **BQ2579x** (U8 BQ25798 at 0x6B) | | knet i2c |
| 12 | IINDPM above contract | 0 % | 0 % (unchanged) | A sink must not draw more than the contract. | USB PD |
| 13 | VINDPM below contract | 5 % | 5 % (unchanged) | | |
| 14 | VREG | 0 | **8.40 V** | Same as BQ25798 POR for 2S (PROG R58 8.2k), so the image changes nothing. | BQ25798 Table 7-1/7-2 |
| 15 | ICHG | 0 | **1.00 A** | POR default. Slow-charge value is Open question 4. | same |
| 16 | ITERM | 0 | **0.20 A** | POR default. | BQ25798 REG0x09 |
| 17 | IPRECHG | 0 | **0.12 A** | POR default. | BQ25798 REG0x08 |

### Registers (as decoded from the final image)

| Register / field | Value | Why | Source |
| --- | --- | --- | --- |
| 0x27 PP3 Config (bits 18:16) | **4h = bi-directional** | PPHV has to sink (charging) and source (OTG) through the same Q7/Q8 path. **1h, as written in CLAUDE.md "Settled", is source-only and would disable USB charging.** The settled point (PPHV *can* source) holds; the value has to be 4h. | TRM SLVUCR8B p28; knet Q7/Q8/U8 |
| 0x27 PP1 Config | 1h source | PP5V = +5V; used for VCONN. | TRM p28 |
| 0x28 TypeC state machine | 2h DRP | | TRM p30 |
| 0x28 USB Communication Capable | 1 | Q5 | TRM p30 |
| 0x29 Initiate Swap to Sink / to UFP | 1 / 1 | Q4 / Q6 | TRM p31 |
| 0x29 Process Swap to DFP | 0 | Q6: never become USB host | TRM p31 |
| 0x32 Source PDOs | 2: 5 V/3 A, 9 V/3 A, both on **PP3** (BQ OTG) | Q2. PDO1 comes from the BQ, not PP5V: Open question 2. | TRM 3.2.17 |
| 0x33 Sink PDOs | 3: 5 V/3 A, 9 V/3 A, 15 V/3 A | Q3 | |
| 0x37 Auto-negotiate | 5-15 V, max 3 A | Q3 | |
| 0x5C GPIO10 | **I2C1s_IRQ (I2Ct_IRQ), open-drain**, internal pull-up | Shares I2C_HOST_IRQ with U7 ALRT and U17 INT (R20 10k). The tool already sets OD; confirmed in the image. | knet U5.10; TODO |
| 0x5C GPIO1, GPIO6, GPIO7 | **event Disable, output off** (tool preset: liquid_detected 157, nmos 156, pmos 155, push-pull) | All three are **tied to GND** on this board. Driving one high would short U5's output. | knet U5.6/36/37 |
| 0x5C GPIO2 | **event 155 liquid_pmos_control**, output | GPIO2 drives all four Q1-Q4 gates: TI's 1-GPIO circuit (Fig 9-9). That figure keeps "GPIOx", the PMOS line of the 2-GPIO Fig 9-8. | ds p52; TRM Table 5-6 (p92-94) |
| 0x5C GPIO3 | **event 33 fault_input_event_port1**, input, interrupt on (tool default: push-pull output) | GPIO3 = TPD8S300A FLT (open-drain, R27 100k to PD_LDO_3V3, which U5 powers even in dead battery). Low = Type-C error recovery. | knet R27/U4.9; TRM Table 5-6 |
| 0x5C GPIO11 | output off (default: on) | Tied to GND. | knet U5.13 |
| 0x5C GPIO4/5 | Pin to ADC | LD1/LD2 sense SBU via R28-R31 | Q8 preset |
| 0x16 mask: Liquid Detection | 1 | Host sees liquid events on I2C_HOST_IRQ | Q8 preset |
| 0x98 Liquid detection | enabled, corrosion mitigation on, thresholds from the tool | Thresholds are for TI's 100k/1M parts, which the board uses. | ds Table 9-3 |

Tool-derived records that only show up in the `.bin` (`decode.py IMAGE --changed`): 0x2B PD
3.2, 0x47 Discover Identity (UFP, USB2), 0x55, 0x56, 0x62 (42 I2C events), 0x64 BQ at
0x6B, 0x95 BQ25798 scaling. 0x77 Source PDP stays 0x7F (127 W). That's harmless: 0x42
"Support Source Extended Message" is 0, so Source_Capabilities_Extended is never sent.

## BQ25798: what the image does and what it can't

`python3 decode.py image/parsnip_TPS25751_F8091166_lowRegion.bin --bq` lists all 42
transactions TI's firmware sends to U8 over I2C_PMIC. The event IDs aren't documented
(the TRM lists GPIO events only). The meanings below are inferred from what each block
writes.

| Event | Writes | Reading |
| --- | --- | --- |
| 0x7B (boot) | REG0x10 = 00 **watchdog off**; REG0x11 = 00 **AUTO_INDET_EN = 0**; REG0x14 = 9C; REG0x12 = 00; precharge/ITERM/VREG/ICHG from Q14-17; REG0x0F = 82 (EN_CHG = 0); VOTG 5.14 V, IOTG 0.92 A | Covers both TODO items (watchdog, AUTO_INDET_EN). |
| 0x95 / 0x91 | REG0x0F = A2 / 82 | Charge enable / disable around a sink contract |
| 0x94 / 0x93 | VINDPM / IINDPM = max-code placeholder | Filled from the contract using record 0x95 |
| 0x7F / 0x82 | VOTG / IOTG placeholder | Filled from the source contract |
| 0x80 / 0x90 | REG0x12 = 40 / 00 | EN_OTG on / off |
| 0x96 | OTG off, EN_CHG = 0, VINDPM 3.6 V, **IINDPM 100 mA** | Detach |
| 0x24, 0x5C | OTG off, EN_CHG = 0, REG0x14 = 9C, REG0x11 = 00 | Error / reset recovery |

REG0x14 = 0x9C means SFET_PRESENT = 1 (Q11 is fitted, needed for ship mode), IBAT_REG = 11b
(**OTG battery-current regulation off**), EN_IINDPM = 1, **EN_EXTILIM = 0** (the
ILIM_HIZ clamp, R54/R55 = 3.17 A, is ignored). REG0x10 = 00 also sets VAC_OVP = 26 V and
VBUS_BACKUP = 40 %. (BQ25798 SLUSDV2C Tables 7-26 to 7-30.)

**The image never writes REG0x13**, and that is a firmware job:

- **EN_ACDRV1 for OTG.** Both ACFET pairs are fitted, so EN_OTG does not start the
  converter until EN_ACDRV1 = 1 (BQ25798 Table 7-8, p36). EN_ACDRV1 is cleared only by
  POR (not by the watchdog or REG_RST) and by the BQ itself when VAC2 (solar) wins the mux.
  So after boot, and after any solar takeover, the host sends 4CC `I2Cw` to 0x6B REG0x13.
  **Do it read-modify-write (`I2Cr` first): bit 5 is PWM_FREQ.** A blind 0x40 sets
  1.5 MHz, which L1 (2.2 uH) must never see (TODO). Expect 0x20 | 0x40 = 0x60.
- **Solar-only charging.** Boot and detach write EN_CHG = 0, and detach sets IINDPM to
  100 mA. With only the panel present nothing re-enables charging, so the host has to set
  EN_CHG and IINDPM itself (solar is an afterthought per DESIGN-INTENT).
- **Dead battery.** 0x27 "Dead Battery Auto Clear" = 0 as the tool set it (its parameters
  would live in 0x95). After a dead-battery boot, the host sends `DBfg` (TRM p84) so U5
  stops running from VBUS and can PR_Swap again.

## Flashing

**JP6 must be on A** (pads 1-2, the default bridge): WC goes through RN1 10k to GND and
U21 is writable. B (pad 3) puts WC on R38 10k to PD_LDO_3V3 = write-protected. Move it
to B afterwards if you want the image locked.

### With the ESP32-S3 (normal path)

1. Power from the cells, **no USB-C attached** (the board has to come up without U5, and a
   USB attach during flashing upsets the sequence: SLUUDH4 6.2).
2. ```sh
   cd code/pd-config/flasher
   xxd -i -n low_region ../image/parsnip_TPS25751_F8091166_lowRegion.bin >  pd_image.h
   xxd -i -n full_flash ../image/parsnip_TPS25751_F8091166_fullFlash.bin >> pd_image.h
   arduino-cli compile --fqbn esp32:esp32:esp32s3 . && arduino-cli upload -p /dev/ttyACM0 --fqbn esp32:esp32:esp32s3 .
   ```
   (Compiled clean 2026-11-29 on esp32 core 3.3.11; not yet run on hardware.)
3. Serial monitor at 115200. The sketch:
   - reads MODE (0x03). If `PTCH` it waits for INT_EVENT1.ReadyForPatch, sends **PBMs**
     (size, patch address 0x30, 5 s timeout), bursts lowRegion to 0x30 in 64-byte writes,
     then **PBMc** and checks DevicePatch/AppConfig status (TRM p76-79, Fig 5-1). MODE
     must then read `APP `.
   - dumps BQ25798 0x0F-0x14, 0x06, 0x01, 0x03 through **I2Cr** (U5 is the only path
     to U8). Expect 0x10 = 00, 0x11 = 00, 0x14 = 9C, and 0x13 bit 5 = 1.
   - on `y`: **FLad** 0, **FLwd** the fullFlash image in 32-byte pages, **FLvy**, then a
     full **FLrd** read-back compare (TRM p81-82). The read-back is the real check. FLvy's
     address argument isn't specified, so it tries the region pointer (0x800) and 0 and
     prints both.
4. Power-cycle everything (cells and USB) and run the sketch again. MODE must read `APP `
   straight away, with no PBMs: that proves U5 booted from U21.

### Fallback: external programmer on J8

J8 (PD_I2C DEBUG, DNP 1x4 2.54 mm) taps I2C_PMIC through 0R links: pin 1 GND (R34),
pin 2 SCL (R32), pin 3 SDA (R33), pin 4 PD_LDO_3V3. Fit a header, power the board so U5
is up (pull-ups R36/R37 2.2k and U21 run from PD_LDO_3V3), and write `fullFlash.bin` raw
to a 24C512 at 0x50 from address 0. Use a **3.3 V** programmer and **don't drive pin 4**:
it's U5's LDO output, so use it only as the reference or sense. U5 is also an I2C
controller on this bus, so do it while U5 sits in `PTCH` (blank U21, after its boot-time
EEPROM probe); nothing else talks on I2C_PMIC then. Verify by reading back, then
power-cycle as in step 4.

### Verify on the bench after flashing

- `MODE` = `APP ` with no host action. Read 0x27 (PP3 = 4) and 0x5C over I2C_HOST and
  compare with `decode.py`.
- Liquid detect: scope GPIO2 (Q1-Q4 gates) through a detection cycle. It should
  alternate SBU pull-up and pull-down.
- 5 V and 9 V sink contracts from a PD charger, and 15 V from a 45 W+ one.
- OTG into a phone **after** the host sets EN_ACDRV1. Expect no VBUS without it.

## Open questions (not guessed; decide or bench-verify)

1. **Source cap 27 W vs 30-40 W.** TODO says 30-40 W. 27 W is the largest preset that
   holds 5 A of battery current down to ~2.95 V/cell, and TI's boot write disables
   IBAT_REG anyway, so nothing on the BQ side enforces a battery limit in OTG (the
   MAX17320 is the backstop). Raise it only with a pack-voltage floor for full OTG power.
2. **5 V source from PP3 (BQ OTG) or PP5V.** The tool puts PDO1 on PP3. TODO budgets
   "PP5V 3 A" against U15, which assumes PP5V. Moving PDO1 to PP5V (0x32 Power Path for
   PDO 1 = 0) would make plain 5 V OTG work without the BQ or EN_ACDRV1, at the cost of
   U15's current budget.
3. **Preferred power role = Sink** (tool default). A DRP phone will tend to charge the
   node, not the other way round. If the node should act as a power bank by default,
   pick Source or No preference.
4. **Charge VREG/ICHG.** Kept at the hardware POR values (8.40 V / 1.0 A). The slow-charge
   operating point (DESIGN-INTENT) is still undecided.
5. **EN_EXTILIM = 0** (TI boot write) drops the 3.17 A ILIM_HIZ hardware clamp. The
   contract caps IINDPM at <= 3 A, so it's probably fine, but the clamp no longer backs it up.
6. **Event IDs are inferred** from content (table above). Confirm 0x7B runs at boot with
   the flasher's BQ dump on first bring-up.
7. **Sink min required power = 65 W** (0x37, tool default) against 45 W of sink PDOs, with
   "No Capability Mismatch" = 1. Probably harmless. Confirm a 5 V-only charger still
   gets a contract.
8. **Single-GPIO liquid control polarity/idle state.** Fig 9-9 doesn't say which event
   drives the shared line. Mapped to pmos_control (155) from the figure; scope it.
9. **VID 0x0451 / PID 0x0000** (TI defaults). Fine for a non-certified build; USB-IF
   certification needs your own VID.
10. **TPD8S300A FLT at power-up.** If it glitches low while PD_LDO_3V3 ramps, GPIO3
    (fault_input) forces one Type-C error recovery: harmless but visible. Scope once.
