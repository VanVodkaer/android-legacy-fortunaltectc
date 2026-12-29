// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import android.graphics.ImageFormat;
import android.hardware.Camera;
import android.media.Image;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.os.SystemClock;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicReference;
import static org.ctclab.hdsurface.Metrics.require;

/** Reduce preview and decoded Y planes to aggregates. No saved frame data. */
@SuppressWarnings("deprecation")
final class Light {
    interface Pump { void next() throws Exception; }

    static String stats(ByteBuffer y, int first, int width, int height, int row, int pixel) {
        require(width > 0 && height > 0 && first >= 0 && pixel > 0 && row >= width * pixel
            && first + (long)(height - 1) * row + (long)(width - 1) * pixel < y.limit(), "y_bounds");
        int low = 255, high = 0, n = 0, lit = 0;
        double sum = 0, squares = 0;
        for (int j = 0; j < 72; ++j) for (int i = 0; i < 96; ++i) {
            int x = ((2*i + 1) * width) / 192, v = ((2*j + 1) * height) / 144;
            int val = y.get(first + row*v + x*pixel) & 255;
            low = Math.min(low, val);
            high = Math.max(high, val);
            if (val > 32) lit++;
            sum += val;
            squares += val*val;
            n++;
        }
        double mean = sum/n;
        return String.format(Locale.ROOT, "size=%dx%d Y=%.2f sd=%.2f range=%d..%d gt32=%d/%d",
            width, height, mean, Math.sqrt(Math.max(0, squares/n - mean*mean)), low, high, lit, n);
    }

    static String source(Camera camera, Pump pump, Run run) throws Exception {
        Camera.Parameters params = camera.getParameters();
        Camera.Size s = params.getPreviewSize();
        require(params.getPreviewFormat() == ImageFormat.NV21, "not_nv21");
        long start = SystemClock.elapsedRealtime();
        while (SystemClock.elapsedRealtime() - start < 1200) pump.next();
        AtomicReference<String> result = new AtomicReference<>();
        camera.setOneShotPreviewCallback((frame, unused) -> {
            if (frame == null || frame.length != s.width * s.height * 3 / 2) {
                result.set("NV21 length_mismatch=" + (frame == null ? -1 : frame.length));
                return;
            }
            result.set("NV21 bytes=" + frame.length + " " +
                stats(ByteBuffer.wrap(frame), 0, s.width, s.height, s.width, 1));
        });
        try {
            while (result.get() == null && SystemClock.elapsedRealtime() - start < 4100) {
                run.check();
                pump.next();
            }
        } finally {
            camera.setPreviewCallback(null);
        }
        String text = result.get();
        require(text != null && text.startsWith("NV21 bytes="), "source_preview_missing");
        return text;
    }

    static void decode(Run run, RandomAccessFile fd) {
        MediaExtractor ex = new MediaExtractor();
        MediaCodec decoder = null;
        boolean started = false;
        String phase = "extract";
        try {
            fd.seek(0L);
            ex.setDataSource(fd.getFD());
            ex.selectTrack(0);
            MediaFormat f = ex.getTrackFormat(0);
            f.setInteger(MediaFormat.KEY_COLOR_FORMAT, MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible);
            phase = "codec";
            for (String name : Hardware.avc(false, run.w, run.h, 0, 0)) {
                run.check();
                try {
                    decoder = MediaCodec.createByCodecName(name);
                    decoder.configure(f, null, null, 0);
                    decoder.start();
                    started = true;
                    break;
                } catch (java.io.IOException | RuntimeException unavailable) {
                    if (decoder != null) decoder.release();
                    decoder = null;
                }
            }
            require(started, "no_matching_decoder");
            MediaCodecInfo selected = decoder.getCodecInfo();
            String label = "Y_PLANE decoder=" + selected.getName() + " reports_sw=" +
                selected.isSoftwareOnly() + " reports_hw=" + selected.isHardwareAccelerated() + " ";
            phase = "input";
            int queued = 0;
            boolean eos = false;
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            long until = SystemClock.elapsedRealtime() + 3600;
            while (SystemClock.elapsedRealtime() < until) {
                run.check();
                int in = eos ? -1 : decoder.dequeueInputBuffer(10000);
                if (in >= 0) {
                    ByteBuffer data = decoder.getInputBuffer(in);
                    data.clear();
                    int bytes = queued >= 10 ? -1 : ex.readSampleData(data, 0);
                    if (bytes < 0) {
                        decoder.queueInputBuffer(in, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM);
                        eos = true;
                    } else {
                        decoder.queueInputBuffer(in, 0, bytes, ex.getSampleTime(), 0);
                        ex.advance();
                        ++queued;
                    }
                }
                int out = decoder.dequeueOutputBuffer(info, 15000);
                if (out >= 0) {
                    try {
                        if (info.size > 0) {
                            phase = "y_plane";
                            MediaFormat outFormat = decoder.getOutputFormat(out);
                            int color = outFormat.getInteger(MediaFormat.KEY_COLOR_FORMAT);
                            if (color == MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Planar ||
                                color == MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420SemiPlanar) {
                                int stride = outFormat.containsKey("stride") ? outFormat.getInteger("stride")
                                    : outFormat.getInteger(MediaFormat.KEY_WIDTH);
                                ByteBuffer bytes = decoder.getOutputBuffer(out);
                                int left = outFormat.getInteger("crop-left", 0);
                                int top = outFormat.getInteger("crop-top", 0);
                                require(left >= 0 && top >= 0 && left + (long)run.w <= stride, "bad_crop");
                                int offset = Math.toIntExact(bytes.position() + (long)top * stride + left);
                                run.log(label + stats(bytes, offset, run.w, run.h, stride, 1));
                                return;
                            }
                            try (Image frame = decoder.getOutputImage(out)) {
                                require(frame != null, "no_y_image");
                                Image.Plane y = frame.getPlanes()[0];
                                android.graphics.Rect r = frame.getCropRect();
                                int index = y.getBuffer().position() + r.top*y.getRowStride() +
                                    r.left*y.getPixelStride();
                                require(r.width() == run.w && r.height() == run.h, "image_size_changed");
                                run.log(label + stats(y.getBuffer(), index, r.width(), r.height(),
                                    y.getRowStride(), y.getPixelStride()));
                                return;
                            }
                        }
                    } finally {
                        decoder.releaseOutputBuffer(out, false);
                    }
                    if ((info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) break;
                }
            }
            run.log("Y_PLANE no_output");
        } catch (Exception e) {
            String why = e.getMessage();
            if (why == null || !why.matches("[a-zA-Z_]{1,45}")) why = "-";
            run.log("Y_PLANE phase=" + phase + " unavailable=" + e.getClass().getSimpleName()
                + " why=" + why);
        } finally {
            if (decoder != null) {
                if (started) try { decoder.stop(); } catch (RuntimeException ignored) { }
                decoder.release();
            }
            ex.release();
        }
    }
}
