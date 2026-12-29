// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import android.hardware.Camera;
import android.media.MediaRecorder;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;
import java.io.File;
import java.io.FileInputStream;
import java.io.RandomAccessFile;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;
import static org.ctclab.hdsurface.Metrics.require;

/** Foreground-only CAMERA source trial. This APK has no Surface encoder path. */
@SuppressWarnings("deprecation")
final class Run implements Runnable {
    static final boolean DIRECT = true;
    static final AtomicBoolean BUSY = new AtomicBoolean();
    final int w, h, fps;
    private final int pw, ph;
    private final Probe activity;
    private final boolean fixed;
    private final long id = SystemClock.elapsedRealtime();
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Object signal = new Object();
    private volatile boolean cancelled;
    private volatile int cameraError, recorderError;
    private boolean ready;
    private String phase = "setup";
    private Guard guard;
    String sourceLight;

    Run(Probe view, int width, int rate, boolean unlisted, boolean requestFixed, boolean recording) {
        activity = view;
        require(!unlisted && recording, "direct_trial_only");
        require(width == 640 || width == 1280 || width == 1920, "unsupported_dimensions");
        require(rate == 15 || rate == 30, "unsupported_rate");
        w = width;
        h = width == 640 ? 480 : width == 1280 ? 720 : 1080;
        boolean compact = width > 640 && view.compact();
        pw = compact ? 640 : w;
        ph = compact ? 360 : h;
        fps = rate;
        fixed = requestFixed;
    }

    void log(String value) {
        Log.i("CtcHdRecorder", id + " " + value);
        main.post(() -> activity.report(this, value));
    }

    void cancel() {
        cancelled = true;
        synchronized (signal) { signal.notifyAll(); }
    }

    void check() {
        require(!cancelled, "cancelled");
        require(cameraError == 0 && recorderError == 0, "device_error");
        require(SystemClock.elapsedRealtime() - id < 30000L, "trial_timeout");
    }

    private boolean listed(List<Camera.Size> sizes, int width, int height) {
        if (sizes != null) for (Camera.Size s : sizes) {
            if (s.width == width && s.height == height) return true;
        }
        return false;
    }

    private void configure(Camera camera) {
        Camera.Parameters p = camera.getParameters();
        guard.checkLive(p::get);
        List<Camera.Size> previews = p.getSupportedPreviewSizes();
        log("HAL1 preview_720=" + listed(previews, 1280, 720)
            + " preview_4_3=" + listed(previews, 1440, 1080)
            + " preview_1080=" + listed(previews, 1920, 1080));
        require(listed(p.getSupportedVideoSizes(), w, h), "video_not_listed");
        require(listed(previews, pw, ph), "preview_not_listed");
        p.setPreviewSize(pw, ph);
        p.setPreviewFormat(android.graphics.ImageFormat.NV21);
        p.setRecordingHint(true);
        List<Integer> rates = p.getSupportedPreviewFrameRates();
        require(rates != null && rates.contains(fps), "fps_not_listed");
        p.setPreviewFrameRate(fps);
        boolean matched = false;
        List<int[]> modes = p.getSupportedPreviewFpsRange();
        if (fixed && modes != null) for (int[] range : modes) {
            if (range.length == 2 && range[0] == fps * 1000 && range[0] == range[1]) {
                p.setPreviewFpsRange(range[0], range[1]);
                matched = true;
                break;
            }
        }
        List<String> flashes = p.getSupportedFlashModes();
        if (flashes != null && flashes.contains(Camera.Parameters.FLASH_MODE_OFF)) {
            p.setFlashMode(Camera.Parameters.FLASH_MODE_OFF);
        }
        camera.setParameters(p);
        log("PARAMETERS size=" + w + "x" + h + " fps=" + fps + " fixed_request=" + matched);
    }

    private void readback(Camera camera) {
        Camera.Parameters p = camera.getParameters();
        guard.checkLive(p::get);
        Camera.Size actual = p.getPreviewSize();
        int[] range = new int[2];
        p.getPreviewFpsRange(range);
        require(actual.width == pw && actual.height == ph, "preview_size_changed");
        require(p.getFlashMode() == null || Camera.Parameters.FLASH_MODE_OFF.equals(p.getFlashMode()),
            "flash_not_off");
        log("READBACK bridge=verified preview=" + actual.width + "x" + actual.height
            + " range=" + range[0] + "-" + range[1]);
    }

    private long consume(Drain preview) throws Exception {
        check();
        synchronized (signal) {
            if (!ready) signal.wait(40L);
            if (!ready) return -1;
            ready = false;
        }
        preview.input.updateTexImage();
        return preview.input.getTimestamp();
    }

    private void record(Drain preview, RandomAccessFile fd) throws Exception {
        int rear = Hardware.rear();
        log("CAMERA1 rear=" + rear);
        phase = "open_camera";
        check();
        require(activity.available, "camera_busy");
        Camera camera = Camera.open(rear);
        MediaRecorder recorder = null;
        boolean started = false;
        try {
            phase = "active_libraries";
            camera.setErrorCallback((code, unused) -> cameraError = code);
            configure(camera);
            check();
            phase = "preview";
            camera.setDisplayOrientation(0);
            camera.setPreviewTexture(preview.input);
            preview.input.setOnFrameAvailableListener(unused -> {
                synchronized (signal) {
                    ready = true;
                    signal.notifyAll();
                }
            }, main);
            camera.startPreview();
            readback(camera);
            long limit = SystemClock.elapsedRealtime() + 3500;
            while (consume(preview) <= 0) {
                require(SystemClock.elapsedRealtime() < limit, "preview_not_ready");
            }
            check();
            phase = "source_luma";
            sourceLight = Light.source(camera, () -> consume(preview), this);
            log(sourceLight);
            check();
            phase = "recorder";
            int bits = w == 1920 ? 17000000 : w == 1280 ? 12000000 : 3000000;
            recorder = new MediaRecorder();
            recorder.setOnErrorListener((m, code, extra) -> recorderError = code == 0 ? -1 : code);
            camera.unlock();
            recorder.setCamera(camera);
            recorder.setVideoSource(MediaRecorder.VideoSource.CAMERA);
            recorder.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
            recorder.setVideoSize(w, h);
            recorder.setVideoFrameRate(fps);
            recorder.setVideoEncodingBitRate(bits);
            recorder.setVideoEncoder(MediaRecorder.VideoEncoder.H264);
            recorder.setMaxDuration(11000);
            recorder.setMaxFileSize(32L * 1024 * 1024);
            recorder.setOutputFile(fd.getFD());
            phase = "prepare";
            recorder.prepare();
            check();
            phase = "start";
            recorder.start();
            started = true;
            phase = "record";
            long begin = SystemClock.elapsedRealtime();
            long previous = -1;
            int observed = 0;
            while (SystemClock.elapsedRealtime() - begin < 8000) {
                long stamp = consume(preview);
                if (stamp > previous) {
                    observed++;
                    previous = stamp;
                }
            }
            check();
            log("CAMERA_PATH elapsed_ms=" + (SystemClock.elapsedRealtime() - begin)
                + " independent_preview_updates=" + observed + " bitrate=" + bits);
            phase = "stop";
            started = false;
            recorder.stop();
            check();
        } finally {
            try {
                if (recorder != null) {
                    if (started) try { recorder.stop(); } catch (RuntimeException ignored) { }
                    recorder.release();
                }
            } finally {
                camera.release();
            }
        }
    }

    @Override public void run() {
        boolean ok = false;
        try {
            phase = "offline_hash_guard";
            check();
            try (java.io.InputStream asset = activity.getAssets().open("recorder.properties")) {
                guard = new Guard(asset);
            }
            guard.checkFiles(FileInputStream::new);
            check();
            File cache = activity.getCacheDir();
            require(cache.getUsableSpace() >= 64L * 1024 * 1024, "storage_low");
            File tmp = File.createTempFile("cam", ".pending", cache);
            try (RandomAccessFile fd = new RandomAccessFile(tmp, "rw")) {
                require(tmp.delete(), "unlink_failed");
                try (Drain preview = new Drain()) {
                    phase = "init_preview";
                    activity.reportOutputs(this);
                    preview.open(pw, ph);
                    record(preview, fd);
                }
                phase = "verify";
                check();
                Verify.inspect(this, fd, null, null);
            } finally {
                if (tmp.exists()) require(tmp.delete(), "cache_cleanup");
            }
            check();
            ok = true;
        } catch (Exception | LinkageError problem) {
            String reason = problem instanceof IllegalArgumentException ? problem.getMessage() : null;
            if (reason == null || !reason.matches("[a-zA-Z0-9_]{1,64}")) reason = "-";
            if ("offline_hash_guard".equals(phase) || "active_libraries".equals(phase))
                log("未确认配套的相机组件，已停止，未开始直录。");
            log("FAIL stage=" + phase + " type=" + problem.getClass().getSimpleName()
                + " why=" + reason + " camera_error=" + cameraError + " recorder_error=" + recorderError);
        } finally {
            log("END direct_mp4_ok=" + ok + " stopped=" + cancelled);
            BUSY.set(false);
            main.post(() -> activity.finished(this));
        }
    }
}
