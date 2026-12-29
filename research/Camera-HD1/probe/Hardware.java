// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import android.hardware.Camera;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import java.util.ArrayList;
import java.util.List;
import java.util.TreeMap;

/** Capability lookups. Never assume the ID spaces of Camera1 and Camera2 coincide. */
@SuppressWarnings("deprecation")
final class Hardware {
    private Hardware() {}

    static int rear() {
        return CapturePolicy.rear(Camera.getNumberOfCameras(), index -> {
            Camera.CameraInfo info = new Camera.CameraInfo();
            Camera.getCameraInfo(index, info);
            return info.facing == Camera.CameraInfo.CAMERA_FACING_BACK;
        });
    }

    static List<String> avc(boolean encode, int width, int height, int fps, int bitrate) {
        int color = encode ? MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface
                           : MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible;
        TreeMap<Integer, List<String>> groups = new TreeMap<>();
        for (MediaCodecInfo info : new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos()) {
            try {
                if (info.isAlias() || info.isEncoder() != encode) continue;
                int priority = CapturePolicy.priority(encode, info.isHardwareAccelerated(),
                    info.isSoftwareOnly(), info.isVendor());
                if (priority < 0) continue;
                MediaCodecInfo.CodecCapabilities caps = info.getCapabilitiesForType("video/avc");
                if (!CapturePolicy.color(caps.colorFormats, color)) continue;
                MediaCodecInfo.VideoCapabilities v = caps.getVideoCapabilities();
                if (v == null || !v.isSizeSupported(width, height)) continue;
                if (encode && (!v.areSizeAndRateSupported(width, height, fps)
                        || !v.getBitrateRange().contains(bitrate))) continue;
                groups.computeIfAbsent(priority, unused -> new ArrayList<>()).add(info.getName());
            } catch (RuntimeException unsupported) {
                // Non-AVC components and incomplete vendor capability records.
            }
        }
        List<String> result = new ArrayList<>();
        for (List<String> group : groups.values()) result.addAll(group);
        return result;
    }
}
