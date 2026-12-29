// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.MediaCodec;
import android.util.Size;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.WindowManager;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;

/** The only entry point. Intent extras can preselect a size or rate, never start a trial. */
public final class Probe extends Activity {
    private final Handler main = new Handler(Looper.getMainLooper());
    private final CapturePolicy.Availability free = new CapturePolicy.Availability();
    private final int[] widths = {640, 1280, 1920};
    private CameraManager manager;
    private boolean listening, resumed;
    volatile boolean available;
    private Run active;
    private Button button;
    private Spinner size, rate;
    private CheckBox once, fixed, hint, small;
    private TextView state, output;
    private CameraManager.AvailabilityCallback availability;

    @Override protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        manager = getSystemService(CameraManager.class);
        ScrollView scroll = new ScrollView(this);
        LinearLayout ui = new LinearLayout(this);
        ui.setOrientation(LinearLayout.VERTICAL);
        int pad = Math.round(12 * getResources().getDisplayMetrics().density);
        ui.setPadding(pad, pad, pad, pad);
        scroll.addView(ui);
        TextView title = new TextView(this);
        title.setText(Run.DIRECT ? "后摄原生直录短测" : "后摄硬编码短测");
        title.setTextSize(21);
        ui.addView(title);
        TextView note = new TextView(this);
        note.setText("请先关闭其他使用相机的应用，确认相机空闲。请对准有光的非隐私物体。每次仅测 8 秒，无声，离开即取消。视频只用于本机校验。");
        ui.addView(note);
        size = select(ui, "640 × 480", "1280 × 720", "1920 × 1080");
        rate = select(ui, "目标 30 帧/秒", "目标 15 帧/秒");
        fixed = toggle(ui, "驱动列出固定帧率时请求该值");
        fixed.setChecked(true);
        hint = toggle(ui, "启用相机录像提示");
        hint.setChecked(true);
        once = toggle(ui, "仅本次尝试未列出的尺寸，可能使相机服务异常");
        small = toggle(ui, "直录时单独使用 640 × 360 预览，录像尺寸保持不变");
        if (!Run.DIRECT) small.setVisibility(View.GONE);
        if (Run.DIRECT) {
            note.append("\n直录需校验配套的相机库和运行时能力。只试支持列表内的尺寸。");
            once.setVisibility(View.GONE);
            hint.setChecked(true);
            hint.setVisibility(View.GONE);
        }
        state = new TextView(this);
        ui.addView(state);
        button = new Button(this);
        button.setFilterTouchesWhenObscured(true);
        button.setOnClickListener(v -> tap());
        ui.addView(button);
        output = new TextView(this);
        output.setTextSize(13);
        ui.addView(output);
        setContentView(scroll);
        preselect(getIntent());
    }

    private Spinner select(LinearLayout ui, String... values) {
        Spinner s = new Spinner(this);
        ArrayAdapter<String> a = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, values);
        a.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        s.setAdapter(a);
        ui.addView(s);
        return s;
    }

    private CheckBox toggle(LinearLayout ui, String title) {
        CheckBox box = new CheckBox(this);
        box.setText(title);
        box.setFilterTouchesWhenObscured(true);
        ui.addView(box);
        return box;
    }

    private void preselect(Intent intent) {
        if (button == null || active != null) return;
        int width = intent.getIntExtra("width", 640);
        int fps = intent.getIntExtra("fps", 30);
        size.setSelection(width == 1920 ? 2 : width == 1280 ? 1 : 0);
        rate.setSelection(fps == 15 ? 1 : 0);
        small.setChecked(Run.DIRECT && intent.getBooleanExtra("compact", false));
        once.setChecked(false);
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        preselect(intent);
    }

    private boolean permission() {
        return checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
    }

    private void listen() {
        if (resumed && !listening && manager != null && permission()) {
            available = false;
            try {
                free.reset(manager.getCameraIdList());
                availability = new CameraManager.AvailabilityCallback() {
                    @Override public void onCameraAvailable(String id) { changed(id, true); }
                    @Override public void onCameraUnavailable(String id) { changed(id, false); }
                    private void changed(String id, boolean value) {
                        if (!listening || this != availability) return;
                        available = free.changed(id, value);
                        refresh();
                    }
                };
                listening = true;
                manager.registerAvailabilityCallback(availability, main);
            } catch (CameraAccessException | RuntimeException unavailable) {
                listening = false;
                available = false;
            }
        }
        refresh();
    }

    void refresh() {
        if (isDestroyed()) return;
        if (button == null) return;
        boolean ready = active == null;
        boolean granted = permission();
        for (View v : new View[]{size,rate,hint,fixed,once,small}) v.setEnabled(ready);
        button.setText(!ready ? "取消测试" : !granted ? "仅申请相机权限" : "开始本次测试");
        button.setEnabled(resumed && (!ready || !granted || (available && !Run.BUSY.get())));
        state.setText(!ready ? "短测中，请保持本页在前台。" :
            !granted ? "授权后仍需手动开始。" :
            Run.BUSY.get() ? "上一轮仍在收尾，暂不能再次测试。" :
            available ? "已枚举的相机报告空闲。请再次确认没有录制任务。" :
            "相机占用或状态未确认，禁止开测。");
    }

    boolean compact() {
        return Run.DIRECT && small.isChecked();
    }

    void reportOutputs(Run trial) {
        try {
            int index = 0;
            for (String id : manager.getCameraIdList()) {
                CameraCharacteristics c = manager.getCameraCharacteristics(id);
                Integer facing = c.get(CameraCharacteristics.LENS_FACING);
                if (facing == null || facing != CameraCharacteristics.LENS_FACING_BACK) continue;
                StreamConfigurationMap stream = c.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
                Size[] sizes = stream == null ? null : stream.getOutputSizes(MediaCodec.class);
                StringBuilder availableSizes = new StringBuilder();
                if (sizes != null) for (Size size : sizes) {
                    if (availableSizes.length() > 0) availableSizes.append(',');
                    availableSizes.append(size.toString());
                }
                trial.log("CAMERA2 rear_index=" + index++ + " level=" +
                    c.get(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL)
                    + " codec_outputs=" + availableSizes);
            }
        } catch (CameraAccessException | RuntimeException unavailable) {
            trial.log("CAMERA2 unavailable=" + unavailable.getClass().getSimpleName());
        }
    }

    private void tap() {
        if (active != null) {
            active.cancel();
            state.setText("正在释放相机。");
            return;
        }
        if (!resumed || !hasWindowFocus()) return;
        if (!permission()) {
            requestPermissions(new String[]{Manifest.permission.CAMERA}, 2);
            return;
        }
        if (!available || !Run.BUSY.compareAndSet(false, true)) return;
        final Run trial = new Run(this, widths[size.getSelectedItemPosition()],
            rate.getSelectedItemPosition() == 1 ? 15 : 30, once.isChecked(), fixed.isChecked(),
            hint.isChecked());
        once.setChecked(false);
        output.setText("");
        active = trial;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        refresh();
        new Thread(trial, Run.DIRECT ? "ctc-MR" : "ctc-GL").start();
    }

    void report(Run run, String text) {
        if (active == run && !isDestroyed()) output.append(text + "\n");
    }

    void finished(Run run) {
        if (active != run) return;
        active = null;
        if (isDestroyed()) return;
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        refresh();
    }

    @Override public void onRequestPermissionsResult(int requestCode, String[] perms, int[] grants) {
        super.onRequestPermissionsResult(requestCode, perms, grants);
        listen();
    }

    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        listen();
    }

    @Override protected void onPause() {
        resumed = false;
        if (active != null) active.cancel();
        if (listening) {
            listening = false;
            manager.unregisterAvailabilityCallback(availability);
        }
        available = false;
        if (once != null) once.setChecked(false);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        super.onPause();
    }
}
