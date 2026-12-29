// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import java.nio.ByteBuffer;
import java.util.Random;

/** Offline-only tests. Production APK intentionally excludes this class. */
public final class MetricsTest {
    private static int checks;
    private static void ok(boolean condition) {
        checks++;
        if (!condition) throw new AssertionError("check " + checks);
    }

    private static ByteBuffer hex(String text) {
        ByteBuffer out = ByteBuffer.allocate(text.length() / 2 + 2);
        out.putShort((short)0xbeef);
        for (int i = 0; i < text.length(); i += 2)
            out.put((byte)Integer.parseInt(text.substring(i, i + 2), 16));
        out.position(2);
        return out.asReadOnlyBuffer();
    }

    private static void rejects(Runnable call) {
        try { call.run(); }
        catch (IllegalArgumentException expected) { checks++; return; }
        throw new AssertionError("accepted invalid sample");
    }

    private static void checkSps(String nal, int w, int h, int paddedHeight, int profile) {
        String avcC = "01" + nal.substring(2, 8) + "ffe1" + String.format("%04x", nal.length()/2);
        for (String frame : new String[]{nal, "000001"+nal, "00000001"+nal+"0000000168aa",
                avcC+nal+"01000268aa", "00000109f000000001"+nal}) {
            ByteBuffer bb = hex(frame);
            Metrics.Sps s = Metrics.Sps.parse(bb);
            ok(bb.position() == 2);
            ok(s.profile == profile && s.width == w && s.height == h);
            ok(s.codedW == w && s.codedH == paddedHeight);
        }
    }

    public static void main(String[] args) {
        // libopenh264, one synthetic black frame. Only its SPS is stored here.
        checkSps("6742c01e8c680a03db0101e1108d40", 640, 480, 480, 66);
        checkSps("674d4c1f8c6805005bb0101e1108d4", 1280, 720, 720, 77);
        checkSps("67640c28ac18d00f0044fcb8080f08846a", 1920, 1080, 1088, 100);
        checkSps("6742c0288c680780227e5c0407844235", 1920, 1080, 1088, 66);
        ok(Metrics.visible(1088, 0, 1079) == 1080);
        ok(Metrics.visible(1088, 4, 1083) == 1080);
        rejects(() -> Metrics.visible(1088, 0, 1088));
        rejects(() -> Metrics.visible(1088, -1, 1078));
        rejects(() -> Metrics.visible(1088, 1080, 6));
        for (String bad : new String[]{"", "00000001", "000001674d0000", "01640028ffe1ffff0011",
                "00000168aabbcc", "e742c0288c680780227e5c0407844235",
                "6742002800000000000000", "6742002800000308"}) {
            rejects(() -> Metrics.Sps.parse(hex(bad)));
        }
        Random rng = new Random(850);
        for (int i = 0; i < 5000; i++) {
            byte[] garbage = new byte[6 + rng.nextInt(94)];
            rng.nextBytes(garbage);
            garbage[0] = 0x67;
            garbage[1] = i % 2 == 0 ? (byte)100 : (byte)66;
            try {
                Metrics.Sps result = Metrics.Sps.parse(ByteBuffer.wrap(garbage));
                ok(result.width > 0 && result.width <= result.codedW &&
                    result.height > 0 && result.height <= result.codedH);
            } catch (IllegalArgumentException ignored) { checks++; }
        }
        Metrics.Clock a = new Metrics.Clock(), b = new Metrics.Clock(), c = new Metrics.Clock();
        for (int frame = 0; frame <= 240; frame++) {
            long t = frame * 1000000L / 30;
            a.add(40000000000L + t);
            b.add(t + (frame % 4));
            c.add(100000L + t + (frame >= 100 ? 600000 : 0));
        }
        ok(a.n == 241 && a.fps() == 30.0 && a.maximum == 33334);
        ok(a.drift(b) == 3 && a.drift(c) == 600000 && c.over100 == 1 && c.fps() < 30);
        ok(c.gapEndIndex == 100 && c.maximum == 633333);
        rejects(() -> b.add(8000000));
        rejects(() -> a.add(-1));
        rejects(() -> a.drift(new Metrics.Clock()));
        Metrics.Clock full = new Metrics.Clock();
        for (int i = 0; i < 1024; i++) full.add(i);
        rejects(() -> full.add(1024));
        System.out.println("SPS dimensions, malformed inputs and timestamps passed. Checks " + checks);
    }
}
