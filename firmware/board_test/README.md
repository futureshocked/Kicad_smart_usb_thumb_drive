# Board self-test firmware

A single MicroPython file for the first power-up of an assembled Smart USB Thumb Drive. It checks every part the RP2040 can reach, then shows live temperature, voltage and current readings.

This firmware was written from the schematic in this repository and has not yet been run on an assembled board. If something doesn't behave as described here, please report it.

## What it checks

1. **RP2040, crystal, flash and USB.** If you can load MicroPython and get a REPL, these are working. The script also writes a 4 KB file to the W25Q128 flash (U503), reads it back and deletes it.
2. **LEDs.** D801, D802 and D803 (GP16, GP17, GP18) light one after another, twice. This is a visual check, so watch for all three.
3. **I2C bus.** Scans I2C0 (SDA on GP4, SCL on GP5) and expects four devices:

   | Address | Part | Notes |
   |---|---|---|
   | 0x3C | DS701 OLED (SSD1306, 128x32) | |
   | 0x40 | U702 INA226 | Storage port J102, shunt R108 |
   | 0x41 | U703 INA226 | RP2040 port J101, shunt R107 |
   | 0x48 | U701 TMP119 | |

4. **TMP119.** Reads the device ID (0x2117) and checks that the temperature is plausible.
5. **INA226 x2.** Reads the manufacturer and die IDs, then the bus voltage and current through each 2 mΩ shunt.
6. **Power-detect inputs.** GP24 (storage port) and GP25 (RP2040 port) read each port's VBUS through a 100K/150K divider. The script checks that each pin agrees with the voltage its INA226 measures.

It does not test the storage side. The USB2244 bridge, the eMMC and the AT24CS04 EEPROM work without the RP2040. To test them, plug into J102 and check that your computer sees a USB mass storage device.

## Reading the results

| Indicator | Meaning |
|---|---|
| D801 (GP16) blinking | The script is running |
| D802 (GP17) on | All checks passed |
| D803 (GP18) on | At least one check failed |
| OLED | PASS or FAIL summary for 3 seconds, then live readings |
| USB serial console | Full report, one line per check, then live readings every second |

The live display shows four lines: temperature, the RP2040 port's voltage and current, the storage port's voltage and current, and the overall result.

A missing I2C address usually means a solder problem on that part, or the wrong part fitted. An empty scan points to the bus itself: check R506 and R507 (the 4.7K pull-ups) and the SDA and SCL traces.

## Installing

1. Download the MicroPython UF2 for the Raspberry Pi Pico from https://micropython.org/download/RPI_PICO/. This board uses the same RP2040 and a compatible flash chip, so the Pico build works.
2. Short the two pins of J501 (USB_BOOT) and plug a cable into J101, the RP2040's USB port. Remove the short once the board is connected. The board appears as a drive called RPI-RP2.
3. Copy the UF2 onto RPI-RP2. The board restarts running MicroPython.
4. Open Thonny, choose *MicroPython (Raspberry Pi Pico)* as the interpreter, and open `main.py` from this folder.
5. To run it once, click Run. To run it at every power-up, use *File > Save as... > Raspberry Pi Pico* and save it as `main.py`.

Once `main.py` is on the board, the test runs whenever the RP2040 has power, including when only the storage port J102 is plugged in. In that case the OLED and LEDs give you the result, since there is no serial console.

To get back to the REPL after saving it as `main.py`, click Stop in Thonny.

## Expected readings

- The port you're plugged into should read close to 5 V on its INA226. A port with nothing plugged in reads close to 0 V, and its power-detect pin reads low.
- The current reading on the powered port shows how much the board draws through it.
- The temperature should be near room temperature, a few degrees above once the board has warmed up.
