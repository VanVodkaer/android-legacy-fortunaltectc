// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.media.MediaMuxer;
import android.view.Surface;

import java.io.File;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;

import static org.ctclab.hdsurface.Metrics.require;

/** A hardware-only Surface encoder. The video has no directory entry, even during capture. */
final class Avc implements AutoCloseable {
    private final Run run;
    private final Metrics.Clock encoded = new Metrics.Clock();
    private static final String MIME = "video/avc";
    private static final int LIMIT = 32 * 1024 * 1024;
    private RandomAccessFile fd;
    private MediaMuxer muxer;
    private MediaCodec codec;
    private Thread drain;
    private volatile boolean exit, eos;
    private volatile Exception failure;
    private boolean outputDone, deferred;
    private boolean started;
    Surface surface;

    Avc(Run run) { this.run = run; }

    void open(File cache) throws Exception {
        require(cache.getUsableSpace() >= 64L * 1024 * 1024, "storage_low");
        File f = new File(cache, "surface-test.pending");
        try {
            fd = new RandomAccessFile(f, "rw");
            require(f.delete(), "unlink_failed");
            fd.setLength(0);
        } finally {
            if (f.exists()) require(f.delete(), "cache_cleanup");
        }
        int bps = run.w == 1920 ? 10000000 : run.w == 1280 ? 6000000 : 2000000;
        for (String name : Hardware.avc(true, run.w, run.h, run.fps, bps)) {
            run.check();
            try {
                startEncoder(name, bps);
                break;
            } catch (java.io.IOException | RuntimeException unavailable) {
                run.log("ENC component=" + name + " unavailable=" + unavailable.getClass().getSimpleName());
                shutdownEncoder();
            }
        }
        require(started, "no_matching_surface_encoder");
        muxer = new MediaMuxer(fd.getFD(), MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
        drain = new Thread(this::pump, "ctc-output");
        drain.start();
    }

    private void startEncoder(String name, int bps) throws java.io.IOException {
        codec = MediaCodec.createByCodecName(name);
        MediaCodecInfo info = codec.getCodecInfo();
        require(info.isEncoder() && info.isHardwareAccelerated() && !info.isSoftwareOnly(),
            "hardware_encoder_required");
        MediaFormat format = MediaFormat.createVideoFormat(MIME, run.w, run.h);
        format.setInteger(MediaFormat.KEY_COLOR_FORMAT,
            MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
        format.setInteger(MediaFormat.KEY_BIT_RATE, bps);
        format.setInteger(MediaFormat.KEY_FRAME_RATE, run.fps);
        format.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL, 1);
        codec.configure(format, null, null, MediaCodec.CONFIGURE_FLAG_ENCODE);
        surface = codec.createInputSurface();
        codec.start();
        started = true;
        run.log("ENC name=" + info.getName() + " hw=true bitrate=" + bps);
    }

    private void pump() {
        int track = -1;
        try {
            MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
            int total = 0;
            while (!exit) {
                int id = codec.dequeueOutputBuffer(info, 20000L);
                if (id == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    require(track < 0, "multiple_formats");
                    MediaFormat format = codec.getOutputFormat();
                    require(MIME.equals(format.getString(MediaFormat.KEY_MIME)), "output_codec");
                    track = muxer.addTrack(format);
                    muxer.start();
                } else if (id >= 0) {
                    try {
                        if (info.size > 0 && (info.flags & MediaCodec.BUFFER_FLAG_CODEC_CONFIG) == 0) {
                            require(track >= 0 && info.size <= LIMIT - total, "muxer_or_space_limit");
                            ByteBuffer out = codec.getOutputBuffer(id);
                            require(out != null, "empty_avc_output");
                            encoded.add(info.presentationTimeUs);
                            muxer.writeSampleData(track, out, info);
                            total += info.size;
                        }
                        if ((info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) {
                            eos = true;
                            break;
                        }
                    } finally {
                        codec.releaseOutputBuffer(id, false);
                    }
                }
            }
        } catch (Exception problem) {
            failure = problem;
            run.wake();
        } finally {
            try {
                if (track >= 0) muxer.stop();
            } catch (Exception problem) {
                if (failure == null) failure = problem;
            } finally {
                synchronized (this) {
                    outputDone = true;
                    if (deferred) {
                        try {
                            dispose();
                            run.outputReleased();
                        } catch (Exception error) {
                            run.log("FAIL stage=deferred_release");
                        }
                    }
                }
            }
        }
    }

    void healthy() throws Exception {
        if (failure != null) throw failure;
        require(!eos, "unexpected_eos");
    }

    void finish() throws Exception {
        healthy();
        codec.signalEndOfInputStream();
        drain.join(5000L);
        require(!drain.isAlive(), "eos_timeout");
        if (failure != null) throw failure;
        require(eos, "no_eos");
        shutdownEncoder();
        run.log("ENCODED " + encoded.summary());
    }

    private void shutdownEncoder() {
        if (surface != null) {
            surface.release();
            surface = null;
        }
        if (codec != null) {
            if (started) try { codec.stop(); } catch (RuntimeException ignored) {}
            started = false;
            codec.release();
            codec = null;
        }
        if (muxer != null) {
            muxer.release();
            muxer = null;
        }
    }

    void verify(Metrics.Clock source) throws Exception {
        Verify.inspect(run, fd, source, encoded);
    }

    private void dispose() throws Exception {
        try {
            shutdownEncoder();
        } finally {
            if (fd != null) fd.close();
        }
    }

    @Override public void close() throws Exception {
        exit = true;
        if (drain != null) {
            try { drain.join(1500L); }
            catch (InterruptedException stop) { Thread.currentThread().interrupt(); }
            synchronized (this) {
                // The camera is already closed. Don't race a pending native write or
                // start another test until the output thread has finished cleanup.
                if (!outputDone && drain.isAlive()) {
                    deferred = run.outputPending = true;
                    run.log("WAIT output_cleanup_pending=1");
                    throw new IllegalStateException("drain_stalled");
                }
            }
        }
        dispose();
    }
}
