#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read Rev11 C4.3/C4.4 RAM counters. Never change properties, start apps or record images."""
import argparse
import json
import re
import shlex
import subprocess
import sys

TARGETS = ("com.android.settings", "com.android.settings.intelligence",
           "org.fcitx.fcitx5.android", "com.android.launcher3")
IDENTITY = ("getprop ro.product.model; getprop ro.product.device; getprop ro.build.version.sdk; "
            "getprop ro.ctc.channel; getprop sys.boot_completed; cat /proc/sys/kernel/random/boot_id")
VM_KEYS = ("pswpin", "pswpout", "pgmajfault", "allocstall", "compact_stall")


def check(cond, msg):
    if not cond:
        raise ValueError(msg)


def shell(cmd, timeout=50):
    result = subprocess.run(["adb", "-d", "shell", cmd], stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=timeout)
    check(result.returncode == 0, "ADB query failed. Check the device, authorization and permissions.")
    return result.stdout.decode("utf-8", "replace").replace("\r", "")


def identity():
    rows = shell(IDENTITY).splitlines()
    check(len(rows) == 6 and rows[:3] == ["SM-G5309W", "fortunaltectc", "32"] and
          rows[3] in ("12L-C4.3", "12L-C4.4") and rows[4] == "1" and
          re.fullmatch(r"[0-9a-f-]{36}", rows[5]), "expected a booted SM-G5309W C4.3/C4.4")
    return rows[3], rows[5]


def aggregate(raw):
    fields = {}
    for k in ("Total RAM", "Free RAM", "Used RAM", "Lost RAM", "ZRAM"):
        matches = re.findall(r"^\s*" + k + r":\s*(-?[\d,]+)K\b", raw, re.M)
        check(len(matches) == 1, "incomplete meminfo " + k)
        fields[k] = int(matches[0].replace(",", ""))
    check(fields["Total RAM"] > 0 and fields["Free RAM"] >= 0 and
          fields["Used RAM"] >= 0 and fields["ZRAM"] >= 0, "invalid memory counters")
    text = raw.split("Total PSS by process:")[-1].split("Total PSS by OOM")[0]
    check("Total PSS by process:" in raw and "Total PSS by OOM" in raw, "missing PSS summary")
    pss = {}
    for name in TARGETS:
        hits = re.findall(r"^\s*([\d,]+)K:\s+" + re.escape(name) + r" +\(pid +\d+", text, re.M)
        check(len(hits) < 2, "multiple users or processes")
        if hits:
            pss[name] = int(hits[0].replace(",", ""))
    return {"ram_kib": fields, "app_pss_kib": pss}


def gpu():
    # Read counters only for these four fixed names. Recheck each PID against
    # pidof after reading. Never include process IDs or /proc data in reports.
    cmd = """set -e
test "$(id -u)" = 0
cd /sys/class/kgsl/kgsl
echo "page_alloc $(cat page_alloc)"
for app in """ + " ".join(TARGETS) + """; do
    pid=$(pidof "$app" || true)
    case "$pid" in ''|*[!0-9]*) continue;; esac
    size=$(cat "proc/$pid/kernel" 2>/dev/null || true)
    if [ -n "$size" ] && [ "$pid" = "$(pidof "$app" || true)" ]; then
        echo "$app $size"
    fi
done"""
    values = {}
    for line in shell("su -c " + shlex.quote(cmd)).splitlines():
        pair = line.split()
        if len(pair) == 2 and pair[0] in ("page_alloc", *TARGETS) and pair[1].isdecimal():
            values[pair[0]] = int(pair[1])
    check("page_alloc" in values, "KGSL unavailable, omit --kgsl to run without Root")
    return values


def timeline_query(kgsl):
    begin = "set -e\n"
    gpu_cmd = ""
    if kgsl:
        begin += 'test "$(id -u)" = 0\ncd /sys/class/kgsl/kgsl\n'
        gpu_cmd = """
    echo "page_alloc $(cat page_alloc)"
    for app in """ + " ".join(TARGETS) + """; do
        p=$(pidof "$app" || true)
        case "$p" in ''|*[!0-9]*) continue;; esac
        size=$(cat "proc/$p/kernel" 2>/dev/null || true)
        if [ "$p" = "$(pidof "$app" || true)" ]; then
            if [ -z "$size" ]; then size=unknown; fi
            echo "app $app $p $size"
        fi
    done"""
    body = begin + """for delay in 0 3 3 3 3 3 3 3 3 3; do
    if [ "$delay" != 0 ]; then sleep "$delay"; fi
    echo SAMPLE
    cat /proc/uptime
    grep -E '^(MemFree|Cached|SwapFree|Buffers|SReclaimable):' /proc/meminfo
    grep -E '^(pswpin|pswpout|allocstall|compact_stall|pgmajfault) ' /proc/vmstat
""" + gpu_cmd + """
done"""
    return "su -c " + shlex.quote(body) if kgsl else body


def timeline_rows(raw, kgsl):
    # A missing per-process GPU file is unknown. Don't turn missing data
    # or a restarted app into a claimed saving.
    samples, identities = [], []
    segments = raw.split("SAMPLE\n")
    check(len(segments) == 11, "incomplete timeline")
    for part in segments[1:]:
        rows = part.splitlines()
        check(rows and re.fullmatch(r"\d+\.?\d* \d+\.?\d*", rows[0]), "uptime")
        uptime = float(rows[0].split()[0])
        mem, vm, alloc, procs = {}, {}, {}, {}
        for line in rows[1:]:
            fields = line.split()
            if (len(fields) == 3 and fields[0] in
                    ("MemFree:", "Cached:", "SwapFree:", "Buffers:", "SReclaimable:")
                    and fields[1].isdecimal() and fields[2] == "kB"):
                mem[fields[0][:-1]] = int(fields[1])
            if len(fields) == 2 and fields[1].isdecimal():
                if fields[0] in VM_KEYS:
                    vm[fields[0]] = int(fields[1])
                if kgsl and fields[0] == "page_alloc":
                    alloc["page_alloc"] = int(fields[1])
            if (kgsl and len(fields) == 4 and fields[0] == "app" and fields[1] in TARGETS
                    and fields[2].isdecimal()):
                check(fields[1] not in procs, "ambiguous app")
                procs[fields[1]] = fields[2]
                if fields[3].isdecimal():
                    alloc[fields[1]] = int(fields[3])
        check("MemFree" in mem and {"pswpin", "pswpout", "allocstall"} <= vm.keys(),
              "missing memory counters")
        check(not kgsl or "page_alloc" in alloc, "missing GPU counters")
        if not samples:
            start = uptime
        else:
            check(uptime - start > samples[-1]["seconds"], "non-monotonic time")
        item = dict(seconds=round(uptime - start, 2), memory_kib=mem, vm_counters=vm)
        if kgsl:
            item["kgsl_bytes"] = alloc
        samples.append(item)
        identities.append(procs)
    report = {"samples": samples}
    if kgsl:
        report["same_process"] = {
            name: all(name in p and p[name] == identities[0].get(name) for p in identities)
            for name in TARGETS
        }
    return report


def timeline(kgsl):
    boot = identity()
    report = timeline_rows(shell(timeline_query(kgsl), timeout=80), kgsl)
    check(identity() == boot, "boot or device changed during measurement")
    return dict(channel=boot[0], **report)


def collect(kgsl):
    boot = identity()
    result = {"channel": boot[0]}
    line = shell("cat /proc/uptime; cat /proc/vmstat").splitlines()
    result["uptime_seconds"] = int(float(line[0].split()[0]))
    result["vm_counters"] = {k: int(v) for row in line[1:] for k, v in [row.split()]
                             if k in VM_KEYS and v.isdecimal()}
    if kgsl:
        result["kgsl_bytes"] = gpu()
    result.update(aggregate(shell("dumpsys -t 40 meminfo")))
    check(identity() == boot, "boot or device changed during measurement")
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--kgsl", action="store_true",
                     help="Read Qualcomm GPU counters using previously authorized su")
    cli.add_argument("--timeline", action="store_true",
                     help="Use one shell for ten kernel samples about three seconds apart, no PSS scan")
    args = cli.parse_args()
    try:
        data = timeline(args.kgsl) if args.timeline else collect(args.kgsl)
        print(json.dumps(data, sort_keys=True, indent=2))
    except (IndexError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"ERROR {exc}")
