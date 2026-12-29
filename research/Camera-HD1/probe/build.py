#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build the standalone camera test entirely offline. No device access."""
import argparse
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
COMMON = ("Probe.java", "Metrics.java", "Verify.java", "Light.java", "Hardware.java", "CapturePolicy.java")
SURFACE = ("Run.java", "Avc.java", "TexturePipe.java")
DIRECT = ("recorder/Run.java", "recorder/Drain.java", "recorder/Guard.java")
PKG = "org.ctclab.hdsurface"


def check(ok, name):
    if not ok:
        raise RuntimeError(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, default=HERE.parents[1] / "sdk",
                        help="folder containing platform/android.jar and tools")
    parser.add_argument("--jdk", type=Path, default=Path(shutil.which("javac") or "/none").parent.parent)
    parser.add_argument("--test-only", action="store_true")
    parser.add_argument("--recorder", action="store_true", help="gated CAMERA source regression test")
    parser.add_argument("--pair", type=Path, help="check the local system/ directory against the asset")
    parser.add_argument("--out", type=Path, default=HERE, help="existing APK output directory")
    args = parser.parse_args()
    sdk = args.sdk.resolve(strict=True)
    platform = sdk / "platform" / "android.jar"
    tools = sdk / "tools"
    jdk = args.jdk.resolve(strict=True) / "bin"
    suffix = ".exe" if os.name == "nt" else ""
    files = COMMON + (DIRECT if args.recorder else SURFACE)
    package = "org.ctclab.hdrecorder" if args.recorder else PKG
    out = args.out.resolve(strict=True)
    apk = out / ("hd-recorder.apk" if args.recorder else "hd-surface.apk")
    check(not apk.is_symlink() and apk.resolve().parent == out, "invalid output")
    host = ("Metrics.java", "MetricsTest.java", "CapturePolicy.java", "recorder/Guard.java", "PolicyTest.java")
    inputs = [HERE / f for f in (*files, *host, "AndroidManifest.xml")]
    rules = HERE.parent / "rom/recorder.properties"
    if args.recorder:
        inputs.append(rules)
    check(not args.pair or args.recorder, "--pair requires --recorder")
    check(all(f.resolve() == f and f.is_file() for f in inputs), "missing or linked source")
    check(platform.is_file(), "missing android.jar")
    with tempfile.TemporaryDirectory(prefix=".local-", dir=out) as td:
        tmp = Path(td)
        env = dict(os.environ, PROBE_PASS=secrets.token_urlsafe(24), ANDROID_USER_HOME=td,
                   ANDROID_PREFS_ROOT=td, TEMP=td, TMP=td, TMPDIR=td, JAVA_HOME=str(jdk.parent))
        env.pop("CLASSPATH", None)
        for v in ("JDK_JAVA_OPTIONS", "_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS"):
            env.pop(v, None)
        jargs = ["-XX:-UsePerfData", "-Djava.io.tmpdir=" + td, "-Duser.home=" + td]
        vmargs = ["-J" + arg for arg in jargs]
        java = [jdk / ("java" + suffix), *jargs]
        # This test deliberately calls the deprecated Camera1 interface.
        javac = [jdk / ("javac" + suffix), *vmargs, "-encoding", "UTF-8", "--release", "8",
                 "-Xlint:all,-options,-try,-deprecation", "-Werror", "-proc:none"]

        def call(*words):
            p = subprocess.run([str(arg) for arg in words], cwd=tmp, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=100)
            msg = p.stdout.decode("utf-8", errors="replace")
            if p.returncode:
                raise RuntimeError(str(words[0]) + " failed\n" + msg[-2500:])
            return msg

        (tmp / "obj").mkdir()
        (tmp / "tests").mkdir()
        call(*javac, "-d", "tests", *(HERE / f for f in host))
        print(call(*java, "-ea", "-cp", "tests", PKG + ".MetricsTest").strip())
        hostargs = [rules] if args.recorder else []
        if args.pair:
            hostargs.append(args.pair.resolve(strict=True))
        print(call(*java, "-ea", "-cp", "tests", PKG + ".PolicyTest", *hostargs).strip())
        for name in (*files, "AndroidManifest.xml"):
            src = HERE / name
            text = src.read_text(encoding="utf-8").replace(PKG, package)
            if args.recorder and name == "AndroidManifest.xml":
                text = text.replace("后摄帧率短测", "相机直录短测")
            (tmp / src.name).write_text(text, encoding="utf-8")
        call(*javac, "-classpath", platform, "-d", "obj", *(tmp / Path(n).name for n in files))
        if args.test_only:
            print("Production sources compiled")
            return
        (tmp / "dex").mkdir()
        call(*java, "-cp", tools / "lib/d8.jar", "com.android.tools.r8.D8", "--release",
             "--lib", platform, "--min-api", "32", "--output", "dex",
             *sorted((tmp / "obj").rglob("*.class")))
        aapt = tools / ("aapt" + suffix)
        align = tools / ("zipalign" + suffix)
        call(aapt, "package", "-M", tmp / "AndroidManifest.xml", "-I", platform, "-F", "base.apk")
        with zipfile.ZipFile(tmp / "base.apk", "a", compression=zipfile.ZIP_DEFLATED) as z:
            z.write(tmp / "dex/classes.dex", "classes.dex")
            if args.recorder:
                z.write(rules, "assets/recorder.properties")
        call(align, "4", "base.apk", "aligned.apk")
        call(jdk / ("keytool" + suffix), *vmargs, "-genkeypair", "-alias", "surface",
             "-keystore", "temporary.p12", "-storetype", "PKCS12", "-keyalg", "RSA",
             "-keysize", "2048", "-storepass:env", "PROBE_PASS", "-validity", "30",
             "-dname", "CN=CTC Local Camera Surface Probe", "-noprompt")
        signer = [*java, "-jar", tools / "lib/apksigner.jar"]
        call(*signer, "sign", "--ks", "temporary.p12", "--ks-pass", "env:PROBE_PASS",
             "--v4-signing-enabled", "false", "--out", "probe.apk", "aligned.apk")
        call(*signer, "verify", "--verbose", "probe.apk")
        call(align, "-c", "4", "probe.apk")
        permissions = call(aapt, "dump", "permissions", "probe.apk")
        check("android.permission.CAMERA" in permissions and
              permissions.count("uses-permission:") == 1, permissions)
        badging = call(aapt, "dump", "badging", "probe.apk")
        check("package: name='" + package + "'" in badging and
              "launchable-activity: name='" + package + ".Probe'" in badging, badging[:512])
        with zipfile.ZipFile(tmp / "probe.apk") as z:
            check(z.testzip() is None and "classes.dex" in z.namelist(), "broken APK")
            dex = z.read("classes.dex")
            asset = "assets/recorder.properties"
            check((asset in z.namelist()) == args.recorder, "invalid test asset")
            if args.recorder:
                check(z.read(asset) == rules.read_bytes(), "incorrect test asset")
            avoid = (b"MetricsTest;", b"PolicyTest;", b"Landroid/media/AudioRecord;", b"setAudioSource",
                     b"setPreviewCallbackWithBuffer", b"Landroid/os/Build;", b"OMX.", b"c2.",
                     b"ro.product.", b"ro.build.")
            direct = (b"Landroid/media/MediaRecorder;", b"recorder.properties", b"unchecked_pair",
                      b"inactive_bridge", b"wrong_camera_build", b"setVideoSource")
            surface = (b"createInputSurface", b"eglPresentationTimeANDROID")
            common = (b"setOneShotPreviewCallback", b"getCodecInfos", b"getNumberOfCameras",
                      b"getCameraInfo", b"getCameraIdList", b"getCapabilitiesForType",
                      b"Landroid/graphics/SurfaceTexture;", b"Landroid/media/MediaExtractor;",
                      b"Landroid/media/MediaMetadataRetriever;")
            for forbidden in avoid + (surface if args.recorder else direct):
                check(forbidden not in dex, "unexpected component " + str(forbidden))
            for required in common + (direct if args.recorder else surface):
                check(required in dex, "missing component " + str(required))
        os.replace(tmp / "probe.apk", apk)
        print("AVC probe verified, CAMERA only. SHA-256", hashlib.sha256(apk.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
