# Kicad_smart_usb_thumb_drive
This repository contains the KiCad project from the course, exactly as I desinged the board during the recordings. For details, go to https://connect.techexplorations.com/so/smart-usb-thumb-drive-with-kicad.

## Firmware

[firmware/board_test](firmware/board_test) contains a MicroPython self-test for an assembled board. It checks the RP2040, flash, LEDs, OLED, temperature sensor and both current sensors, and reports the results on the OLED, the LEDs and the USB serial console.
