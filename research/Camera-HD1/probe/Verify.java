// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import android.graphics.Bitmap;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.media.MediaMetadataRetriever;
import java.io.RandomAccessFile;
import java.util.Locale;

import static org.ctclab.hdsurface.Metrics.require;

/** Verify the actual container, AVC bitstream and three decoded samples. */
final class Verify {
    private static final String MIME = "video/avc";
    static void inspect(Run run, RandomAccessFile fd, Metrics.Clock source,
                        Metrics.Clock encoded) throws Exception {
        final Metrics.Clock muxed = new Metrics.Clock();
        fd.seek(0);
        MediaExtractor ex = new MediaExtractor();
        int keys = 0;
        try {
            ex.setDataSource(fd.getFD());
            require(ex.getTrackCount() == 1, "track_count");
            MediaFormat fmt = ex.getTrackFormat(0);
            require(MIME.equals(fmt.getString(MediaFormat.KEY_MIME)), "track_codec");
            int w = fmt.getInteger(MediaFormat.KEY_WIDTH);
            int h = fmt.getInteger(MediaFormat.KEY_HEIGHT);
            int visibleW = w, visibleH = h;
            if (fmt.containsKey("crop-left") || fmt.containsKey("crop-right")
                || fmt.containsKey("crop-top") || fmt.containsKey("crop-bottom")) {
                visibleW = Metrics.visible(w, fmt.getInteger("crop-left"), fmt.getInteger("crop-right"));
                visibleH = Metrics.visible(h, fmt.getInteger("crop-top"), fmt.getInteger("crop-bottom"));
            }
            Metrics.Sps sps = Metrics.Sps.parse(fmt.getByteBuffer("csd-0"));
            run.log("MP4 track=" + w + "x" + h + " visible=" + visibleW + "x" + visibleH +
                " sps_coded=" + sps.codedW + "x" + sps.codedH +
                " sps_cropped=" + sps.width + "x" + sps.height + " profile=" + sps.profile +
                " level=" + sps.level + " bytes=" + fd.length());
            require(visibleW == run.w && visibleH == run.h && sps.width == visibleW && sps.height == visibleH,
                "container_or_sps_size");
            ex.selectTrack(0);
            do {
                long pts = ex.getSampleTime();
                if (pts < 0) break;
                if ((ex.getSampleFlags() & MediaExtractor.SAMPLE_FLAG_SYNC) != 0) keys++;
                require(keys > 0 && ex.getSampleSize() > 0, "unsynced_output");
                muxed.add(pts);
            } while (ex.advance());
        } finally {
            ex.release();
        }
        run.log("EXTRACTED " + muxed.summary() + " sync=" + keys);
        require(muxed.n >= 3 && muxed.offset(muxed.n - 1) >= 7000000L, "too_short");
        if (!Run.DIRECT) {
            require(source != null && encoded != null, "encoder_clock_missing");
            long encDrift = source.drift(encoded), muxDrift = source.drift(muxed);
            run.log("TIMING max_error_us enc=" + encDrift + " mp4=" + muxDrift);
            for (int idx : new int[]{0, muxed.n / 2, muxed.n - 1}) {
                run.log("PTS index=" + idx + " source_us=" + source.us[idx] + " enc_us=" +
                    encoded.us[idx] + " mp4_us=" + muxed.us[idx]);
            }
            require(encDrift <= 2000 && muxDrift <= 2000, "timestamp_changed");
        }
        fd.seek(0);
        MediaMetadataRetriever reader = new MediaMetadataRetriever();
        try {
            reader.setDataSource(fd.getFD());
            for (int i : new int[]{0, muxed.n / 2, muxed.n - 1}) {
                run.check();
                Bitmap bitmap = reader.getFrameAtTime(muxed.us[i],
                    MediaMetadataRetriever.OPTION_CLOSEST);
                require(bitmap != null, "decode_failed");
                try {
                    require(bitmap.getWidth() == run.w && bitmap.getHeight() == run.h,
                        "decoded_dimensions");
                    double sum = 0, squares = 0;
                    for (int y = 1; y < 24; y += 2) {
                        for (int x = 1; x < 32; x += 2) {
                            int rgb = bitmap.getPixel(run.w * x / 32, run.h * y / 24);
                            int light = (77 * ((rgb >> 16) & 255) +
                                150 * ((rgb >> 8) & 255) + 29 * (rgb & 255)) >> 8;
                            sum += light;
                            squares += light * light;
                        }
                    }
                    double mean = sum / 192;
                    double sd = Math.sqrt(Math.max(0, squares / 192 - mean * mean));
                    run.log(String.format(Locale.ROOT, "DECODE index=%d requested_us=%d " +
                        "size=%dx%d mean=%.1f sd=%.1f", i, muxed.us[i], run.w, run.h, mean, sd));
                } finally {
                    bitmap.recycle();
                }
            }
        } finally {
            reader.release();
        }
        run.check();
        run.log("SOURCE_LUMA " + run.sourceLight);
        Light.decode(run, fd);
        run.log(String.format(Locale.ROOT, "CHECK decoded=3/3 measured=%.3f target=%d",
            muxed.fps(), run.fps));
        run.log(String.format(Locale.ROOT, "实际 %.2f 帧/秒，目标 %d 帧/秒。最长间隔 %.1f 毫秒。",
            muxed.fps(), run.fps, muxed.maximum / 1000.0));
    }
}
