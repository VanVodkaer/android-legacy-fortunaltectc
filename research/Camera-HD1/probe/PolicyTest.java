// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Properties;
import java.util.Random;

/** Host test. No Android APIs, device identity data, actual cameras or external media. */
final class PolicyTest {
    private static int count;
    interface Task { void run() throws Exception; }

    private static void ok(boolean condition) {
        if (!condition) throw new AssertionError("policy " + count);
        ++count;
    }
    private static void reject(Task operation, String message) throws Exception {
        try {
            operation.run();
            throw new AssertionError("expected " + message);
        } catch (IllegalArgumentException expected) {
            ok(message.equals(expected.getMessage()));
        }
    }
    private static InputStream text(String source) {
        return new ByteArrayInputStream(source.getBytes(StandardCharsets.US_ASCII));
    }
    private static void controls() throws Exception {
        CapturePolicy.Availability unit = new CapturePolicy.Availability();
        unit.reset(new String[]{"wide"});
        ok(unit.changed("wide", true));
        ok(!unit.changed("wide", false));
        unit.reset(new String[]{"external-1", "zoom", "face"});
        ok(!unit.changed("zoom", true));
        ok(!unit.changed("face", true));
        ok(unit.changed("external-1", true));
        ok(!unit.changed("other", false));
        ok(unit.changed("other", true));
        unit.reset(new String[0]);
        ok(!unit.changed(null, true));
        ok(CapturePolicy.rear(3, index -> {
            if (index == 0) throw new IllegalStateException();
            return index == 2;
        }) == 2);
        reject(() -> CapturePolicy.rear(0, i -> true), "no_rear_camera");
        reject(() -> CapturePolicy.rear(8, i -> false), "no_rear_camera");
        Random rng = new Random(65409);
        for (int t = 0; t < 1000; ++t) {
            int cameras = 1 + rng.nextInt(20);
            int rear = rng.nextInt(cameras);
            ok(CapturePolicy.rear(cameras, i -> i == rear) == rear);
            int pixel = rng.nextInt();
            ok(CapturePolicy.color(new int[]{pixel - 1, pixel, pixel + 1}, pixel));
            ok(!CapturePolicy.color(new int[]{pixel - 1, pixel + 1}, pixel));
        }
        ok(!CapturePolicy.color(null, 0));
        for (int i = 0; i < 8; ++i) {
            boolean h = (i & 4) != 0, s = (i & 2) != 0, v = (i & 1) != 0;
            ok((CapturePolicy.priority(true, h, s, v) >= 0) == (h && !s));
            ok(CapturePolicy.priority(false, h, s, v) >= 0);
        }
        ok(CapturePolicy.priority(false, false, true, true)
            < CapturePolicy.priority(false, true, false, false));
    }
    private static void gates() throws Exception {
        String asset = "file.0=/vendor/lib/hw/a.so\nparam.0=first\nvalue.0=ready\n"
            + "digest.0=ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb\n"
            + "file.1=/vendor/lib64/b.so\nparam.1=second\nvalue.1=ok\n"
            + "digest.1=3e23e8160039594a33894f6564e1b1348bbd7a0088d42c4acb73eeaed59c009d\n";
        Guard guard = new Guard(text(asset));
        reject(() -> new Guard(text("")), "test_manifest");
        reject(() -> new Guard(text(asset.replace("/hw/a.so", "/../a.so"))), "invalid_rule");
        reject(() -> new Guard(text(asset.replace("=second", "=first"))), "duplicate_rule");
        reject(() -> new Guard(text(asset.replace("ca978", "bad!"))), "invalid_rule");
        reject(() -> guard.checkLive(key -> null), "unchecked_pair");
        guard.checkFiles(path -> text(path.endsWith("a.so") ? "a" : "b"));
        guard.checkLive(key -> key.equals("first") ? "ready" : "ok");
        reject(() -> guard.checkLive(key -> "ready"), "inactive_bridge");
        reject(() -> guard.checkLive(key -> "ok"), "inactive_bridge");
        reject(() -> guard.checkLive(key -> null), "inactive_bridge");
        reject(() -> guard.checkFiles(path -> text("a")), "wrong_camera_build");
        reject(() -> guard.checkLive(key -> "ready"), "unchecked_pair");
        reject(() -> guard.checkFiles(path -> text("b")), "wrong_camera_build");
        reject(() -> guard.checkFiles(path -> new ByteArrayInputStream(new byte[1048577])), "library_size");
    }
    public static void main(String[] args) throws Exception {
        controls();
        gates();
        if (args.length != 0) {
            Path asset = Paths.get(args[0]);
            Guard guard;
            try (InputStream in = Files.newInputStream(asset)) { guard = new Guard(in); }
            Properties rules = new Properties();
            try (InputStream in = Files.newInputStream(asset)) { rules.load(in); }
            reject(() -> guard.checkLive(key -> null), "unchecked_pair");
            if (args.length == 2) {
                Path system = Paths.get(args[1]);
                guard.checkFiles(name -> Files.newInputStream(system.resolve(name.substring(1))));
                guard.checkLive(key -> rules.getProperty(key.equals(rules.getProperty("param.0"))
                    ? "value.0" : "value.1"));
                reject(() -> guard.checkLive(key -> null), "inactive_bridge");
                System.out.println("Local pair verified against the signed-asset input");
            }
        }
        System.out.println("Capture policy tests passed: " + count);
    }
}
