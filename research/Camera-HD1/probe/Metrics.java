// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import java.nio.ByteBuffer;
import java.util.Locale;

/** Pure Java. Never stretch, invent or re-order a sample timestamp. */
final class Metrics {
    static void require(boolean condition, String reason) {
        if (!condition) throw new IllegalArgumentException(reason);
    }

    static int visible(int coded, int from, int through) {
        require(coded > 0 && from >= 0 && through >= from && through < coded, "invalid_track_crop");
        return through - from + 1;
    }

    static final class Clock {
        final long[] us = new long[1024];
        int n, over100, gapEndIndex;
        long maximum;

        void add(long sample) {
            require(n < us.length && sample >= 0, "invalid_time_or_sample_limit");
            if (n != 0) {
                long gap = sample - us[n - 1];
                require(gap > 0, "nonmonotonic_time");
                if (gap > maximum) {
                    gapEndIndex = n;
                    maximum = gap;
                }
                if (gap > 100000) over100++;
            }
            us[n++] = sample;
        }

        long offset(int index) {
            require(index >= 0 && index < n, "missing_timestamp");
            return us[index] - us[0];
        }

        double fps() {
            return n < 2 ? 0 : (n - 1) * 1000000.0 / offset(n - 1);
        }

        long drift(Clock other) {
            require(n > 1 && n == other.n, "frame_count_mismatch");
            long max = 0;
            for (int i = 0; i < n; i++) {
                max = Math.max(max, Math.abs(offset(i) - other.offset(i)));
            }
            return max;
        }

        String summary() {
            return String.format(Locale.ROOT,
                "n=%d fps=%.3f first_us=%d last_us=%d max_gap_us=%d gap_end=%d over100ms=%d",
                n, fps(), n == 0 ? -1 : us[0], n == 0 ? -1 : us[n - 1], maximum, gapEndIndex, over100);
        }
    }

    /** H.264 SPS coded frame size and display crop. Handles Annex B, one NAL, or avcC. */
    static final class Sps {
        final int codedW, codedH, width, height, profile, level;

        static Sps parse(ByteBuffer csd) {
            require(csd != null && csd.remaining() > 5 && csd.remaining() <= 65536, "missing_sps");
            byte[] raw = new byte[csd.remaining()];
            csd.duplicate().get(raw);
            if (raw[0] == 1) {
                require(raw.length >= 9 && (raw[5] & 31) != 0, "avcc_header");
                int end = 8 + ((raw[6] & 255) << 8) + (raw[7] & 255);
                require(end <= raw.length && end > 9, "avcc_length");
                return new Sps(raw, 8, end);
            }
            if ((raw[0] & 31) == 7) return new Sps(raw, 0, raw.length);
            int start = -1;
            for (int i = 0; i + 2 < raw.length; i++) {
                if (raw[i] == 0 && raw[i + 1] == 0 && raw[i + 2] == 1) {
                    if (start >= 0) return new Sps(raw, start, i);
                    int next = i + 3;
                    if (next < raw.length && (raw[next] & 31) == 7) start = next;
                }
            }
            require(start >= 0, "sps_not_found");
            return new Sps(raw, start, raw.length);
        }

        private Sps(byte[] data, int start, int end) {
            require((data[start] & 0x9f) == 7, "not_sps");
            Bits b = new Bits(data, start + 1, end);
            profile = b.read(8);
            b.read(8);
            level = b.read(8);
            require(b.ue() < 32, "sps_id");
            int chroma = 1;
            switch (profile) {
                case 66: case 77: case 88: break;
                case 100: case 110: case 122: case 244: case 44: case 83: case 86:
                case 118: case 128: case 138: case 139: case 134: case 135: case 144:
                    chroma = b.ue();
                    require(chroma <= 3, "chroma_format");
                    boolean separate = chroma == 3 && b.read(1) != 0;
                    b.ue(); b.ue(); b.read(1);
                    if (b.read(1) != 0) {
                        for (int i = 0; i < (chroma == 3 ? 12 : 8); i++) {
                            if (b.read(1) != 0) b.skipScale(i < 6 ? 16 : 64);
                        }
                    }
                    if (separate) chroma = 0;
                    break;
                default: throw new IllegalArgumentException("sps_profile");
            }
            require(b.ue() <= 12, "frame_num");
            int order = b.ue();
            require(order <= 2, "poc_type");
            if (order == 0) b.ue();
            if (order == 1) {
                b.read(1); b.se(); b.se();
                int cycle = b.ue();
                require(cycle < 256, "poc_cycle");
                while (cycle-- > 0) b.se();
            }
            b.ue(); b.read(1);
            int cols = b.ue() + 1;
            int rows = b.ue() + 1;
            int frame = b.read(1);
            require(cols <= 512 && rows <= 512, "sps_too_large");
            if (frame == 0) b.read(1);
            b.read(1);
            codedW = cols * 16;
            codedH = rows * 16 * (2 - frame);
            int horizontal = 0, vertical = 0;
            if (b.read(1) != 0) {
                int unitX = chroma == 1 || chroma == 2 ? 2 : 1;
                int unitY = (chroma == 1 ? 2 : 1) * (2 - frame);
                horizontal = unitX * (b.ue() + b.ue());
                vertical = unitY * (b.ue() + b.ue());
            }
            width = codedW - horizontal;
            height = codedH - vertical;
            require(width > 0 && height > 0, "sps_crop");
        }
    }

    private static final class Bits {
        final byte[] bytes;
        int count, cursor;
        Bits(byte[] nalu, int start, int end) {
            bytes = new byte[end - start];
            int zeros = 0;
            for (int i = start; i < end; i++) {
                int c = nalu[i] & 255;
                if (zeros >= 2 && c == 3) {
                    require(i + 1 < end && (nalu[i + 1] & 255) <= 3, "sps_escaping");
                    zeros = 0;
                    continue;
                }
                bytes[count++] = nalu[i];
                zeros = c == 0 ? zeros + 1 : 0;
            }
        }
        int read(int n) {
            require(cursor + n <= count * 8, "truncated_sps");
            int value = 0;
            for (int k = 0; k < n; k++, cursor++)
                value = (value << 1) | ((bytes[cursor / 8] >> (7 - cursor % 8)) & 1);
            return value;
        }
        int ue() {
            int zeros = 0;
            while (read(1) == 0) require(++zeros <= 24, "golomb_limit");
            return ((1 << zeros) - 1) + read(zeros);
        }
        int se() {
            int n = ue();
            return (n & 1) == 1 ? (n + 1) / 2 : -n / 2;
        }
        void skipScale(int n) {
            int last = 8, next = 8;
            for (int i = 0; i < n; i++) {
                if (next != 0) next = (last + se()) & 255;
                if (next != 0) last = next;
            }
        }
    }

    private Metrics() {}
}
