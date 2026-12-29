# SPDX-License-Identifier: Apache-2.0
"""Cross-check HD1 source, numeric observations and release records without ADB."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import tempfile
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
HD = ROOT / "research/Camera-HD1"
REPORTS = HD / "verification"
ROM = HD / "rom"


def load(name):
    return json.loads((REPORTS / (name + "-hd1.json")).read_bytes())


class CameraHD1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = load("image")
        cls.phone = load("phone")
        cls.installed = load("install")
        cls.release = load("release")
        cls.stable = json.loads((ROOT / "manifests/release-c4.4.json").read_bytes())
        cls.rom = runpy.run_path(str(ROM / "build.py"))

    def test_inventory(self):
        check = runpy.run_path(str(REPORTS / "verify.py"))
        for name in ("image", "phone", "release", "install"):
            report = REPORTS / (name + "-hd1.json")
            self.assertEqual(hashlib.sha256(report.read_bytes()).hexdigest(),
                             check["PINNED"]["Verification/" + report.name])
        self.assertEqual(check["SYSTEM"], self.image["system"])
        self.assertEqual(self.phone["candidate_system"], self.image["system"])
        self.assertEqual(self.phone["candidate_zip"], self.release["full"]["sha256"])
        self.assertEqual(self.phone["candidate_channel"], self.image["channel"])
        self.assertEqual(self.stable["full"]["system"], self.image["parent"])
        self.assertEqual(self.phone["stable_system"], self.image["parent"])
        self.assertNotEqual(self.image["parent"], self.image["system"])
        self.assertEqual(set(self.release), {"NoRoot", "Magisk311", "full"})
        for name, row in self.release.items():
            with self.subTest(variant=name):
                self.assertEqual(row["system"], self.image["system"])
                self.assertEqual(row["tests"], 38 if name == "full" else 20)
                self.assertEqual(row["entries"]["boot.img"], self.stable[name]["entries"]["boot.img"])
                self.assertEqual(row["boot"], row["entries"]["boot.img"]["sha256"])
                self.assertEqual("system.img" in row["entries"], name == "full")
                self.assertEqual(row["changes"], ["system", "boot"] if name == "full" else ["boot"])
        self.assertEqual(self.release["full"]["entries"]["system.img"],
                         {"sha256": self.image["system"], "size": self.image["size_bytes"]})

    def test_only_the_camera_pair_and_channel_change(self):
        pair = self.rom["PAIR"]
        edits = {row["file"].removeprefix("/system/"): row for row in self.image["edits"]}
        self.assertEqual(len(self.image["edits"]), 3)
        self.assertEqual(set(edits), set(pair) | {"build.prop"})
        self.assertEqual(set(self.image["abi"]), set(pair))
        for path, digest in pair.items():
            edit = edits[path]
            self.assertEqual(edit["old"], self.rom["ORIGINAL"][path])
            self.assertEqual(edit["new"], digest)
            self.assertEqual(edit["mode"], "100644")
            self.assertEqual(edit["uid"], "0")
            self.assertEqual(edit["gid"], "0")
            self.assertTrue(edit["context"].startswith("u:object_r:vendor_"))
            self.assertEqual(digest, self.image["abi"][path]["sha256"])
            self.assertGreater(self.image["abi"][path]["exports"], 0)
        self.assertIn("lib/libhwui.so", self.image["unchanged"])
        self.assertIn("vendor/lib/libOmxVenc.so", self.image["unchanged"])
        self.assertTrue(set(edits).isdisjoint(self.image["unchanged"]))

    def test_trial_scope_and_return(self):
        self.assertFalse(self.phone["full_image_installed"])
        phone = self.phone["phone"]
        for key in ("boot_changed", "system_partition_written", "recovery_changed",
                    "recordings_retained", "camera_server_pid_changed",
                    "media_server_pid_changed", "audio_tested", "continuous_recording_test",
                    "sensor_resolution_chart", "front_tested_on_hd1"):
            self.assertIs(phone[key], False, key)
        self.assertIs(phone["original_libraries_and_loaded_inodes_verified"], True)
        self.assertIs(phone["old_build_refused_before_recording"], True)
        self.assertIs(phone["both_cameras_idle_at_handoff"], True)
        self.assertIn("1920x1080", phone["camera1_rear_new_preview"])
        self.assertNotIn("1920x1080", phone["camera2_rear_mediacodec"])

    def test_installation_matches_trial_libraries_and_final_zip(self):
        installed = self.installed
        stable = json.loads((ROOT / "manifests/device-c4.4.json").read_bytes())
        self.assertTrue(installed["full_image_installed"])
        self.assertEqual(installed["previous_package_sha256"], self.stable["full"]["sha256"])
        self.assertEqual(installed["package_sha256"], self.phone["candidate_zip"])
        self.assertEqual(installed["previous"], self.phone["stable_channel"])
        self.assertEqual(installed["channel"], self.phone["candidate_channel"])
        self.assertEqual(installed["rev"], int(self.phone["board_revision"], 16))
        self.assertEqual(installed["model"], self.phone["device"])
        self.assertEqual(installed["codename"], self.phone["device_name"])
        self.assertEqual(installed["bootloader"], self.phone["bootloader"])
        for name in ("boot_sha256", "recovery_sha256", "kernel", "sdk", "selinux", "magisk"):
            self.assertEqual(installed[name], stable[name])
        self.assertEqual(installed["installer"]["written_partitions"], ["system"])
        self.assertEqual(installed["installer"]["exit"], 0)
        self.assertFalse(installed["installer"]["data_wipe"])
        self.assertFalse(installed["pending_recovery_request"])
        self.assertEqual(installed["independent_readback_exit"], 0)
        self.assertEqual(installed["write_bytes"], self.image["size_bytes"])
        for name in ("system_sha256", "running_system_sha256"):
            self.assertEqual(installed[name], self.image["system"])
        self.assertEqual([b["trigger"] for b in installed["boots"]],
                         ["reboot_from_recovery", "normal_android_reboot"])
        for boot in installed["boots"]:
            self.assertEqual(boot["channel"], installed["channel"])
            self.assertTrue(boot["boot_completed"] and boot["wifi_validated"] and boot["camera_pair_mapped"])
        camera = installed["camera"]
        self.assertEqual(camera["mapped_sha256"], self.rom["PAIR"])
        self.assertTrue(camera["inode_match"])
        self.assertEqual(camera["temporary_bind_mounts"], 0)
        self.assertEqual(camera["parameters"], {"ctc-wrapper-generation": "hd1", "ctc-recording-bridge": "hd1"})
        self.assertEqual(set(camera["camera1_rear_hd_preview_and_video"]),
                         {"1280x720", "1440x1080", "1920x1080"})

    def test_installed_system_has_separate_capture_scope(self):
        data = self.installed
        self.assertFalse(data["post_install_recording_test"])
        self.assertFalse(data["continuous_recording_test"])
        self.assertEqual(data["recordings_during_update"], 0)
        self.assertTrue(data["camera"]["both_cameras_idle"])
        self.assertTrue(self.phone["trials"])
        self.assertNotIn("trials", data)
        self.assertTrue(data["installer"]["boot_reused"])
        self.assertEqual(data["installer"]["readback"], ["system", "boot"])

    def test_repo_verifier_rejects_mismatched_install_record(self):
        release = runpy.run_path(str(ROOT / "scripts/verify.py"))["release"]
        self.assertEqual(release("C4.4-HD1"), self.release)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(release.__globals__, ROOT=Path(tmp).resolve()):
            folder = Path(tmp) / REPORTS.relative_to(ROOT)
            folder.mkdir(parents=True)
            for name in ("image-hd1.json", "release-hd1.json"):
                (folder / name).write_bytes((REPORTS / name).read_bytes())
            for field, value, error in (("running_system_sha256", self.image["parent"], "system readback"),
                                        ("full_image_installed", False, "installation"),
                                        ("pending_recovery_request", True, "installation"),
                                        ("installer", dict(self.installed["installer"], boot_reused=False),
                                         "installation"),
                                        ("camera", dict(self.installed["camera"], temporary_bind_mounts=2),
                                         "loaded libraries")):
                record = {**self.installed, field: value}
                (folder / "install-hd1.json").write_text(json.dumps(record), encoding="utf8")
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, error):
                    release("C4.4-HD1")
            (folder / "release-hd1.json").write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "release manifest"):
                release("C4.4-HD1")

    def test_trials_have_real_sample_timing(self):
        trials = self.phone["trials"]
        self.assertEqual([t["index"] for t in trials], list(range(1, 10)))
        self.assertEqual(Counter(t["method"] for t in trials), {"direct": 7, "surface": 2})
        for t in trials:
            with self.subTest(trial=t["index"]):
                self.assertEqual(t["mp4"], t["sps_display"])
                self.assertEqual(t["mp4"], t["decoded"])
                w, h = t["mp4"]
                self.assertEqual(t["sps_coded"], [w, (h + 15) // 16 * 16])
                self.assertEqual(t["decoded_frames"], 3)
                self.assertEqual(len(t["rgb_means"]), 3)
                self.assertGreater(t["sync_samples"], 0)
                intervals = t["frames"] - 1
                duration = t["last_pts_us"] - t["first_pts_us"]
                self.assertGreater(duration, 7_000_000)
                self.assertAlmostEqual(intervals * 1_000_000 / duration, t["fps"], delta=0.0005)
                self.assertGreaterEqual(t["max_gap_us"] * intervals, duration)
                if t["nv21_length"] is not None:
                    pw, ph = t["preview"]
                    self.assertEqual(t["nv21_length"], pw * ph * 3 // 2)
                    self.assertEqual(t["nv21_y"]["samples"], 6912)
                if t["lighting"] == "lit":
                    self.assertGreater(min(t["rgb_means"]), 0)
                    self.assertGreater(t["nv21_y"]["sd"], 0)
        self.assertEqual(trials[0]["rgb_means"], [0, 0, 0])
        direct = [t for t in trials if t["method"] == "direct" and t["lighting"] == "lit"]
        self.assertEqual({tuple(t["mp4"]) for t in direct}, {(1280, 720), (1920, 1080)})
        self.assertTrue(all(29.9 < t["fps"] < 30.1 for t in direct))
        self.assertTrue(any(t["preview"] == [640, 360] and t["mp4"] == [1920, 1080] for t in direct))
        decoded = next(t for t in direct if t["software_y"] is not None)
        self.assertEqual(decoded["nv21_length"], 3110400)
        self.assertAlmostEqual(decoded["nv21_y"]["mean"], decoded["software_y"]["mean"], delta=1.0)
        self.assertLess(trials[-1]["fps"], 28.0)

    def test_developer_apks_do_not_branch_on_identity(self):
        src = HD / "probe"
        manifest = ET.parse(src / "AndroidManifest.xml").getroot()
        key = "{http://schemas.android.com/apk/res/android}name"
        self.assertEqual([p.attrib[key] for p in manifest.findall("uses-permission")],
                         ["android.permission.CAMERA"])
        for path in src.rglob("*.java"):
            with self.subTest(source=path.name):
                code = path.read_text(encoding="utf8")
                for identity in ("device", "device_name", "bootloader", "stable_channel", "candidate_channel"):
                    self.assertNotIn(self.phone[identity].lower(), code.lower())
                self.assertNotRegex(code, r"\bBuild\s*\.|android\.os\.Build\b|ro\.product\.|ro\.build\.")
                self.assertNotRegex(code, r'Camera\.open\(\s*\d+|getCameraCharacteristics\(\s*"\d+"')
                self.assertNotRegex(code, r'createByCodecName\(\s*"|"(?:OMX|c2)\.')
                self.assertNotIn("ctc-recording-bridge", code)
        for run in ("Run.java", "recorder/Run.java"):
            self.assertIn("Hardware.rear()", (src / run).read_text(encoding="utf8"))

    def test_regression_manifest_is_not_an_app_switch(self):
        src = HD / "probe"
        lines = (ROM / "recorder.properties").read_text(encoding="ascii").splitlines()
        pairs = [line.split("=", 1) for line in lines if line and not line.startswith("#")]
        rules = dict(pairs)
        self.assertEqual(len(pairs), 8)
        self.assertEqual(len(rules), 8)
        self.assertEqual({rules[f"file.{i}"].lstrip("/"): rules[f"digest.{i}"] for i in (0, 1)},
                         self.rom["PAIR"])
        self.assertEqual({rules[f"param.{i}"]: rules[f"value.{i}"] for i in (0, 1)},
                         {"ctc-recording-bridge": "hd1", "ctc-wrapper-generation": "hd1"})
        direct = (src / "recorder/Run.java").read_text(encoding="utf8")
        self.assertLess(direct.index("guard.checkFiles("), direct.index("record(preview, fd)"))
        self.assertEqual(direct.count("guard.checkLive("), 2)
        self.assertNotIn("MediaRecorder.VideoSource", (src / "Run.java").read_text(encoding="utf8"))
        self.assertIn("MediaRecorder.VideoSource.CAMERA", direct)

    def test_new_document_links(self):
        for page in HD.rglob("*.md"):
            for href in re.findall(r"\[[^\]\n]+\]\(([^)]+)\)", page.read_text(encoding="utf8")):
                with self.subTest(page=page.name, href=href):
                    dest = (page.parent / href).resolve()
                    self.assertTrue(dest.is_relative_to(ROOT))
                    self.assertTrue(dest.is_file())


if __name__ == "__main__":
    unittest.main()
