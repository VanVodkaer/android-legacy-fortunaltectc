"""Offline checks for the C4.3 entry point and the FB1 installer fixture."""

import contextlib
import gzip
import hashlib
import io
import os
from pathlib import Path
import struct
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools/next/ctc_trial12")]
sys.path.insert(0, str(ROOT / "tools/next/ctc_display12"))
import quick_header
import prepare_installer
import reproduce
import verify


class BuildTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()

    def test_installer_uses_declared_dependencies(self):
        inputs = verify.load("manifests/build-inputs.json")["inputs"]
        for name, sha in prepare_installer.ARCHIVES.items():
            self.assertEqual(inputs[f"{reproduce.HW1}/Source/downloads/{name}"]["sha256"], sha)
        self.assertEqual(inputs[prepare_installer.FB1]["sha256"], prepare_installer.FB1_SHA)
        for name, sha in prepare_installer.SOURCES.items():
            self.assertEqual(verify.sha(ROOT / "tools" / name), sha)

    def test_running_device_matches_release_payloads(self):
        check = verify.load("manifests/device-c4.3.json")["runtime_readback"]
        entries = verify.release()["full"]["entries"]
        self.assertEqual(check["boot"]["image"], entries["boot.img"])
        self.assertEqual(check["system"]["image"], entries["system.img"])
        self.assertEqual(check["recovery"]["image"]["sha256"], prepare_installer.RECOVERY_SHA)
        self.assertEqual(check["system"]["partition_size"], entries["system.img"]["size"])
        self.assertTrue(check["system"]["read_only_mount"])
        for part in ("boot", "recovery"):
            self.assertLessEqual(check[part]["image"]["size"], check[part]["partition_size"])
            self.assertTrue(check[part]["unchanged_since_update"])

    def test_reject_untrusted_recovery_before_opening_tar(self):
        f = self.root / prepare_installer.FB1
        f.parent.mkdir(parents=True)
        f.write_bytes(b"bad")
        with mock.patch.object(tarfile, "open") as opened:
            with self.assertRaisesRegex(ValueError, "wrong size"):
                prepare_installer.read_fb1(self.root)
            opened.assert_not_called()

    def test_can_never_export_to_an_existing_directory(self):
        out = self.root / "output"
        self.assertEqual(reproduce.output_directory(out), out)
        out.mkdir()
        existing = out / "SHA256SUMS.txt"
        existing.write_bytes(b"keep")
        with self.assertRaisesRegex(ValueError, "new output"):
            reproduce.output_directory(out)
        self.assertEqual(existing.read_bytes(), b"keep")

    def test_clean_build_environment(self):
        workspace = self.root / "workspace"
        inputs = self.root / "local inputs"
        with mock.patch.dict(os.environ, {"TOP": "previous", "CTC_INPUT_ROOT": "previous",
                                          "ANDROID_SERIAL": "ignored", "PYTHONPATH": "ignored"}):
            env = reproduce.environment(inputs, workspace)
        self.assertEqual(env["CTC_INPUT_ROOT"], str(inputs))
        self.assertEqual(env["TOP"], str(workspace))
        self.assertEqual(env["TD"], str(ROOT / "tools/next"))
        self.assertNotIn("ANDROID_SERIAL", env)
        self.assertNotIn("PYTHONPATH", env)

    def test_r3_changes_only_selected_blocks(self):
        # An 8 KiB system with a one-block delta, using the real stream reader.
        home = self.root / "SM-G5309W-Lab"
        home.mkdir()
        r2, r3 = home / "base.tar.gz", home / "patch.gz"
        raw = b"x" * 8192
        replacement = b"y" * 4096
        with tarfile.open(r2, "w:gz") as tar:
            item = tarfile.TarInfo("demo/system.ext4")
            item.size = len(raw)
            tar.addfile(item, io.BytesIO(raw))
        r3.write_bytes(gzip.compress(b"CTCVM001" + struct.pack("<I", 1) + replacement))
        expected = raw[:4096] + replacement
        settings = dict(HOME=home, R2=r2, R3=r3, SIZE=len(raw), STEP=len(raw),
                        R2_ARCHIVE=verify.sha(r2), P3=verify.sha(r3),
                        R2_HASH=hashlib.sha256(raw).hexdigest(),
                        R3_HASH=hashlib.sha256(expected).hexdigest())
        output = self.root / "system.ext4"
        with mock.patch.multiple(reproduce.labdelta, **settings), contextlib.redirect_stdout(io.StringIO()):
            reproduce.restore_r3(self.root, output)
            self.assertEqual(output.read_bytes(), expected)
            r3.write_bytes(b"changed")
            other = self.root / "other.ext4"
            with self.assertRaisesRegex(ValueError, "inputs"):
                reproduce.restore_r3(self.root, other)
            self.assertFalse(other.exists())

    def test_ui_layout_rejects_unknown_dex_before_relocation(self):
        with self.assertRaisesRegex(ValueError, "unexpected single-worker DEX"):
            quick_header.release_layout(b"dex\n039\x00" + bytes(104))

    def test_ui_constructor_matches_once(self):
        start = (".method public constructor <init>(Landroid/content/Context;"
                 "Landroid/util/AttributeSet;)V\n")
        anchor = "    .line 121\n    const-class p1, Lcom/android/systemui/plugins/ActivityStarter;"
        end = "\n.end method\n"
        original = start + anchor + end
        result = quick_header.patch(original)
        self.assertEqual(result.count("->emptyList()"), 1)
        self.assertEqual(result.count("->mRssiIgnoredSlots:"), 1)
        self.assertTrue(result.endswith(anchor + end))
        for invalid in (result, start + end, start + anchor + "\n" + anchor + end):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                quick_header.patch(invalid)

    def test_export_checksums(self):
        exports = []
        for name in ("full.zip", "NoRoot.zip", "Magisk311.zip"):
            p = self.root / name
            p.write_bytes(name.encode("ascii"))
            exports.append((p, verify.sha(p)))
        out = self.root / "new"
        reproduce.export(exports, out)
        rows = (out / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines()
        self.assertEqual(rows, [f"{sha}  {p.name}" for p, sha in exports])
        for p, sha in exports:
            self.assertEqual(verify.sha(out / p.name), sha)


if __name__ == "__main__":
    unittest.main()
