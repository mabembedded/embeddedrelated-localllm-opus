#!/usr/bin/env python3
"""
Exercise and validate the "Zephyr LED-SW" BLE peripheral.

With --port the UART shell is used to cross-check every BLE action:
  * BLE write "led"   -> shell "hw led" must report the new state
  * shell "hw sw ..." -> BLE "switch" read + notification must follow
  * shell "hw batt N" -> BLE Battery Level must read N
Without --port the switch is tested manually: you press SW0 on the kit.

Examples:
  python tools/ble_validate.py --port /dev/ttyACM0
  python tools/ble_validate.py --manual
  python tools/ble_validate.py --port /dev/ttyACM0 --interactive
"""
import argparse
import asyncio
import re
import json
import sys
import threading
import time

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError

DEVICE_NAME = "Zephyr LED-SW"

BAS_UUID = "0000180f-0000-1000-8000-00805f9b34fb"
BATTERY_LEVEL_UUID = "00002a19-0000-1000-8000-00805f9b34fb"
CUD_UUID = "00002901-0000-1000-8000-00805f9b34fb"

LED_SVC_UUID = "8e7f1a20-4b2c-4d6e-9a10-3c5b7d9e0f00"
LED_UUID = "8e7f1a21-4b2c-4d6e-9a10-3c5b7d9e0f00"
SWITCH_UUID = "8e7f1a22-4b2c-4d6e-9a10-3c5b7d9e0f00"

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
PROMPT = "ble:~$ "


class Trace:
    """Timestamped record of BLE-central actions, shell traffic and checks."""

    def __init__(self):
        self.t0 = time.time()
        self.events = []  # (t, source, text)
        self.lock = threading.Lock()

    def add(self, source, text):
        with self.lock:
            self.events.append((time.time(), source, text))


TRACE = Trace()


def ble(text):
    TRACE.add("ble", text)


class Shell:
    """Driver for the firmware's UART shell; records everything it sees."""

    def __init__(self, port, baud=115200):
        import serial  # imported lazily so --manual works without pyserial

        self.ser = serial.Serial(port, baud, timeout=0.05)
        self.rx = ""          # everything received, ANSI stripped
        self.last_tx = None
        self.cv = threading.Condition()
        self.running = True
        self.thread = threading.Thread(target=self._reader, daemon=True)
        self.thread.start()
        self.cmd("")  # flush any partial line

    def _reader(self):
        raw = ""
        while self.running:
            data = self.ser.read(512)
            if not data:
                continue
            raw += data.decode(errors="replace")
            *lines, raw = raw.split("\n")
            with self.cv:
                for ln in lines:
                    ln = ANSI.sub("", ln).replace("\r", "")
                    self.rx += ln + "\n"
                    while ln.startswith(PROMPT):
                        ln = ln[len(PROMPT):]
                    ln = ln.strip()
                    # command echoes are already recorded as uart-tx
                    if ln and not (ln.startswith("hw ") and self.last_tx == ln):
                        TRACE.add("uart-rx", ln)
                self.cv.notify_all()

    def cmd(self, line, timeout=2.0):
        with self.cv:
            start = len(self.rx)
        if line:
            TRACE.add("uart-tx", line)
            self.last_tx = line
        self.ser.write((line + "\r\n").encode())
        end = time.monotonic() + timeout
        with self.cv:
            while time.monotonic() < end:
                if line and re.search(r"\w+=\d+", self.rx[start:]):
                    break
                self.cv.wait(0.05)
        time.sleep(0.1)  # let trailing log lines arrive
        with self.cv:
            return self.rx[start:]

    def value(self, line, key):
        m = re.search(rf"{key}=(\d+)", self.cmd(line))
        if not m:
            raise RuntimeError(f"no '{key}=' in reply to '{line}'")
        return int(m.group(1))

    def close(self):
        time.sleep(0.5)
        self.running = False
        self.thread.join()
        self.ser.close()


class Results:
    def __init__(self):
        self.passed = self.failed = 0
        self.section = ""
        self.checks = []

    def begin(self, name):
        self.section = name
        print(f"\n[{name}]")

    def check(self, cond, what):
        cond = bool(cond)
        self.checks.append({"section": self.section, "check": what, "pass": cond,
                            "t": time.time()})
        TRACE.add("check", f"{'PASS' if cond else 'FAIL'}  {what}")
        if cond:
            self.passed += 1
            print(f"  PASS  {what}")
        else:
            self.failed += 1
            print(f"  FAIL  {what}")
        return cond


async def find_device(name, timeout):
    print(f"Scanning for '{name}' ...")
    ble(f"scan for '{name}'")
    dev = await BleakScanner.find_device_by_name(name, timeout=timeout)
    if dev is None:
        sys.exit(f"Device '{name}' not found")
    print(f"Found {dev.address}")
    ble(f"found {dev.address}")
    return dev


async def read_cud(client, char):
    for d in char.descriptors:
        if d.uuid == CUD_UUID:
            v = bytes(await client.read_gatt_descriptor(d.handle)).decode()
            ble(f"read CUD of {char.uuid[:8]} -> '{v}'")
            return v
    return None


READING = {"active": False}


async def rd(client, uuid, label):
    READING["active"] = True
    try:
        v = (await client.read_gatt_char(uuid))[0]
    finally:
        READING["active"] = False
    ble(f"read {label} -> {v}")
    return v


async def wr(client, uuid, value, label):
    ble(f"write {label} <- {value}")
    await client.write_gatt_char(uuid, bytes([value]), response=True)
    ble(f"write {label} <- {value}: ok")


def drain(queue):
    """BlueZ echoes GATT *reads* through the notify callback; discard them."""
    while not queue.empty():
        ble(f"discard read echo {queue.get_nowait()}")


async def wait_for(queue, timeout=3.0):
    try:
        return await asyncio.wait_for(queue.get(), timeout)
    except asyncio.TimeoutError:
        ble("no notification (timeout)")
        return None


def gatt_table(client):
    table = []
    for svc in client.services:
        table.append({"handle": svc.handle, "type": "service", "uuid": svc.uuid,
                      "description": svc.description})
        for ch in svc.characteristics:
            table.append({"handle": ch.handle, "type": "characteristic", "uuid": ch.uuid,
                          "description": ch.description, "properties": ch.properties})
            for d in ch.descriptors:
                table.append({"handle": d.handle, "type": "descriptor", "uuid": d.uuid,
                              "description": d.description})
    return table


async def validate(args):
    r = Results()
    info = {}
    shell = Shell(args.port) if args.port else None
    if shell:
        shell.cmd("hw sw release")  # known starting state, emulation on

    dev = await find_device(args.name, args.scan_timeout)
    info["address"] = dev.address
    async with BleakClient(dev) as client:
        print("Connected")
        ble(f"connected, MTU {client.mtu_size}")
        info["mtu"] = client.mtu_size
        info["gatt"] = gatt_table(client)
        svcs = client.services

        # ---- service discovery ---------------------------------------
        r.begin("GATT layout")
        r.check(svcs.get_service(BAS_UUID) is not None, "Battery Service (0x180F) present")
        custom = svcs.get_service(LED_SVC_UUID)
        if not r.check(custom is not None, "Custom LED/Switch service present"):
            return r, info
        led = custom.get_characteristic(LED_UUID)
        sw = custom.get_characteristic(SWITCH_UUID)
        r.check(led is not None and "write" in led.properties,
                f"'led' characteristic writable {led and led.properties}")
        r.check(sw is not None and {"read", "notify"} <= set(sw.properties),
                f"'switch' characteristic read+notify {sw and sw.properties}")
        r.check(await read_cud(client, led) == "led", "'led' user description = \"led\"")
        r.check(await read_cud(client, sw) == "switch", "'switch' user description = \"switch\"")

        # ---- battery --------------------------------------------------
        r.begin("Battery Service")
        lvl = await rd(client, BATTERY_LEVEL_UUID, "battery level")
        r.check(0 <= lvl <= 100, f"battery level in range 0..100 ({lvl}%)")
        if shell:
            shell.cmd("hw batt hold")
            shell.cmd("hw batt 57")
            lvl = await rd(client, BATTERY_LEVEL_UUID, "battery level")
            r.check(lvl == 57, f"battery level follows shell 'hw batt 57' ({lvl}%)")
            shell.cmd("hw batt 100")
            shell.cmd("hw batt auto")

        # ---- led ------------------------------------------------------
        r.begin("led characteristic")
        for v in (1, 0, 1, 0):
            await wr(client, LED_UUID, v, "led")
            if shell:
                got = shell.value("hw led", "led")
                r.check(got == v, f"write led={v} -> shell reports led={got}")
            else:
                r.check(True, f"write led={v} accepted (watch LED1 on the kit)")
                await asyncio.sleep(0.5)
        try:
            await wr(client, LED_UUID, 2, "led")
            r.check(False, "write led=2 rejected")
        except (BleakError, OSError) as e:
            ble(f"write led <- 2: error {e}")
            r.check(True, f"write led=2 rejected ({type(e).__name__}: {e})")
        if shell:
            got = shell.value("hw led", "led")
            r.check(got == 0, f"LED unchanged after rejected write (led={got})")

        # ---- switch ---------------------------------------------------
        r.begin("switch characteristic")
        notes = asyncio.Queue()

        def on_notify(_c, d):
            if READING["active"]:
                # BlueZ also delivers the value of a GATT read here: not a notification.
                ble(f"read echo via notify callback = {d[0]} (ignored)")
                return
            ble(f"notification switch = {d[0]}")
            notes.put_nowait(d[0])

        await client.start_notify(SWITCH_UUID, on_notify)
        ble("subscribed to switch notifications")
        await asyncio.sleep(0.3)

        if shell:
            for action, expect in (("press", 1), ("release", 0), ("press", 1), ("release", 0)):
                shell.cmd(f"hw sw {action}")
                n = await wait_for(notes)
                r.check(n == expect, f"shell 'hw sw {action}' -> notification {n}")
                v = await rd(client, SWITCH_UUID, "switch")
                r.check(v == expect, f"read switch = {v}")
                await asyncio.sleep(0.2)
                drain(notes)
            shell.cmd("hw sw release")
            await asyncio.sleep(0.3)
            drain(notes)
            r.check(notes.empty(), "no notification when state does not change")
            shell.cmd("hw sw physical")
        if args.manual or not shell:
            for expect, verb in ((1, "PRESS and HOLD"), (0, "RELEASE")):
                print(f"  >>> {verb} button 1 (SW0) on the kit within 10 s")
                n = await wait_for(notes, 10)
                r.check(n == expect, f"physical {verb.split()[0].lower()} -> notification {n}")
                v = await rd(client, SWITCH_UUID, "switch")
                r.check(v == expect, f"read switch = {v}")
                await asyncio.sleep(0.2)
                drain(notes)

        await client.stop_notify(SWITCH_UUID)
        ble("unsubscribed")
    ble("disconnected")

    if shell:
        shell.close()
    return r, info


async def interactive(args):
    """Small REPL: led 0/1, read, batt, quit. Notifications are printed live."""
    dev = await find_device(args.name, args.scan_timeout)
    async with BleakClient(dev) as client:
        await client.start_notify(SWITCH_UUID, lambda _c, d: print(f"\n[notify] switch={d[0]}"))
        print("commands: led 0|1, sw, batt, quit")
        loop = asyncio.get_running_loop()
        while True:
            line = (await loop.run_in_executor(None, input, "> ")).strip().split()
            if not line:
                continue
            if line[0] == "quit":
                break
            if line[0] == "led" and len(line) == 2:
                await client.write_gatt_char(LED_UUID, bytes([int(line[1])]), response=True)
            elif line[0] == "sw":
                print(f"switch={(await client.read_gatt_char(SWITCH_UUID))[0]}")
            elif line[0] == "batt":
                print(f"battery={(await client.read_gatt_char(BATTERY_LEVEL_UUID))[0]}%")
            else:
                print("?")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", default=DEVICE_NAME, help="advertised device name")
    ap.add_argument("--port", help="UART shell port for cross-checking (e.g. /dev/ttyACM0)")
    ap.add_argument("--manual", action="store_true", help="also test the physical SW0 button")
    ap.add_argument("--interactive", action="store_true", help="interactive BLE console")
    ap.add_argument("--json", help="write results + timestamped BLE/UART trace to this file")
    ap.add_argument("--scan-timeout", type=float, default=10.0)
    args = ap.parse_args()

    if args.interactive:
        asyncio.run(interactive(args))
        return
    r, info = asyncio.run(validate(args))
    print(f"\n{r.passed} passed, {r.failed} failed")
    if args.json:
        with open(args.json, "w") as f:
            json.dump({"passed": r.passed, "failed": r.failed, "checks": r.checks,
                       "device": info, "t0": TRACE.t0,
                       "trace": [{"t": t, "source": src, "text": txt}
                                 for t, src, txt in TRACE.events]}, f, indent=1)
        print(f"results written to {args.json}")
    sys.exit(1 if r.failed else 0)


if __name__ == "__main__":
    main()
