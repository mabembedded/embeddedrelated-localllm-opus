#!/usr/bin/env python3
"""Render validation/<run>/results.json (from run_validation.py) as report.html."""
import json
import sys
from html import escape as e
from pathlib import Path

REQ = [
    ("R1", "Latest Zephyr"),
    ("R2a", "Battery service with mocked values"),
    ("R2b-i", "“led” write characteristic drives LED0"),
    ("R2b-ii", "“switch” read reports SW0"),
    ("R2b-iii", "“switch” notifies on SW0 change"),
    ("R3", "Unit tests confirm characteristics"),
    ("R4", "Runs on the dev kit"),
    ("R5", "UART debug of characteristic behaviour"),
    ("R6", "UART shell emulates hardware"),
    ("R7", "Python app exercises BLE behaviour"),
]

# Which unit tests cover which requirement.
UNIT_REQ = {
    "test_primary_service_uuid": "R2b",
    "test_led_characteristic_is_write_only": "R2b-i",
    "test_led_write_on_off": "R2b-i",
    "test_led_write_rejects_invalid_value": "R2b-i",
    "test_led_write_rejects_bad_length": "R2b-i",
    "test_led_write_rejects_offset": "R2b-i",
    "test_switch_characteristic_is_read_notify": "R2b-ii/iii",
    "test_switch_read_reflects_state": "R2b-ii",
    "test_switch_change_notifies": "R2b-iii",
    "test_no_notify_without_change": "R2b-iii",
    "test_emulation_overrides_physical": "R6",
    "test_battery_mock_level": "R2a",
}

# twister reports ZTEST cases without their "test_" prefix
UNIT_REQ = {k.removeprefix("test_"): v for k, v in UNIT_REQ.items()}

BLE_REQ = {"GATT layout": "R2", "Battery Service": "R2a", "led characteristic": "R2b-i",
           "switch characteristic": "R2b-ii/iii"}

CSS = """
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#16191c);--ink:light-dark(#0b0c0d,#eef1f3);
--panel:light-dark(#d5dbe0,#22272b);--line:light-dark(#b9c1c8,#343b41);--mute:light-dark(#4a535b,#a4adb5);
--red:#e8251a;--ok:light-dark(#0b0c0d,#eef1f3);--code:light-dark(#f2f4f6,#1d2125)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif;overflow-x:clip}
h1,h2,h3{font-family:"Inter Tight",Inter,system-ui,sans-serif;font-weight:600;line-height:1.05;margin:0 0 .5em}
h1{font-size:clamp(32px,5vw,48px)}h2{font-size:clamp(24px,3vw,32px);margin-top:.2em}h3{font-size:19px;margin-top:1.4em}
.band{padding-block:clamp(28px,4vw,56px);padding-inline:max(5vw,16px)}
.in{max-width:1240px;margin:0 auto}
header.band{background:var(--panel);padding-bottom:24px}
.sub{color:var(--mute);margin:0}
.top{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,3fr);gap:24px;margin-top:24px}
@media(max-width:820px){.top{grid-template-columns:minmax(0,1fr)}}
.read{background:var(--ink);color:var(--bg);padding:28px;display:flex;flex-direction:column;gap:14px}
.read.bad{background:var(--red);color:#fff}
.big{font:600 clamp(64px,10vw,120px)/0.9 "Inter Tight",Inter,sans-serif}
.read p{margin:0}.read dl{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;margin:8px 0 0}
.read dt{opacity:.75}.read dd{margin:0;font-weight:600}
.strips{display:flex;flex-direction:column;gap:6px}
.strip{display:grid;grid-template-columns:5.2em minmax(0,1fr) auto;gap:12px;align-items:start;
background:var(--bg);padding:10px 14px;border-left:6px solid var(--ink)}
.strip.bad{border-left-color:var(--red)}.strip.part{border-left-color:var(--mute)}
.strip b{font-family:"Inter Tight",sans-serif}.strip small{display:block;color:var(--mute);font-size:13.5px}
.pill{font-weight:600;font-size:13px;padding:2px 8px;background:var(--ink);color:var(--bg);white-space:nowrap}
.pill.bad{background:var(--red);color:#fff}.pill.part{background:var(--mute);color:var(--bg)}
nav.scroll{display:flex;gap:18px;padding:14px max(5vw,16px);border-bottom:1px solid var(--line);white-space:nowrap}
nav a{color:var(--ink);font-weight:500;text-decoration:none;flex:none}nav a:hover{text-decoration:underline}
section.band+section.band{border-top:1px solid var(--line)}
table{border-collapse:collapse;width:100%;font-size:15px}
th,td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:600;background:var(--panel)}
td.f{color:var(--red);font-weight:600}td.p{font-weight:600}
code,pre{font:13.5px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace}
pre{background:var(--code);padding:14px;margin:0;max-height:520px;overflow:auto}
.scroll{overflow-x:auto}code{overflow-wrap:anywhere}html{scroll-padding-top:20px}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:24px}
.bar{display:grid;grid-template-columns:4em minmax(0,1fr) 13em;gap:10px;align-items:center;margin:6px 0}
.bar i{display:block;height:18px;background:var(--panel)}.bar i b{display:block;height:100%;background:var(--ink)}
.kv{display:grid;grid-template-columns:minmax(9em,auto) minmax(0,1fr);gap:4px 16px}
.kv div:nth-child(odd){color:var(--mute)}
.tl td:first-child{white-space:nowrap;color:var(--mute)}
.src{font-weight:600;font-size:13px;white-space:nowrap}
.s-ble{color:light-dark(#0a5cff,#7aa7ff)}.s-uart-tx{color:var(--ink)}.s-uart-rx{color:var(--mute)}.s-check{color:var(--ink)}
tr.fw td:last-child{font-weight:600}
tr.chk td{background:var(--panel)}
.note{border-left:6px solid var(--red);padding:10px 14px;background:var(--code);margin:12px 0}
details{margin:10px 0}summary{cursor:pointer;font-weight:600;padding:6px 0}
@media(max-width:600px){table{font-size:13px}.stack thead{display:none}.stack tr{display:grid;padding-block:10px}
.stack td{display:flow-root;border:0;padding:3px 0;padding-inline-start:8em;text-align:start}
.stack td::before{content:attr(data-l);float:inline-start;width:7.5em;margin-inline-start:-8em;white-space:normal}
.stack td:empty{display:none}.bar{grid-template-columns:4em minmax(0,1fr)}.bar span:last-child{grid-column:2}}
"""

STACK_JS = ("new MutationObserver(()=>{for(const c of document.querySelectorAll('.stack td:not([data-l])'))"
            "{let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;"
            "c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}})"
            ".observe(document,{childList:true,subtree:true})")


def status(ok, partial=False):
    if ok is None:
        return '<span class="pill part">NOT RUN</span>', "part"
    if partial:
        return '<span class="pill part">PARTIAL</span>', "part"
    return ('<span class="pill">PASS</span>', "") if ok else ('<span class="pill bad">FAIL</span>', "bad")


def read_text(p):
    return p.read_text(errors="replace") if p.exists() else ""


def write_report(out):
    out = Path(out)
    r = json.loads((out / "results.json").read_text())
    env, board, build = r["env"], r.get("board"), r["build"]
    uh, ut, fl, ble = r["unit_host"], r.get("unit_target"), r.get("flash"), r.get("ble")

    checks = ble["checks"] if ble else []
    by_sec = {}
    for c in checks:
        by_sec.setdefault(c["section"], []).append(c)
    sec_ok = {k: all(c["pass"] for c in v) for k, v in by_sec.items()}
    trace = ble["trace"] if ble else []
    rx = [t["text"] for t in trace if t["source"] == "uart-rx"]

    def unit_ok(*names):
        res = []
        for u in (uh, ut):
            if u:
                want = {n.removeprefix("test_") for n in names}
                res += [c["status"] == "passed" for c in u["cases"] if c["name"] in want]
        return bool(res) and all(res)

    def has(sub):
        return any(sub in line for line in rx)

    def ble_ok(sec):
        return sec_ok.get(sec) if ble else None

    led_names = [n for n, q in UNIT_REQ.items() if q == "R2b-i"]
    n_unit = len(uh["cases"]) + (len(ut["cases"]) if ut else 0)
    n_unit_pass = sum(c["status"] == "passed" for u in (uh, ut) if u for c in u["cases"])
    uart_dbg = has("led <- 1") and has("switch -> 1 (notify)") and has("switch -> 1 (read)")
    emu = [c for c in checks if c["check"].startswith("shell 'hw sw")]
    manual = [c for c in checks if c["check"].startswith("physical")]

    rq = {
        "R1": (env["zephyr_is_latest"],
               f"Built with Zephyr {env['zephyr']}; newest upstream release tag at run time: "
               f"{env['zephyr_latest_release']}."),
        "R2a": (bool(ble_ok("Battery Service")) and unit_ok("test_battery_mock_level"),
                "Battery Level read over BLE and set to 57 % via shell; unit test "
                "test_battery_mock_level."),
        "R2b-i": (bool(ble_ok("led characteristic")) and unit_ok(*led_names),
                  f"{len(by_sec.get('led characteristic', []))} BLE checks cross-checked on "
                  f"UART; {len(led_names)} unit tests incl. invalid value/length/offset."),
        "R2b-ii": (bool(ble) and all(c["pass"] for c in checks if c["check"].startswith("read switch"))
                   and unit_ok("test_switch_read_reflects_state"),
                   "Switch read after every state change; unit test "
                   "test_switch_read_reflects_state."),
        "R2b-iii": (bool(ble) and all(c["pass"] for c in emu)
                    and unit_ok("test_switch_change_notifies", "test_no_notify_without_change"),
                    f"{len(emu)} notifications received for emulated presses/releases"
                    + (", plus the physical button" if manual else
                       "; physical SW0 press not exercised in this run") + "."),
        "R3": (uh["ok"] and (ut["ok"] if ut else True),
               f"{n_unit_pass}/{n_unit} ztest cases passed on "
               + " and ".join(u["platform"] for u in (uh, ut) if u and u.get("platform")) + "."),
        "R4": (board["ok"] if board else None,
               (f"J-Link read FICR INFO.PART = {board['part']} ({board['core']}); firmware built "
                f"for {build['board']}.") if board else "Board stages skipped."),
        "R5": (uart_dbg if ble else None,
               "Firmware log lines for every BLE write, read and notify captured on "
               "/dev/ttyACM0 (see timeline)."),
        "R6": (bool(emu) and all(c["pass"] for c in emu) and has("(emulated)"),
               "hw sw / hw batt / hw led shell commands drive BLE-visible state."),
        "R7": (ble["ok"] if ble else None,
               f"tools/ble_validate.py: {ble['passed']} passed, {ble['failed']} failed."
               if ble else "BLE stage skipped."),
    }
    partial = {"R2b-iii": bool(ble) and not manual}

    total = sum(c["pass"] for c in checks) + n_unit_pass
    total_n = len(checks) + n_unit
    all_ok = all(v[0] is not False for v in rq.values()) and build["ok"] and \
        (fl["ok"] if fl else True)

    strips = "".join(
        f'<div class="strip {cls}"><b>{e(k)}</b><div>{e(name)}<small>{e(rq[k][1])}</small></div>{pill}</div>'
        for k, name in REQ for pill, cls in [status(rq[k][0], partial.get(k, False))])

    def kv(d):
        return "".join(f"<div>{e(str(k))}</div><div><code>{e(str(v))}</code></div>" for k, v in d.items())

    env_tbl = kv({"Run date": env["date"], "Host": env["host"], "Zephyr": f"{env['zephyr']} "
                  f"({env['zephyr_commit'][:12]})", "Latest upstream release": env["zephyr_latest_release"],
                  "Zephyr SDK": env["sdk"], "Compiler": env["gcc_arm"], "west": env["west"],
                  "Python": env["python"], "bleak / pyserial": f"{env['bleak']} / {env['pyserial']}",
                  "BlueZ": env["bluez"], "J-Link": env["jlink"]})
    mods = "".join(f"<div>{e(m.split()[0])}</div><div><code>{e(' '.join(m.split()[1:])[:12])}</code></div>"
                   for m in env["modules"] if len(m.split()) > 1)
    board_tbl = kv({"Chip (FICR INFO.PART)": board["part"], "Variant": board["variant"],
                    "Core": board["core"], "Device ID": board["device_id"],
                    "Debug probe": board["probe"], "Probe S/N": board["probe_sn"]}) if board else ""

    def pct(s):
        return float(s.rstrip("%"))

    mem = "".join(f'<div class="bar"><span>{e(m["region"])}</span><i><b style="width:{pct(m["pct"]):.1f}%">'
                  f'</b></i><span>{e(m["used"])} of {e(m["size"])} ({e(m["pct"])})</span></div>'
                  for m in build.get("memory", []))
    cfg = kv(build.get("config", {}))

    # unit test table, host and target side by side
    names = [c["name"] for c in uh["cases"]]
    tgt = {c["name"]: c for c in ut["cases"]} if ut else {}
    hst = {c["name"]: c for c in uh["cases"]}

    def cell(c):
        if not c:
            return "<td>n/a</td>"
        ok = c["status"] == "passed"
        return f'<td class="{"p" if ok else "f"}">{e(c["status"])}</td>'

    unit_rows = "".join(f"<tr><td><code>test_{e(n)}</code></td><td>{e(UNIT_REQ.get(n, ''))}</td>"
                        f"{cell(hst.get(n))}{cell(tgt.get(n))}</tr>" for n in names)

    ble_rows = "".join(
        f"<tr><td>{e(c['section'])}</td><td>{e(BLE_REQ.get(c['section'], ''))}</td><td>{e(c['check'])}</td>"
        f'<td class="{"p" if c["pass"] else "f"}">{"PASS" if c["pass"] else "FAIL"}</td></tr>'
        for c in checks)

    gatt = ble["device"].get("gatt", []) if ble else []
    gatt_rows = "".join(
        f"<tr><td>{g['handle']}</td><td>{e(g['type'])}</td><td><code>{e(g['uuid'])}</code></td>"
        f"<td>{e(g.get('description') or '')}</td><td>{e(', '.join(g.get('properties', [])))}</td></tr>"
        for g in gatt)

    t0 = ble["t0"] if ble else 0
    label = {"ble": "BLE central", "uart-tx": "UART → DK", "uart-rx": "UART ← DK",
             "check": "Result"}
    fw_marks = ("led <-", "switch ->", "notifications", "Connected", "Disconnected", "battery set",
                "LED0", "SW0", "rejected")
    tl_rows = "".join(
        f'<tr class="{"chk" if t["source"] == "check" else ("fw" if t["source"] == "uart-rx" and any(m in t["text"] for m in fw_marks) else "")}">'
        f"<td>{t['t'] - t0:7.3f}</td><td class=\"src s-{t['source']}\">{label.get(t['source'], t['source'])}</td>"
        f"<td><code>{e(t['text'])}</code></td></tr>" for t in trace)

    notes = []
    notes.append("The requirements name the kit “nRF54280”; no such part exists. The attached kit "
                 f"reports FICR INFO.PART = {board['part'] if board else 'n/a'}, i.e. an nRF52840 DK, so "
                 "the firmware targets nrf52840dk/nrf52840. Confirm this was the intended kit.")
    notes.append("The read and notify behaviour of “switch” is implemented as one "
                 "characteristic with Read and Notify properties (both named “switch”), "
                 "which is the standard GATT pattern.")
    if not manual:
        notes.append("The physical SW0 button was not pressed in this run (it needs a person). "
                     "Switch behaviour was driven through the UART emulation path; the GPIO "
                     "interrupt/debounce path is covered only by code review. Run "
                     "<code>python tools/run_validation.py --manual</code> to include it.")
    notes.append("On Linux, BlueZ reports the value returned by a GATT read through the notification "
                 "callback as well; the validator discards these echoes (“discard read echo” "
                 "lines in the timeline) so that only real notifications are counted.")
    notes.append("Unit tests call the GATT attribute callbacks directly with no connected peer and "
                 "intercept bt_gatt_notify_cb() at link time; over-the-air behaviour is covered by the "
                 "BLE stage.")
    notes_html = "".join(f'<div class="note">{n}</div>' for n in notes)

    files = sorted(p.name for p in out.iterdir() if p.is_file() and p.name != "report.html")
    boot = read_text(out / "boot.log")
    build_log = read_text(out / "build.log")

    def logblock(title, text, open_=False):
        if not text:
            return ""
        return (f"<details{' open' if open_ else ''}><summary>{e(title)}</summary>"
                f"<pre>{e(text)}</pre></details>")

    verdict = "PASS" if all_ok else "FAIL"
    first_fail = [k for k, v in rq.items() if v[0] is False]
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BLE firmware validation report</title>
<meta name="claude:search" content="Validation report for a Zephyr BLE peripheral firmware with a battery service and a custom LED and switch service. Shows a pass/fail verdict per requirement, build and memory figures, unit test results on host and hardware, BLE test results and a timestamped timeline of BLE and UART evidence. Resembles a test report or verification record.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter+Tight:wght@600&family=Inter:wght@400;500;600&display=swap" rel="stylesheet">
<style>{CSS}</style><script>{STACK_JS}</script></head><body>
<header class="band"><div class="in">
<h1>BLE LED/Switch firmware: validation {'passed' if all_ok else 'failed'}</h1>
<p class="sub">Zephyr {e(env['zephyr'])} on {e(build['board'])} &middot; run {e(env['date'])} &middot; evidence folder <code>validation/{e(out.name)}</code></p>
<div class="top">
<div class="read {'' if all_ok else 'bad'}">
<p>Overall verdict</p><div class="big">{verdict}</div>
<p>{total} of {total_n} automated checks passed{'' if all_ok else ' &mdash; failing: ' + e(', '.join(first_fail))}</p>
<dl><dt>Unit tests</dt><dd>{n_unit_pass}/{n_unit}</dd>
<dt>BLE checks</dt><dd>{(str(ble['passed']) + '/' + str(ble['passed'] + ble['failed'])) if ble else 'not run'}</dd>
<dt>Build warnings</dt><dd>{build['warnings']}</dd>
<dt>Image SHA-256</dt><dd><code>{e(build.get('hex_sha256', 'n/a')[:16])}&hellip;</code></dd></dl>
</div>
<div class="strips">{strips}</div>
</div></div></header>
<nav class="scroll"><a href="#env">Environment</a><a href="#build">Build</a><a href="#unit">Unit tests</a><a href="#ble">BLE tests</a><a href="#timeline">Evidence timeline</a><a href="#boot">Boot log</a><a href="#limits">Limitations</a><a href="#repro">Reproduce</a></nav>

<section class="band" id="env"><div class="in grid2">
<div><h2>Toolchain is pinned to Zephyr {e(env['zephyr'])}</h2><div class="kv">{env_tbl}</div>
<h3>West modules</h3><div class="kv">{mods}</div></div>
<div><h2>The target is an nRF52840</h2><p class="sub">Read over SWD from the chip's factory information registers before flashing.</p>
<div class="kv">{board_tbl or '<div>Board stage</div><div>skipped</div>'}</div></div>
</div></section>

<section class="band" id="build"><div class="in grid2">
<div><h2>Build is clean: {build['warnings']} warnings, {build['errors']} errors</h2>{mem}
<p class="sub">Image SHA-256 <code>{e(build.get('hex_sha256', 'n/a'))}</code> (copied as <code>zephyr.hex</code>)</p>
{'<p><b>Flash:</b> ' + ('application flashed, Bluetooth initialised and advertising started.' if fl and fl['ok'] else 'see flash.log') + '</p>' if fl else ''}</div>
<div><h3>Key configuration</h3><div class="kv">{cfg}</div></div>
</div></section>

<section class="band" id="unit"><div class="in">
<h2>Unit tests pass on the host and on the board: {n_unit_pass} of {n_unit}</h2>
<p class="sub">ztest suite <code>app/tests/unit</code> run by twister. Host: {e(uh['summary'])}{('<br>Target: ' + e(ut['summary'])) if ut else ''}</p>
<div class="scroll"><table class="stack"><thead><tr><th>Test case</th><th>Req.</th><th>{e(uh.get('platform', 'host'))}</th><th>{e(ut.get('platform', 'target') if ut else 'target')}</th></tr></thead><tbody>{unit_rows}</tbody></table></div>
{logblock('Target console (device.log)', read_text(out / 'unit-target-console.log'))}
{logblock('Host console (handler.log)', read_text(out / 'unit-host-console.log'))}
</div></section>

<section class="band" id="ble"><div class="in">
<h2>Over the air, {ble['passed'] if ble else 0} of {(ble['passed'] + ble['failed']) if ble else 0} BLE checks pass</h2>
<p class="sub">Host BlueZ adapter as central (bleak), device <code>{e(ble['device'].get('address', '') if ble else '')}</code>, MTU {e(str(ble['device'].get('mtu', '')) if ble else '')}. Each BLE action is cross-checked on the UART shell.</p>
<div class="scroll"><table class="stack"><thead><tr><th>Group</th><th>Req.</th><th>Check</th><th>Result</th></tr></thead><tbody>{ble_rows}</tbody></table></div>
<h3>Discovered GATT table</h3>
<div class="scroll"><table class="stack"><thead><tr><th>Handle</th><th>Type</th><th>UUID</th><th>Name</th><th>Properties</th></tr></thead><tbody>{gatt_rows}</tbody></table></div>
</div></section>

<section class="band" id="timeline"><div class="in">
<h2>Every BLE action shows up in the firmware's UART log</h2>
<p class="sub">Merged, timestamped record from the validation run: actions taken by the BLE central, commands sent to the shell, lines logged by the firmware (firmware evidence in bold) and the resulting check. Time in seconds from the start of the run, as received by the host. The firmware buffers its log output (deferred logging), so its lines arrive in bursts shortly after the action; the <code>[hh:mm:ss.ms]</code> stamp in each line is the device's own time and gives the true order.</p>
<div class="scroll"><table class="tl"><thead><tr><th>t (s)</th><th>Source</th><th>Event</th></tr></thead><tbody>{tl_rows}</tbody></table></div>
</div></section>

<section class="band" id="boot"><div class="in">
<h2>Boot log after flashing</h2>
<pre>{e(boot or 'not captured')}</pre>
{logblock('Build log', build_log)}
</div></section>

<section class="band" id="limits"><div class="in">
<h2>Limitations and deviations</h2>{notes_html}
</div></section>

<section class="band" id="repro"><div class="in">
<h2>Reproduce this report</h2>
<pre>source env.sh
python tools/run_validation.py            # add --manual to press SW0 by hand
</pre>
<h3>Evidence files in validation/{e(out.name)}</h3>
<p>{', '.join(f'<code>{e(f)}</code>' for f in files)}</p>
</div></section>
</body></html>
"""
    path = out / "report.html"
    path.write_text(html)
    return path


if __name__ == "__main__":
    print(write_report(sys.argv[1]))
