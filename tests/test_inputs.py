"""Exercise the build checks with local fixtures, no compiler or device required."""

import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_kernel
import prepare_android
import prepare_host
import prepare_toolchain


def digest(data):
    return hashlib.sha256(data).hexdigest()


class InputChecks(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name).resolve()

    def archive(self, names):
        archive = self.folder / "gcc.tar.gz"
        with tarfile.open(archive, "w:gz") as out:
            for name in names:
                member = tarfile.TarInfo(name)
                member.size = 1
                out.addfile(member, io.BytesIO(b"x"))
        return archive

    def test_bad_tar_paths(self):
        for names in (["../tool"], ["/bin/tool"], ["a/../b"], ["bin/gcc", "bin/gcc"]):
            with self.subTest(names=names), self.assertRaisesRegex(ValueError, "entry"):
                prepare_toolchain.load_archive(self.archive(names))
        self.assertEqual([f.name for f in self.folder.iterdir()], ["gcc.tar.gz"])

    def test_wrong_toolchain_contents(self):
        # Even the right number of files must fail if the names or bytes differ.
        archive = self.archive(f"bin/file-{i}" for i in range(193))
        with self.assertRaisesRegex(ValueError, "file manifest"):
            prepare_toolchain.load_archive(archive)

    def test_host_inventory(self):
        items = prepare_host.catalog()
        self.assertEqual(sum(len(group) for group in items.values()), 86)
        packages = {name.split("_", 1)[0] for name in items["debs"]}
        self.assertTrue(prepare_host.KERNEL_TOOLS.issubset(packages))
        self.assertEqual(sum(count for count, _ in prepare_host.TREES.values()), 5649)

    def test_missing_and_incorrect_debs_are_rejected_together(self):
        records = {"debs": {"valid.deb": digest(b"valid"), "missing.deb": digest(b"missing")},
                   "lab/debs": {"bad.deb": digest(b"good")}}
        (self.folder / "valid.deb").write_bytes(b"valid")
        (self.folder / "bad.deb").write_bytes(b"wrong")
        with mock.patch.object(prepare_host, "catalog", return_value=records):
            with self.assertRaises(ValueError) as failed:
                prepare_host.plan(self.folder)
        self.assertIn("lab/debs/bad.deb", str(failed.exception))
        self.assertIn("debs/missing.deb", str(failed.exception))
        self.assertNotIn("valid.deb", str(failed.exception))

    def test_overlay_stays_in_the_checkout(self):
        for name in ["../tmp", ".git/HEAD", "build/../../output", ".repo/manifest.xml", "out/x"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                prepare_android.safe(self.folder, name)

    def test_require_separate_input_files(self):
        (self.folder / "build/make/core").mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "requires an external"):
            prepare_android.prepare(self.folder, apply=True)
        with self.assertRaisesRegex(ValueError, "outside"):
            prepare_android.prepare(self.folder, self.folder, apply=True)
        self.assertEqual(list((self.folder / "build/make/core").iterdir()), [])

    def test_reject_unresolved_webview(self):
        data = json.loads((ROOT / "manifests/platform-deps.json").read_bytes())
        for name in data:
            if name.startswith("external/"):
                dest = self.folder / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(b"version https://git-lfs.github.com/spec/v1\n")
        with self.assertRaisesRegex(ValueError, "WebView file"):
            prepare_android.verify_lfs(self.folder)


class KernelPayload(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        folder = Path(work.name).resolve()
        self.board = folder / "board"
        self.board.mkdir()
        self.image, self.config, self.symbols = [folder / n for n in ("Image", "config", "System.map")]
        self.config.write_bytes(b"configuration")
        self.symbols.write_bytes(b"symbols")
        note = bytes.fromhex("04000000 14000000 03000000 474e5500")
        self.prefix = b"start" + note
        self.suffix = b"end"
        original = b"0" * 20
        self.raw = self.prefix + original + self.suffix
        self.image.write_bytes(self.raw)
        record = {
            "offset": len(self.prefix), "size": len(self.raw), "build_id": original.hex(),
            "image": digest(self.raw), "before": digest(self.prefix), "after": digest(self.suffix),
            "config": digest(self.config.read_bytes()), "map": digest(self.symbols.read_bytes()),
        }
        (self.board / "payloads.json").write_text(json.dumps({"test": record}), encoding="utf-8")
        patch = mock.patch.object(build_kernel, "ROOT", folder)
        patch.start()
        self.addCleanup(patch.stop)

    def check(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return build_kernel.verify_payload("test", self.image, self.config, self.symbols)

    def test_local_id_is_reported_but_never_overwritten(self):
        self.assertTrue(self.check())
        local = self.prefix + b"1" * 20 + self.suffix
        self.image.write_bytes(local)
        self.assertFalse(self.check())
        self.assertEqual(self.image.read_bytes(), local)

    def test_changed_header_code_and_tail_are_rejected(self):
        for position in (0, len(self.prefix) - 1, -1):
            changed = bytearray(self.raw)
            changed[position] ^= 1
            self.image.write_bytes(changed)
            with self.subTest(byte=position), self.assertRaises(ValueError):
                self.check()

    def test_changed_companion_files_are_rejected(self):
        for path in (self.config, self.symbols):
            original = path.read_bytes()
            path.write_bytes(b"different")
            with self.subTest(name=path.name), self.assertRaisesRegex(ValueError, "System.map"):
                self.check()
            path.write_bytes(original)


if __name__ == "__main__":
    unittest.main()
