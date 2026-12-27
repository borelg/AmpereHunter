# Firmware (Zephyr)

**Status:** speed test only. It reads every INA228 conversion, about 11,900 per second, and streams them over USB. Ranges, logic inputs and calibration are not included yet; use the [bench program](../docs/autorange-design.md#bench-test) for now. **Not tested on real hardware.**

## Build

Install [Zephyr's requirements](https://docs.zephyrproject.org/latest/develop/getting_started/index.html) and SDK 1.0.1. Then, in an empty folder outside this repository:

```
mkdir manifest && sed 's/path: firmware/path: manifest/' <repository>/firmware/west.yml > manifest/west.yml
west init -l manifest && west update --narrow -o=--depth=1
pip install -r zephyr/scripts/requirements-base.txt
ZEPHYR_BASE=$PWD/zephyr west build -b rp2040_zero -d <repository>/firmware/build <repository>/firmware
```

To install it, hold BOOT while connecting the RP2040-Zero, then copy `build/zephyr/zephyr.uf2` to the drive that appears. GitHub also builds this file on every change to a pull request: open the run and download **firmware**.

## Data format

Send any character to start. Each sample is a little-endian 32-bit word: a 12-bit counter above the signed 20-bit shunt reading, in steps of 312.5 nV. A gap in the counter means lost samples.

## Test

`npm run firmware` in [`sim/emulator`](../sim/emulator) runs the compiled file on an emulated RP2040 and compares every sample with the simulated sensor.

| Emulated for 10 s | Result |
|---|---|
| Samples lost, repeated or wrong | 0 of 119,056 |
| Processor in use | 21 % |
| Processor three times slower, for 1 s | none lost |

- **The sensor is read by our own interrupt routine.** Zephyr's I2C driver lost nothing either, but used 100 % of the processor.
- **The bus speed is corrected in the board overlay.** Zephyr 4.4 would run it at 1.8 MHz instead of 1 MHz.
- **To confirm on hardware:** the INA228's ALERT pin must release by itself after each conversion. The datasheet suggests this in Figure 7-6 but does not specify it.
