# BLE LED/Switch: Zephyr v4.5.0 on nRF52840 DK

A BLE peripheral with a Battery Service (mocked level) and a custom LED/Switch service, a UART shell for
debugging and hardware emulation, ztest unit tests, and a Python app that validates the device over BLE.

## Repository layout

```
west.yml        west manifest: pins Zephyr v4.5.0 and the modules this app needs
env.sh          `source env.sh` before any west command
app/            firmware application
app/tests/unit  ztest unit tests (native_sim + on-target)
tools/          Python BLE validator, validation runner, report generator
```

This repository is the manifest repository of a west workspace. Everything (SDK, Python venv, Zephyr) lives
inside the workspace folder; nothing is installed system-wide.

```
<workspace>/
  .venv/            Python venv
  .west/            west state
  zephyr/ modules/  fetched by west update
  zephyr-sdk/       Zephyr SDK (arm-zephyr-eabi only)
  ble-led-switch/   this repository
```

## Setting up a workspace

Host prerequisites: Python 3.10+, git, CMake 3.20+, Ninja, SEGGER J-Link software (for flashing), and for the
BLE validator a Linux host with BlueZ and a Bluetooth adapter. The 64-bit `native_sim` target needs only the
host gcc.

```sh
mkdir ws && cd ws
python3 -m venv .venv && source .venv/bin/activate
pip install west

west init -m <repo-url> .          # clones this repo into ./ble-led-switch
west update                        # Zephyr v4.5.0 + allow-listed modules only

pip install -r zephyr/scripts/requirements-base.txt \
            -r zephyr/scripts/requirements-build-test.txt \
            -r zephyr/scripts/requirements-run-test.txt \
            -r ble-led-switch/tools/requirements.txt

# SDK into the workspace. setup.sh registers a CMake package under $HOME/.cmake;
# the throwaway HOME keeps that inside the workspace (env.sh sets ZEPHYR_SDK_INSTALL_DIR instead).
mkdir -p .home && HOME=$PWD/.home west sdk install -d $PWD/zephyr-sdk -t arm-zephyr-eabi -H

source ble-led-switch/env.sh
```

The Zephyr version needs Zephyr SDK 1.0.1 (`zephyr/SDK_VERSION`); `west sdk install` picks that up.

## Firmware

| Service | Characteristic | UUID | Props | Value |
|---|---|---|---|---|
| Battery (0x180F) | Battery Level (0x2A19) | std | read/notify | mocked: 100 %, −1 % every 10 s, wraps |
| LED/Switch `8e7f1a20-4b2c-4d6e-9a10-3c5b7d9e0f00` | `led` | `8e7f1a21-…` | write | 1 byte: 1 = LED1 on, 0 = off, other → ATT error 0x13 |
| | `switch` | `8e7f1a22-…` | read + notify | 1 byte: 1 = Button 1 pressed |

The names "led" and "switch" are exposed as Characteristic User Description descriptors.
Advertised name: `Zephyr LED-SW`.

All commands below are run from the repository folder after `source env.sh`.

```sh
west build -b nrf52840dk/nrf52840 -d build app
west flash -d build -r jlink
```

## UART shell (/dev/ttyACM0, 115200)

Logs show every BLE event (`led <- 1`, `switch -> 1 (notify)`, connects and so on). Hardware emulation:

```
hw led [on|off]                        show/drive LED0
hw sw  [press|release|toggle|physical] emulate SW0 (emulated value overrides the
                                       real button until `hw sw physical`)
hw batt [<0-100>|auto|hold]            show/set mocked battery, pause/resume drain
```

## Unit tests

```sh
west twister -T app/tests -p native_sim/native/64 -O twister-out           # host
west twister -T app/tests -p nrf52840dk/nrf52840 --device-testing \
     --device-serial /dev/ttyACM0 --west-runner jlink -O twister-out-hw      # on target
```

Tests call the GATT attribute callbacks directly and intercept `bt_gatt_notify_cb()` with the linker's
`--wrap` option (see `app/tests/unit/CMakeLists.txt`). They cover the service layout, properties and names, LED
write (valid, bad value, bad length, offset), switch read, switch notify on change only, emulation overriding
the physical switch, and the battery mock.

## Python validator

```sh
python tools/ble_validate.py --port /dev/ttyACM0            # automated, shell cross-checks
python tools/ble_validate.py --port /dev/ttyACM0 --manual   # + press the real button
python tools/ble_validate.py --interactive                  # REPL: led 0|1, sw, batt
```

## Validation report

```sh
python tools/run_validation.py            # --manual to also press SW0, --no-hw for host-only
```

This runs every stage (environment, chip ID over J-Link, clean build, unit tests on the host and on the board, flash
with boot log, BLE validation with UART cross-checks). Evidence goes to `validation/<timestamp>/` (not tracked),
with `report.html` generated from it by `tools/validation_report.py`.
