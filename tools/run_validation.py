#!/usr/bin/env python3
"""
Run the full firmware validation and collect evidence into <repo>/validation/<timestamp>/.

Stages (each one's raw output is kept as a file next to results.json):
  env          tool and source versions, latest upstream Zephyr release
  board        chip identification over J-Link (FICR INFO.PART)          [hw]
  build        pristine firmware build for nrf52840dk/nrf52840
  unit-host    ztest suite on native_sim/native/64 (twister)
  unit-target  ztest suite on the DK (twister --device-testing)            [hw]
  flash        flash the application firmware, capture the boot log       [hw]
  ble          tools/ble_validate.py over BLE with UART cross-checks      [hw]

Then tools/validation_report.py turns results.json into report.html.

Usage (from the workspace root, after `source env.sh`):
  python tools/run_validation.py                 # everything (run from the repo folder)
  python tools/run_validation.py --no-hw         # host-only stages
  python tools/run_validation.py --manual        # also press SW0 by hand
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent          # this repository
WS = Path(os.environ.get("ZEPHYR_BASE", REPO.parent / "zephyr")).parent  # west workspace
APP = REPO / "app"
BOARD = "nrf52840dk/nrf52840"
HOST = "native_sim/native/64"
PORT = "/dev/ttyACM0"
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def run(cmd, log, cwd=WS, timeout=900):
    """Run a command, tee its output to a log file, return (rc, output)."""
    t = time.time()
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True, timeout=timeout)
    out = ANSI.sub("", p.stdout)
    log.write_text(f"$ {' '.join(map(str, cmd))}\n# exit {p.returncode}, "
                   f"{time.time() - t:.1f} s\n\n{out}")
    return p.returncode, out


def sh(cmd):
    try:
        return subprocess.run(cmd, cwd=WS, shell=True, capture_output=True,
                              text=True, timeout=60).stdout.strip()
    except Exception as e:  # noqa: BLE001
        return f"error: {e}"


def stage(name):
    print(f"\n=== {name}", flush=True)


# ---------------------------------------------------------------- stages ---

def st_env(out):
    stage("env")
    latest = sh("git ls-remote --tags https://github.com/zephyrproject-rtos/zephyr 'v*' "
                "| awk '{print $2}' | grep -v -E 'rc|\\^|alpha|beta' "
                "| sed 's#refs/tags/##' | sort -V | tail -1")
    zver = sh("git -C zephyr describe --tags --always")
    env = {
        "date": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "host": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": platform.python_version(),
        "west": sh("west --version"),
        "zephyr": zver,
        "zephyr_commit": sh("git -C zephyr rev-parse HEAD"),
        "zephyr_latest_release": latest,
        "sdk": (WS / "zephyr-sdk" / "sdk_version").read_text().strip(),
        "gcc_arm": sh("zephyr-sdk/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc --version "
                      "| head -1"),
        "jlink": sh("JLinkExe -? 2>/dev/null | head -1") or "n/a",
        "bleak": sh("python -c 'import importlib.metadata as m;print(m.version(\"bleak\"))'"),
        "pyserial": sh("python -c 'import importlib.metadata as m;print(m.version(\"pyserial\"))'"),
        "bluez": sh("bluetoothctl --version"),
        "modules": sh("west list -f '{name} {revision}'").splitlines(),
    }
    env["zephyr_is_latest"] = bool(latest) and zver.startswith(latest)
    (out / "env.json").write_text(json.dumps(env, indent=1))
    print(f"Zephyr {zver} (latest release {latest})")
    return env


def st_board(out):
    stage("board")
    script = out / "board.jlink"
    script.write_text("connect\nmem32 0x10000100 2\nmem32 0x10000060 2\nexit\n")
    rc, txt = run(["JLinkExe", "-device", "NRF52840_XXAA", "-if", "SWD", "-speed", "4000",
                   "-autoconnect", "1", "-NoGui", "1", "-CommandFile", str(script)],
                  out / "board.log", timeout=60)
    script.unlink()
    part = re.search(r"10000100 = ([0-9A-F]{8}) ([0-9A-F]{8})", txt)
    devid = re.search(r"10000060 = ([0-9A-F]{8}) ([0-9A-F]{8})", txt)
    core = re.search(r"Found (Cortex-M\w+ r\dp\d)", txt)
    sn = re.search(r"S/N: (\d+)", txt)
    res = {
        "ok": bool(part) and part.group(1).lstrip("0") == "52840",
        "part": part and "0x" + part.group(1).lstrip("0"),
        "variant": part and bytes.fromhex(part.group(2)).decode(errors="replace"),
        "device_id": devid and f"{devid.group(2)}{devid.group(1)}",
        "core": core and core.group(1),
        "probe_sn": sn and sn.group(1),
        "probe": (re.search(r"Firmware: (.*)", txt) or [None, None])[1],
    }
    print(res)
    return res


def st_build(out):
    stage("build")
    bdir = out / "build"
    rc, txt = run(["west", "build", "-p", "always", "-b", BOARD, "-d", str(bdir), str(APP)],
                  out / "build.log")
    res = {"ok": rc == 0, "board": BOARD,
           "warnings": len(re.findall(r"warning:", txt)),
           "errors": len(re.findall(r"error:", txt))}
    mem = re.findall(r"^\s*(FLASH|RAM):\s+(\d+ \w+)\s+(\d+ \w+)\s+([\d.]+%)", txt, re.M)
    res["memory"] = [{"region": m[0], "used": m[1], "size": m[2], "pct": m[3]} for m in mem]
    hexf = bdir / "zephyr" / "zephyr.hex"
    if hexf.exists():
        res["hex_sha256"] = hashlib.sha256(hexf.read_bytes()).hexdigest()
        shutil.copy(hexf, out / "zephyr.hex")
        cfg = (bdir / "zephyr" / ".config").read_text()
        keys = ["CONFIG_BT", "CONFIG_BT_PERIPHERAL", "CONFIG_BT_DEVICE_NAME", "CONFIG_BT_BAS",
                "CONFIG_BT_CTLR", "CONFIG_SHELL", "CONFIG_SHELL_BACKEND_SERIAL",
                "CONFIG_UART_CONSOLE", "CONFIG_LOG", "CONFIG_APP_BATTERY_MOCK_PERIOD_S"]
        res["config"] = {k: (re.search(rf"^{k}=(.*)$", cfg, re.M) or [None, "n"])[1]
                         for k in keys}
    print(f"build ok={res['ok']} warnings={res['warnings']}")
    return res


def _twister(out, name, extra):
    tdir = out / f"twister-{name}"
    rc, txt = run(["west", "twister", "-T", str(APP / "tests"), "-O", str(tdir), "--inline-logs",
                   *extra], out / f"{name}.log")
    res = {"ok": False, "cases": [], "summary": ""}
    m = re.search(r"(\d+) of (\d+) executed test cases passed.*", txt)
    res["summary"] = m.group(0) if m else txt.strip().splitlines()[-1]
    tj = tdir / "twister.json"
    if tj.exists():
        data = json.loads(tj.read_text())
        for suite in data.get("testsuites", []):
            res["platform"] = suite.get("platform")
            res["suite"] = suite.get("name")
            res["suite_status"] = suite.get("status")
            for c in suite.get("testcases", []):
                res["cases"].append({"name": c["identifier"].split(".")[-1],
                                     "status": c.get("status"),
                                     "time": c.get("execution_time")})
        logs = list(tdir.rglob("handler.log")) + list(tdir.rglob("device.log"))
        console = "\n".join(ANSI.sub("", p.read_text(errors="replace")) for p in logs
                            if p.stat().st_size)
        (out / f"{name}-console.log").write_text(console)
        res["console"] = f"{name}-console.log"
    res["ok"] = (rc == 0 and res["cases"] and all(c["status"] == "passed" for c in res["cases"]))
    print(res["summary"])
    return res


def st_unit_host(out):
    stage("unit-host")
    return _twister(out, "unit-host", ["-p", HOST])


def st_unit_target(out):
    stage("unit-target")
    return _twister(out, "unit-target", ["-p", BOARD, "--device-testing", "--device-serial",
                                         PORT, "--west-runner", "jlink"])


def st_flash(out, build_dir):
    """Flash the application while recording the UART so the boot log is captured."""
    stage("flash")
    import serial

    boot, stop = [], threading.Event()
    ser = serial.Serial(PORT, 115200, timeout=0.1)

    def reader():
        while not stop.is_set():
            boot.append(ser.read(512).decode(errors="replace"))

    th = threading.Thread(target=reader, daemon=True)
    th.start()
    rc, txt = run(["west", "flash", "-d", str(build_dir), "-r", "jlink"], out / "flash.log")
    time.sleep(4)  # boot + advertising start
    stop.set()
    th.join()
    ser.close()
    log = ANSI.sub("", "".join(boot)).replace("\r", "")
    lines = []
    for l in log.splitlines():
        while l.startswith("ble:~$ "):
            l = l[len("ble:~$ "):]
        if l.strip() and l.strip() != "ble:~$":
            lines.append(l.rstrip())
    log = "\n".join(lines)
    (out / "boot.log").write_text(log)
    res = {"ok": rc == 0 and "Advertising as" in log, "boot_log": "boot.log",
           "advertising": "Advertising as" in log,
           "bt_init": "Bluetooth initialized" in log,
           "banner": (re.search(r"\*\*\* Booting Zephyr OS.*\*\*\*", log) or [""])[0]}
    print(res)
    return res


def st_ble(out, manual):
    stage("ble")
    cmd = [sys.executable, str(REPO / "tools" / "ble_validate.py"), "--port", PORT,
           "--json", str(out / "ble.json")]
    if manual:
        cmd.append("--manual")
        p = subprocess.run(cmd, cwd=WS)  # interactive: let prompts reach the terminal
        rc = p.returncode
    else:
        rc, _ = run(cmd, out / "ble.log", timeout=300)
    bj = out / "ble.json"
    data = json.loads(bj.read_text()) if bj.exists() else {"passed": 0, "failed": 1,
                                                          "checks": [], "trace": []}
    data["ok"] = rc == 0 and data["failed"] == 0
    data["manual"] = manual
    print(f"{data['passed']} passed, {data['failed']} failed")
    return data


# ------------------------------------------------------------------ main ---

def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-hw", action="store_true", help="skip stages that need the DK")
    ap.add_argument("--manual", action="store_true", help="include the physical SW0 test")
    ap.add_argument("-o", "--out", help="output directory (default validation/<timestamp>)")
    args = ap.parse_args()

    if "ZEPHYR_BASE" not in os.environ:
        sys.exit("source env.sh first")

    out = Path(args.out) if args.out else \
        REPO / "validation" / dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    print(f"evidence -> {out}")

    r = {"env": st_env(out)}
    if not args.no_hw:
        r["board"] = st_board(out)
    r["build"] = st_build(out)
    r["unit_host"] = st_unit_host(out)
    if not args.no_hw:
        r["unit_target"] = st_unit_target(out)
        # unit-target leaves the test image on the DK: flash the app back.
        r["flash"] = st_flash(out, out / "build")
        r["ble"] = st_ble(out, args.manual)
    (out / "results.json").write_text(json.dumps(r, indent=1))

    from validation_report import write_report
    report = write_report(out)
    print(f"\nreport: {report}")
    ok = all(v.get("ok", True) for k, v in r.items() if isinstance(v, dict) and k != "env")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    main()
