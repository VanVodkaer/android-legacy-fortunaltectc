# SPDX-License-Identifier: Apache-2.0
"""Host-only tests of the Rev11 HWUI changes. No device or SDK required."""
import hashlib
import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
MEMORY = ROOT / "tools/next/ctc_memory12"


def load(filename):
    spec = importlib.util.spec_from_file_location(filename, MEMORY / (filename + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MemoryTests(unittest.TestCase):
    def test_pinned_image_chain(self):
        import json
        root = ROOT / "manifests"
        previous = json.loads((root / "release-c4.3.json").read_bytes())
        payload = json.loads((root / "release-c4.4.json").read_bytes())
        native = json.loads((root / "hwui-c4.4.json").read_bytes())
        for name in ("NoRoot", "Magisk311", "full"):
            with self.subTest(name=name):
                old, new = previous[name], payload[name]
                self.assertEqual(old["entries"]["boot.img"], new["entries"]["boot.img"])
                self.assertEqual(new["zip"], old["zip"].replace("-C4.3-", "-C4.4-"))
                self.assertEqual(new["changes"], old["changes"])
                self.assertEqual(new["tests"], 38 if name == "full" else 20)
                self.assertNotEqual(new["sha256"], old["sha256"])
                self.assertEqual(new["system"], native["system"])
        self.assertEqual(native["parent"], previous["full"]["system"])
        self.assertEqual(native["size_bytes"], payload["full"]["entries"]["system.img"]["size"])
        self.assertEqual(native["abi"], {"shared_libraries": 33, "exports": 120,
                                         "added_imports": ["getprogname@LIBC"]})
        self.assertEqual([f["file"] for f in native["edits"]],
                         ["/system/lib/libhwui.so", "/system/build.prop"])
        self.assertEqual([f["context"] for f in native["edits"]],
                         ["u:object_r:system_lib_file:s0", "u:object_r:system_file:s0"])
        for item in native["edits"]:
            self.assertNotEqual(item["old"], item["new"])
            self.assertEqual((item["uid"], item["gid"]), ("0", "0"))

    def test_device_comparisons(self):
        import json
        import statistics
        trace = json.loads((ROOT / "manifests/memory-c4.4.json").read_bytes())
        self.assertEqual(tuple(trace["targets"]), load("measure").TARGETS)
        rows = trace["meminfo"] + trace["timeline"][:4]
        self.assertEqual([x["mode"] for x in rows], [False, True, True, False, True, False, False, True])
        self.assertTrue(all(x["same_processes"] and x["pinyin"] for x in rows))
        for row in trace["timeline"]:
            values = row["values"]
            self.assertEqual(len(values), 10)
            self.assertTrue(all(len(v) == len(trace["trace_columns"]) for v in values))
            self.assertTrue(all(a[0] < b[0] for a, b in zip(values, values[1:])))
            self.assertEqual(row["gpu_mib"], [round((a - b) / 1048576, 2)
                                              for a, b in zip(values[0][6:], values[-1][6:])])
        on = [x["sum_mib"] for x in rows if x["mode"]]
        off = [x["sum_mib"] for x in rows if not x["mode"]]
        self.assertEqual(trace["primary_enabled_mib"], on)
        self.assertEqual(trace["primary_control_mib"], off)
        self.assertGreater(min(on), max(off))
        self.assertAlmostEqual(statistics.median(on), trace["primary_median_enabled_mib"], 2)
        self.assertTrue(trace["timeline"][-1]["factory_defaults"])
        self.assertEqual(trace["fast_return"]["events_while_visible"], 0)
        self.assertEqual([r["home_events"] for r in trace["launcher"]], [0, 1])
        self.assertTrue(all(r["same_home_pid"] for r in trace["launcher"]))

    def test_source_pins(self):
        patcher = load("trim44")
        self.assertEqual(set(patcher.HEADERS), {"IdleState.h", "CtcIdle.inc"})
        for name, digest in patcher.HEADERS.items():
            data = patcher.read_checked(MEMORY / name, digest)
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest)

    def test_incompatible_android_tree(self):
        patcher = load("trim44")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            base, overlay = folder / "base", folder / "changes"
            overlay.mkdir()
            source = base / patcher.SOURCE
            source.parent.mkdir(parents=True)
            source.write_bytes(b"unexpected source")
            with self.assertRaises(ValueError):
                patcher.generate(base, overlay)
            self.assertFalse(any(overlay.iterdir()))
            self.assertEqual(source.read_bytes(), b"unexpected source")

    def test_refuse_in_place(self):
        patcher = load("trim44")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            with self.assertRaisesRegex(ValueError, "separate trees"):
                patcher.generate(base, base)

    def run_cpp(self, unit, modes):
        cxx = shutil.which("g++") or shutil.which("clang++")
        if not cxx:
            self.skipTest("native C++17 compiler required")
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "test.exe"
            subprocess.run([cxx, "-std=c++17", "-Wall", "-Wextra", "-Werror", "-pedantic", "-O2",
                            str(ROOT / "tests" / unit), "-o", str(binary)], check=True, timeout=90)
            for args in modes:
                with self.subTest(unit=unit, args=args):
                    subprocess.run([str(binary), *args], check=True, timeout=20, stdout=subprocess.PIPE)

    def test_idle_state(self):
        self.run_cpp("idle_state.cpp", [()])

    def test_render_thread_adapter(self):
        modes = ("settings search input home switch third-party camera systemui board model memory "
                 "wrong-thread late-thread resumed disabled vulkan gone trimmed").split()
        self.run_cpp("idle_adapter.cpp", [(mode,) for mode in modes])


class MeasureTests(unittest.TestCase):
    ident = "SM-G5309W\nfortunaltectc\n32\n12L-C4.4\n1\n" + "ab45cf07-0516-4801-8916-69860deffca0\n"
    raw = """Total PSS by process:
       54,032K: com.android.settings (pid 14932 / activities)
       50,223K: com.android.settings:aux (pid 9930)
       10,485K: some.other.private.app (pid 5314)
       8,315K: org.fcitx.fcitx5.android (pid 2738)
  Total PSS by OOM adjustment:
       54,032K: com.android.settings (pid 14932)
  Total RAM: 901,880K (status normal)
   Free RAM: 250,534K ( 0K cached pss)
   Used RAM: 645,549K
   Lost RAM: -1,203K
       ZRAM:  10,000K physical used
"""
    vm = "102.30 908.5\nunrelated 111\npgmajfault 503\npswpin 192\n"

    def setUp(self):
        self.sample = load("measure")

    def test_allowlist_summary_and_unprivileged_path(self):
        raw = self.sample
        with patch.object(raw, "shell", side_effect=[self.ident, self.vm, self.raw, self.ident]) as io:
            result = raw.collect(False)
        self.assertEqual([c.args[0] for c in io.call_args_list],
                         [raw.IDENTITY, "cat /proc/uptime; cat /proc/vmstat",
                          "dumpsys -t 40 meminfo", raw.IDENTITY])
        self.assertEqual(result["app_pss_kib"], {"com.android.settings": 54032,
                                                "org.fcitx.fcitx5.android": 8315})
        self.assertEqual(result["vm_counters"], {"pgmajfault": 503, "pswpin": 192})
        self.assertEqual(result["ram_kib"]["Lost RAM"], -1203)
        for private in ("ab45cf07", "14932", "some.other.private", "kgsl", "unrelated", "aux"):
            self.assertNotIn(private, str(result))

    def test_optional_gpu_only_whitelisted_counts(self):
        with patch.object(self.sample, "shell",
                          return_value="page_alloc 12345\ncom.android.settings 992\nother 555\n"):
            self.assertEqual(self.sample.gpu(), {"page_alloc": 12345, "com.android.settings": 992})
        with patch.object(self.sample, "shell", return_value=""):
            with self.assertRaisesRegex(ValueError, "KGSL unavailable"):
                self.sample.gpu()

    def test_timeline_no_root_and_optional_gpu(self):
        parts = []
        for i in range(10):
            parts.append(f"SAMPLE\n{100 + i * 3}.01 90.52\nMemFree: 124 kB\n"
                         "pswpin 0\npswpout 0\nallocstall 0\npage_alloc 345\n"
                         "app com.android.settings 81933 30\napp another.private.app 991 234\n"
                         f"app com.android.launcher3 {21122 + i} 100\n"
                         "app org.fcitx.fcitx5.android 18888 unknown\n")
        output = "".join(parts)
        for mode in (True, False):
            with patch.object(self.sample, "shell", side_effect=[self.ident, output, self.ident]) as io:
                result = self.sample.timeline(mode)
                cmd = io.call_args_list[1].args[0]
                self.assertNotIn("dumpsys", cmd)
                self.assertEqual(cmd.startswith("su -c "), mode)
                self.assertEqual("pidof" in cmd, mode)
            self.assertEqual(result["samples"][-1]["seconds"], 27)
            self.assertEqual(result["samples"][-1]["memory_kib"], {"MemFree": 124})
            self.assertEqual("same_process" in result, mode)
            self.assertEqual("kgsl_bytes" in result["samples"][0], mode)
            for name in ("81933", "another.private.app", "18888", "21122"):
                self.assertNotIn(name, str(result))
            if mode:
                self.assertTrue(result["same_process"]["com.android.settings"])
                self.assertFalse(result["same_process"]["com.android.launcher3"])
                self.assertNotIn("org.fcitx.fcitx5.android", result["samples"][0]["kgsl_bytes"])
        for bad in ("", "".join(parts[1:]), parts[0] * 10, output.replace("allocstall", "invalid")):
            with self.assertRaises(ValueError):
                self.sample.timeline_rows(bad, True)

    def test_mixed_or_incomplete_samples(self):
        for bad in (self.raw + self.raw, self.raw.replace("Free RAM", "Missing"),
                    self.raw.replace("some.other.private.app", "com.android.settings"),
                    self.raw.replace("Total PSS by OOM", "Gone")):
            with self.assertRaises(ValueError):
                self.sample.aggregate(bad)
        for bad in ("SM-G5309", "SM-G5309W-Other"):
            with patch.object(self.sample, "shell", return_value=self.ident.replace("SM-G5309W", bad)):
                with self.assertRaises(ValueError):
                    self.sample.collect(False)
        with patch.object(self.sample, "shell",
                          side_effect=[self.ident, self.vm, self.raw, self.ident.replace("ab45", "baba")]):
            with self.assertRaisesRegex(ValueError, "boot or device"):
                self.sample.collect(False)


if __name__ == "__main__":
    unittest.main()
