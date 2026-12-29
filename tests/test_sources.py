"""Host-only tests. No release images, phone, ADB server or network needed."""

import contextlib
import hashlib
import io
import runpy
import shutil
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import warnings
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_kernel
import export_sources
import restore_arm64
import restore_legacy_kernel
import verify


class RepositoryTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "Git is needed only for archived patches")
    def test_experimental_revisions(self):
        data = export_sources.revisions()
        self.assertEqual(len(data), 82)
        self.assertEqual(len(set(data.values())), 55)
        self.assertEqual(sum(name.startswith("lab/") for name in data), 26)
        self.assertEqual(len({name.split("/")[0] for name in data if not name.startswith("lab/")}), 16)
        for name, content in data.items():
            if name.endswith(".py"):
                compile(content, name, "exec")
        self.assertEqual(data["Display-pre01/backend.py"], data["Display-pre02/backend.py"])
        self.assertNotEqual(data["Display-pre01/backend.py"], data["Display-pre04/backend.py"])

    def test_package_manifest(self):
        packages = verify.release()
        self.assertEqual(packages["full"]["entries"]["system.img"]["size"], 1468006400)
        self.assertNotEqual(packages["NoRoot"]["entries"]["boot.img"],
                            packages["Magisk311"]["entries"]["boot.img"])
        for key in ("NoRoot", "Magisk311"):
            self.assertNotIn("system.img", packages[key]["entries"])
            self.assertEqual(packages[key]["changes"], ["boot"])

    def test_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self.assertEqual(verify.local(root, "source/file.c"), root / "source/file.c")
            for name in ("", ".", "/root/file", "..", "../a", "a/../b", ".git/config",
                         ".GiT/config", "a/.REPO/x", "a. /x", "a/.repo/b", r"C:\x", "D:/x", r"..\x", "x:alternate", "a//b"):
                with self.subTest(path=name), self.assertRaises(ValueError):
                    verify.local(root, name)

    def test_input_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "real").mkdir()
            try:
                (root / "alias").symlink_to(root / "real", target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"cannot create symlinks on this host ({exc})")
            with self.assertRaises(ValueError):
                verify.local(root, "alias/file.c")

    def test_older_kernel_inputs(self):
        trees = verify.load("legacy/kernels/trees.json")
        archives = {item["source"]: item for item in verify.load("sources/upstream-archives.json")}
        self.assertEqual(set(trees), {"kernel14", "kernel17", "kernel18"})
        for key, spec in trees.items():
            with self.subTest(branch=key):
                self.assertEqual(spec["archive_sha256"], archives[spec["archive"]]["sha256"])
                for name, digest in spec["inputs"].items():
                    self.assertEqual(verify.sha(verify.local(ROOT, name)), digest)
                self.assertTrue(set(spec["patches"]) <= set(spec["inputs"]))
                if "post_patch" in spec:
                    self.assertIn(spec["post_patch"], spec["inputs"])
                with tempfile.TemporaryDirectory() as tmp, mock.patch("subprocess.run") as run:
                    source = Path(tmp).resolve()
                    (source / spec["archive"]).write_bytes(b"not an upstream archive")
                    with self.assertRaisesRegex(ValueError, "upstream archive"):
                        restore_legacy_kernel.restore(key, source, source / "output")
                    run.assert_not_called()
                    self.assertFalse((source / "output").exists())

    def test_kernel_rejects_unverified_archive_before_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            archive = root / "unknown.tar.gz"
            archive.write_bytes(b"unverified")
            with mock.patch.object(build_kernel.subprocess, "run") as run:
                with self.assertRaisesRegex(ValueError, "SHA-256"):
                    build_kernel.restore(archive, root / "tree", "twrp")
                run.assert_not_called()
            self.assertFalse((root / "tree").exists())

    def test_export_cannot_clobber_a_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            with self.assertRaisesRegex(ValueError, "new directory"):
                export_sources.export("fb1", folder)
            self.assertEqual(list(folder.iterdir()), [])

    def test_export_preserves_bytes(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            dest = Path(tmp).resolve() / "fb1"
            export_sources.export("fb1", dest)
            self.assertEqual((dest / "Source/config").read_bytes(), (ROOT / "recovery/config").read_bytes())

    def test_layout_keys(self):
        data = verify.load("manifests/layouts.json")
        self.assertEqual({k: len(v) for k, v in data.items()},
                         {"a53": 24, "c4.2": 56, "c4.3": 189, "fb1": 13, "hw1": 45, "lab": 727})
        for mapping in data.values():
            self.assertEqual(len(mapping), len({k.casefold() for k in mapping}))
            for name, source in mapping.items():
                self.assertTrue((ROOT / source).is_file(), name)

    def test_archived_arm64_delta(self):
        meta = restore_arm64.references()
        self.assertEqual((meta["base_files"], meta["result_files"]), (46328, 46353))
        self.assertEqual(len(meta["changed"]), 99)
        self.assertEqual(sum(before is None for before, _ in meta["changed"].values()), 25)
        self.assertTrue(all(after for _, after in meta["changed"].values()))

    def test_virtual_android13_requirements(self):
        # This compatibility matrix belongs to the virtual target only.
        source = ROOT / "research/Android13-A53/Source"
        fn = runpy.run_path(str(ROOT / "tools/next/series13/checkmatrix.py"))["check"]
        spec = verify.load("research/Android13-A53/Source/requirements.json")
        version = tuple(int(n) for n in spec["release"].split("."))
        self.assertEqual(fn(source / "matrix-7.xml", source / "kernel.config", version), spec)
        self.assertFalse(spec["mismatches"])

    def test_source_tree_revision_chain(self):
        nodes = verify.load("kernel/overlay.json")["overlays"]
        for variant, names in build_kernel.PLANS.items():
            last = verify.load("kernel/overlay.json")["upstream"]["tree"]
            for name in names:
                self.assertEqual(nodes[name]["before"], last, variant)
                last = nodes[name]["after"]

    def test_quoted_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            a = folder / "中文 文件"
            a.write_bytes(b"abc")
            verify.checked(a, {"size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()})
            a.write_bytes(b"abd")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                verify.checked(a, {"size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()})


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.enterContext(mock.patch.object(verify, "ROOT", self.root))
        self.enterContext(mock.patch.object(verify, "SOURCE_DIRS", ("manifests", "tests")))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.index = self.root / verify.SOURCE_INDEX
        self.index.parent.mkdir()
        self.folder = self.root / "tests"
        self.folder.mkdir()
        for name in ("alpha.py", "Zeta.py"):
            (self.folder / name).write_bytes(b"value = 1\n")

    def test_same_bytes_across_platforms_and_repeat_runs(self):
        hashes = verify.syntax_and_files()
        self.assertEqual(list(hashes), ["tests/Zeta.py", "tests/alpha.py"])
        verify.write_snapshot(hashes)
        digest = hashlib.sha256(b"value = 1\n").hexdigest()
        expected = f"{digest}  tests/Zeta.py\n{digest}  tests/alpha.py\n".encode()
        self.assertEqual(self.index.read_bytes(), expected)
        verify.snapshot(verify.syntax_and_files())
        with mock.patch.object(Path, "replace", side_effect=AssertionError("rewrote identical file")):
            verify.write_snapshot(verify.syntax_and_files())

    def test_detect_changed_missing_or_duplicate_source(self):
        hashes = verify.syntax_and_files()
        verify.write_snapshot(hashes)
        with self.assertRaisesRegex(ValueError, "changed or added"):
            verify.snapshot({**hashes, "tests/Zeta.py": "0" * 64})
        with self.assertRaisesRegex(ValueError, "missing source file"):
            verify.snapshot({})
        self.index.write_bytes(self.index.read_bytes() * 2)
        with self.assertRaises(ValueError):
            verify.snapshot(hashes)

    def test_failed_scan_cannot_rewrite_index(self):
        self.index.write_bytes(b"keep\n")
        for name in ("local.properties", "demo.apk", ".env.local", "capture.mp4", "sample.db"):
            with self.subTest(name=name):
                file = self.folder / name
                file.write_bytes(b"test\n")
                with self.assertRaisesRegex(ValueError, "local or generated"):
                    verify.write_snapshot(verify.syntax_and_files())
                self.assertEqual(self.index.read_bytes(), b"keep\n")
                file.unlink()

    def test_replacement_failure_preserves_original(self):
        self.index.write_bytes(b"keep\n")
        with mock.patch.object(Path, "replace", side_effect=OSError("write failed")):
            with self.assertRaisesRegex(OSError, "write failed"):
                verify.write_snapshot(verify.syntax_and_files())
        self.assertEqual(self.index.read_bytes(), b"keep\n")
        self.assertEqual(list(self.index.parent.iterdir()), [self.index])


class PackageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.archive = Path(folder.name) / "package.zip"
        self.data = b"fixture"

    def emit(self, members=("boot.img",)):
        with zipfile.ZipFile(self.archive, "w") as z, warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=UserWarning, message="Duplicate name:")
            for name in members:
                z.writestr(name, self.data)
        entry = {"size": len(self.data), "sha256": hashlib.sha256(self.data).hexdigest()}
        self.info = {"zip": self.archive.name, "bytes": self.archive.stat().st_size,
                     "sha256": verify.sha(self.archive), "entries": {"boot.img": entry}}

    def check(self):
        with contextlib.redirect_stdout(io.StringIO()):
            verify.verify_zip(self.archive, {"test": self.info})

    def test_valid_archive(self):
        self.emit()
        self.check()
        self.assertEqual(list(self.archive.parent.iterdir()), [self.archive])

    def test_duplicate_and_unexpected_entries(self):
        for names in [("boot.img", "boot.img"), ("../boot.img",), ("boot.img", "extra")]:
            self.emit(names)
            with self.subTest(names=names), self.assertRaisesRegex(ValueError, "ZIP members"):
                self.check()

    def test_loss_or_substitution(self):
        self.emit()
        self.archive.write_bytes(self.archive.read_bytes()[:-1])
        with self.assertRaisesRegex(ValueError, "package size"):
            self.check()
        self.emit()
        self.info["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.check()

    def test_inner_hash(self):
        self.emit()
        self.info["entries"]["boot.img"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "boot.img"):
            self.check()


if __name__ == "__main__":
    unittest.main()
