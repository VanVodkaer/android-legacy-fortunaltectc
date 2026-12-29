// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import android.hardware.Camera;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;
import static org.ctclab.hdsurface.Metrics.require;

/** Only one foreground trial per process. A pause invalidates it permanently. */
@SuppressWarnings("deprecation")
final class Run implements Runnable {
    static final boolean DIRECT = false;
    static final AtomicBoolean BUSY = new AtomicBoolean();
    final int w, h, fps;
    private final boolean tryOnce, fixed, hint;
    private final Probe activity;
    private final long id = SystemClock.elapsedRealtime();
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Object signal = new Object();
    private volatile boolean cancelled;
    private volatile int cameraError;
    volatile boolean outputPending;
    private boolean attemptedFixed;
    private int callbacks;
    private String phase = "setup";
    String sourceLight;

    Run(Probe view, int width, int rate, boolean allow, boolean requestFixed, boolean recording) {
        activity = view;
        require(width == 640 || width == 1280 || width == 1920, "unsupported_dimensions");
        require(rate == 15 || rate == 30, "unsupported_rate");
        w = width;
        h = width == 640 ? 480 : width == 1280 ? 720 : 1080;
        fps = rate;
        tryOnce = allow;
        fixed = requestFixed;
        hint = recording;
    }

    void log(String record) {
        Log.i("CtcHdSurface", id + " " + record);
        main.post(() -> activity.report(this, record));
    }

    void wake() {
        synchronized (signal) { signal.notifyAll(); }
    }

    void cancel() {
        cancelled = true;
        wake();
    }

    void outputReleased() {
        BUSY.set(false);
        main.post(activity::refresh);
    }

    void check() {
        require(!cancelled, "cancelled");
        require(cameraError == 0, "camera_error_" + cameraError);
        require(SystemClock.elapsedRealtime() - id < 30000L, "trial_timeout");
    }

    @Override public void run() {
        boolean ok = false;
        try {
            log("BEGIN requested=" + w + "x" + h + " fps=" + fps +
                " try_once=" + tryOnce + " fixed=" + fixed + " hint=" + hint);
            check();
            activity.reportOutputs(this);
            Metrics.Clock capture = new Metrics.Clock();
            try (Avc avc = new Avc(this)) {
                phase = "configure_AVC";
                avc.open(activity.getCacheDir());
                check();
                try (TexturePipe egl = new TexturePipe()) {
                    phase = "EGL";
                    egl.open(avc.surface, w, h);
                    record(egl, avc, capture);
                }
                check();
                phase = "EOS";
                avc.finish();
                check();
                phase = "verify";
                avc.verify(capture);
            }
            check();
            ok = true;
        } catch (Exception | LinkageError problem) {
            String reason = problem instanceof IllegalArgumentException ? problem.getMessage() : null;
            if (reason == null || !reason.matches("[a-zA-Z0-9_]{1,64}")) reason = "-";
            String extra = problem instanceof android.media.MediaCodec.CodecException
                ? " codec_error=" + ((android.media.MediaCodec.CodecException)problem).getErrorCode() : "";
            log("FAIL stage=" + phase + " type=" + problem.getClass().getSimpleName() +
                " why=" + reason + " camera_error=" + cameraError + extra);
        } finally {
            log("END transport_ok=" + ok + " stopped=" + cancelled);
            if (!outputPending) BUSY.set(false);
            main.post(() -> activity.finished(this));
        }
    }

    private void record(TexturePipe egl, Avc avc, Metrics.Clock capture) throws Exception {
        phase = "rear_available";
        check();
        int rear = Hardware.rear();
        log("CAMERA1 rear=" + rear);
        require(activity.available, "camera_busy");
        phase = "camera_open";
        Camera camera = Camera.open(rear);
        boolean preview = false;
        try {
            check();
            camera.setErrorCallback((code, unused) -> { cameraError = code; wake(); });
            phase = "configure_camera";
            configure(camera);
            check();
            phase = "bind_texture";
            camera.setDisplayOrientation(0);
            camera.setPreviewTexture(egl.input);
            verifySize(camera, "bound");
            egl.input.setOnFrameAvailableListener(unused -> {
                synchronized (signal) {
                    callbacks++;
                    signal.notifyAll();
                }
            }, main);
            check();
            phase = "start_preview";
            camera.startPreview();
            preview = true;
            verifySize(camera, "active");
            phase = "source_luma";
            sourceLight = Light.source(camera, () -> {
                check();
                synchronized (signal) {
                    if (callbacks == 0) signal.wait(50L);
                    if (callbacks == 0) return;
                    callbacks = 0;
                }
                egl.acquire();
            }, this);
            log(sourceLight);
            phase = "record";
            log("CAPTURE duration_ms=8000");
            Metrics.Clock wall = new Metrics.Clock();
            int seen = 0, repeats = 0;
            long begin = SystemClock.elapsedRealtime();
            long deadline = begin + 3500;
            long firstNs = -1, lastNs = -1;
            while (true) {
                check();
                avc.healthy();
                long now = SystemClock.elapsedRealtime();
                if (firstNs >= 0 && now - begin >= 8000) break;
                require(now < deadline, "source_stalled");
                synchronized (signal) {
                    if (callbacks == seen) {
                        signal.wait(60L);
                        continue;
                    }
                    seen = callbacks;
                }
                long stamp = egl.acquire();
                long received = SystemClock.elapsedRealtimeNanos();
                // A callback may arrive for a frame already acquired by updateTexImage.
                if (stamp == lastNs) {
                    repeats++;
                    continue;
                }
                require(stamp > 0 && stamp > lastNs, "source_clock");
                if (firstNs < 0) {
                    firstNs = stamp;
                    begin = received / 1000000L;
                    log("TRANSFORM " + egl.transform());
                }
                lastNs = stamp;
                deadline = received / 1000000L + 1500;
                capture.add(stamp / 1000);
                wall.add(received / 1000);
                check();
                egl.submit(stamp - firstNs);
            }
            verifySize(camera, "last");
            log("SOURCE " + capture.summary() + " notifications=" + seen +
                " repeated_notifications=" + repeats);
            log("ACQUIRED " + wall.summary());
        } finally {
            try {
                if (preview) camera.stopPreview();
            } finally {
                camera.release();
            }
        }
    }

    private void configure(Camera camera) {
        Camera.Parameters p = camera.getParameters();
        List<Camera.Size> sizes = p.getSupportedPreviewSizes();
        boolean listed = false;
        if (sizes != null) for (Camera.Size s : sizes) listed |= s.width == w && s.height == h;
        Camera.Size current = p.getPreviewSize();
        int[] range = new int[2];
        p.getPreviewFpsRange(range);
        int requested = fps * 1000;
        boolean canFix = false;
        List<int[]> modes = p.getSupportedPreviewFpsRange();
        if (modes != null) for (int[] r : modes) {
            if (r.length == 2 && r[0] == requested && r[1] == requested) canFix = true;
        }
        log("CAMERA listed=" + listed + " initial=" + current.width + "x" + current.height +
            " range=" + range[0] + "-" + range[1] + " fixed_advertised=" + canFix);
        require(listed || tryOnce, "preview_not_listed");
        p.setPreviewSize(w, h);
        p.setPreviewFormat(android.graphics.ImageFormat.NV21);
        p.setRecordingHint(hint);
        attemptedFixed = fixed && canFix;
        if (attemptedFixed) p.setPreviewFpsRange(requested, requested);
        if (fixed && !canFix) log("FPS requested_but_not_advertised=1 kept_default_range=1");
        List<String> flash = p.getSupportedFlashModes();
        if (flash != null && flash.contains(Camera.Parameters.FLASH_MODE_OFF))
            p.setFlashMode(Camera.Parameters.FLASH_MODE_OFF);
        try {
            camera.setParameters(p);
        } catch (RuntimeException error) {
            log("SET_REJECTED requested_dimensions=1 fixed_attempt=" + (fixed && canFix));
            throw error;
        }
        verifySize(camera, "set");
    }

    private void verifySize(Camera camera, String where) {
        Camera.Parameters p = camera.getParameters();
        Camera.Size sz = p.getPreviewSize();
        int[] range = new int[2];
        p.getPreviewFpsRange(range);
        boolean exact = range[0] == fps * 1000 && range[1] == fps * 1000;
        String outcome = !fixed ? "not_requested" : !attemptedFixed ? "unlisted" :
            exact ? "accepted" : "overridden";
        log("READBACK " + where + " size=" + sz.width + "x" + sz.height +
            " range=" + range[0] + "-" + range[1] + " fixed_at_target=" + exact +
            " fixed_request=" + outcome);
        require(sz.width == w && sz.height == h, "preview_size_changed");
        require(p.getFlashMode() == null || Camera.Parameters.FLASH_MODE_OFF.equals(p.getFlashMode()),
            "flash_not_off");
    }
}
