# Smart USB Thumb Drive: RP2040 board self-test
#
# MicroPython firmware for a first power-up of an assembled board.
# It checks everything the RP2040 can reach, shows the results on the
# OLED and the three LEDs, prints them to the USB serial console, and
# then shows live temperature, voltage and current readings.
#
# Pin and address assignments come from the KiCad project in this
# repository (schematic sheets rp2040, sensors, gpio, oring_power).
#
# Save this file to the board as main.py to run it at every power-up,
# or run it directly from Thonny. See README.md for details.

from machine import Pin, I2C
import framebuf
import os
import time

# ---------------------------------------------------------------- pins
PIN_LED_A = 16          # D801 via R801, active high: heartbeat
PIN_LED_B = 17          # D802 via R802, active high: all tests passed
PIN_LED_C = 18          # D803 via R803, active high: a test failed
PIN_I2C0_SDA = 4        # OLED, TMP119, both INA226
PIN_I2C0_SCL = 5
PIN_VBUS_STORAGE = 24   # 100K/150K divider from VBUS_STORAGE (J102)
PIN_VBUS_MCU = 25       # 100K/150K divider from VBUS_MCU (J101)

# ------------------------------------------------------- I2C addresses
ADDR_INA_STORAGE = 0x40  # U702: A1=GND, A0=GND, shunt R108, port J102
ADDR_INA_MCU = 0x41      # U703: A1=GND, A0=VS,  shunt R107, port J101
ADDR_TMP119 = 0x48       # U701: ADD0=GND
ADDR_OLED = 0x3C         # DS701, SSD1306 128x32

SHUNT_OHMS = 0.002       # R107 and R108, 2 milliohm

TMP119_DEVICE_ID = 0x2117
INA226_MANUFACTURER_ID = 0x5449  # "TI"
INA226_DIE_ID = 0x2260


# ------------------------------------------------- minimal OLED driver
class OLED(framebuf.FrameBuffer):
    """Just enough SSD1306 to print four lines of text on a 128x32 panel."""

    def __init__(self, i2c, addr=ADDR_OLED, width=128, height=32):
        self.i2c = i2c
        self.addr = addr
        self.width = width
        self.height = height
        self.buf = bytearray(width * height // 8)
        super().__init__(self.buf, width, height, framebuf.MONO_VLSB)
        for c in (
            0xAE,               # display off
            0xD5, 0x80,         # clock divide
            0xA8, height - 1,   # multiplex ratio
            0xD3, 0x00,         # display offset
            0x40,               # start line 0
            0x8D, 0x14,         # charge pump on
            0x20, 0x00,         # horizontal addressing
            0xA1,               # segment remap
            0xC8,               # COM scan direction
            0xDA, 0x02,         # COM pins for 128x32
            0x81, 0x8F,         # contrast
            0xD9, 0xF1,         # pre-charge
            0xDB, 0x40,         # VCOMH level
            0xA4,               # follow RAM
            0xA6,               # normal (not inverted)
            0xAF,               # display on
        ):
            self._cmd(c)

    def _cmd(self, c):
        self.i2c.writeto(self.addr, bytes((0x80, c)))

    def show(self):
        for c in (0x21, 0, self.width - 1, 0x22, 0, self.height // 8 - 1):
            self._cmd(c)
        self.i2c.writeto(self.addr, b"\x40" + self.buf)

    def lines(self, *rows):
        self.fill(0)
        for i, row in enumerate(rows[:4]):
            self.text(row[:16], 0, i * 8)
        self.show()


# ------------------------------------------------------------- helpers
def read_u16(i2c, addr, reg):
    hi, lo = i2c.readfrom_mem(addr, reg, 2)
    return (hi << 8) | lo


def read_s16(i2c, addr, reg):
    v = read_u16(i2c, addr, reg)
    return v - 0x10000 if v & 0x8000 else v


def tmp119_celsius(i2c):
    return read_s16(i2c, ADDR_TMP119, 0x00) * 0.0078125


def ina226_setup(i2c, addr):
    # Continuous shunt and bus conversion, 1.1 ms each, 16-sample average.
    i2c.writeto_mem(addr, 0x00, bytes((0x45, 0x27)))


def ina226_read(i2c, addr):
    """Return (bus volts, amps) measured after the shunt."""
    volts = read_u16(i2c, addr, 0x02) * 0.00125
    amps = read_s16(i2c, addr, 0x01) * 0.0000025 / SHUNT_OHMS
    return volts, amps


class Results:
    def __init__(self):
        self.items = []

    def add(self, name, ok, detail=""):
        self.items.append((name, ok, detail))
        print("[{}] {:<14} {}".format("PASS" if ok else "FAIL", name, detail))

    @property
    def passed(self):
        return sum(1 for _, ok, _ in self.items if ok)

    @property
    def failed(self):
        return [name for name, ok, _ in self.items if not ok]


# --------------------------------------------------------------- tests
def test_leds(leds):
    # Walk each LED twice so you can confirm all three by eye.
    for _ in range(2):
        for led in leds:
            led.on()
            time.sleep_ms(200)
            led.off()


def test_flash(results):
    # Running this file at all proves the W25Q128 can be read.
    # This also proves it can be written and read back.
    name = "selftest.tmp"
    pattern = bytes((i * 7 + 3) & 0xFF for i in range(4096))
    try:
        with open(name, "wb") as f:
            f.write(pattern)
        with open(name, "rb") as f:
            ok = f.read() == pattern
        os.remove(name)
        st = os.statvfs("/")
        results.add("Flash R/W", ok, "{} KB free".format(st[0] * st[3] // 1024))
    except OSError as e:
        results.add("Flash R/W", False, repr(e))


def test_i2c_scan(i2c, results):
    expected = {
        ADDR_INA_STORAGE: "INA226 U702",
        ADDR_INA_MCU: "INA226 U703",
        ADDR_TMP119: "TMP119 U701",
        ADDR_OLED: "OLED DS701",
    }
    try:
        found = set(i2c.scan())
    except OSError as e:
        results.add("I2C scan", False, repr(e))
        return set()
    missing = [expected[a] for a in sorted(expected) if a not in found]
    extra = [hex(a) for a in sorted(found) if a not in expected]
    detail = "found " + ", ".join(hex(a) for a in sorted(found))
    if missing:
        detail += "; missing " + ", ".join(missing)
    if extra:
        detail += "; unexpected " + ", ".join(extra)
    results.add("I2C scan", not missing, detail)
    return found


def test_tmp119(i2c, results):
    try:
        dev_id = read_u16(i2c, ADDR_TMP119, 0x0F)
        temp = tmp119_celsius(i2c)
    except OSError as e:
        results.add("TMP119", False, repr(e))
        return
    ok = dev_id == TMP119_DEVICE_ID and -20.0 < temp < 85.0
    results.add("TMP119", ok, "id 0x{:04X}, {:.2f} C".format(dev_id, temp))


def test_ina226(i2c, results, addr, label):
    try:
        mfr = read_u16(i2c, addr, 0xFE)
        die = read_u16(i2c, addr, 0xFF)
        ina226_setup(i2c, addr)
        time.sleep_ms(60)
        volts, amps = ina226_read(i2c, addr)
    except OSError as e:
        results.add(label, False, repr(e))
        return None
    ok = mfr == INA226_MANUFACTURER_ID and die == INA226_DIE_ID
    results.add(label, ok, "{:.3f} V, {:.1f} mA".format(volts, amps * 1000))
    return volts


def test_power_detect(results, pin_no, label, ina_volts):
    # The GPIO reads the port's VBUS through a 100K/150K divider
    # (5 V in gives 3.0 V at the pin). It should agree with the INA226.
    high = Pin(pin_no, Pin.IN).value() == 1
    if ina_volts is None:
        results.add(label, False, "no INA226 reading to compare")
        return
    powered = ina_volts > 4.0
    results.add(
        label,
        high == powered,
        "GP{} {}, INA226 {:.2f} V".format(pin_no, "high" if high else "low", ina_volts),
    )


# ---------------------------------------------------------------- main
def main():
    led_a = Pin(PIN_LED_A, Pin.OUT, value=0)
    led_b = Pin(PIN_LED_B, Pin.OUT, value=0)
    led_c = Pin(PIN_LED_C, Pin.OUT, value=0)
    i2c = I2C(0, sda=Pin(PIN_I2C0_SDA), scl=Pin(PIN_I2C0_SCL), freq=100_000)
    results = Results()

    print("\nSmart USB Thumb Drive board self-test")
    print("-" * 40)

    test_leds((led_a, led_b, led_c))
    test_flash(results)
    found = test_i2c_scan(i2c, results)

    oled = None
    if ADDR_OLED in found:
        try:
            oled = OLED(i2c)
            oled.lines("Smart USB Drive", "Self-test...")
            results.add("OLED init", True)
        except OSError as e:
            results.add("OLED init", False, repr(e))
            oled = None

    test_tmp119(i2c, results)
    v_sto = test_ina226(i2c, results, ADDR_INA_STORAGE, "INA226 STO")
    v_mcu = test_ina226(i2c, results, ADDR_INA_MCU, "INA226 MCU")
    test_power_detect(results, PIN_VBUS_STORAGE, "VBUS det J102", v_sto)
    test_power_detect(results, PIN_VBUS_MCU, "VBUS det J101", v_mcu)

    total = len(results.items)
    all_ok = not results.failed
    print("-" * 40)
    print("{} of {} passed".format(results.passed, total))
    if not all_ok:
        print("Failed: " + ", ".join(results.failed))
    led_b.value(all_ok)
    led_c.value(not all_ok)

    if oled:
        if all_ok:
            oled.lines("SELF-TEST PASS", "{}/{} checks".format(results.passed, total))
        else:
            oled.lines("SELF-TEST FAIL", "{}/{} passed".format(results.passed, total),
                       results.failed[0], *results.failed[1:2])
        time.sleep(3)

    # Live readings until power is removed or Thonny stops the script.
    print("\nLive readings (Ctrl+C to stop)")
    while True:
        led_a.toggle()
        rows = []
        try:
            rows.append("T {:.2f} C".format(tmp119_celsius(i2c)))
        except OSError:
            rows.append("T --")
        for addr, tag in ((ADDR_INA_MCU, "MCU"), (ADDR_INA_STORAGE, "STO")):
            try:
                v, a = ina226_read(i2c, addr)
                rows.append("{} {:.2f}V {:.0f}mA".format(tag, v, a * 1000))
            except OSError:
                rows.append(tag + " --")
        rows.append("PASS" if all_ok else "FAIL {}/{}".format(results.passed, total))
        print(" | ".join(rows))
        if oled:
            try:
                oled.lines(*rows)
            except OSError:
                pass
        time.sleep(1)


main()
