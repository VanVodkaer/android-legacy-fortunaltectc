// SPDX-License-Identifier: Apache-2.0
package org.ctclab.hdsurface;

import java.util.HashMap;
import java.util.Map;

/** Pure decisions used by both probes. No model, product or component names. */
final class CapturePolicy {
    private CapturePolicy() {}

    static final class Availability {
        private final Map<String, Boolean> cameras = new HashMap<>();
        void reset(String[] ids) {
            cameras.clear();
            for (String id : ids) if (id != null && !id.isEmpty()) cameras.put(id, false);
        }
        boolean changed(String id, boolean free) {
            if (id != null && !id.isEmpty()) cameras.put(id, free);
            return !cameras.isEmpty() && !cameras.containsValue(false);
        }
    }

    interface LensInfo { boolean isRear(int index); }

    // Camera1 has its own numbered namespace. A bad entry must not hide another lens.
    static int rear(int count, LensInfo info) {
        for (int i = 0; i < count; ++i) {
            try {
                if (info.isRear(i)) return i;
            } catch (RuntimeException unavailable) { /* try the next camera */ }
        }
        throw new IllegalArgumentException("no_rear_camera");
    }

    static boolean color(int[] offered, int required) {
        if (offered != null) for (int value : offered) if (value == required) return true;
        return false;
    }

    // Android can report both flags false for an unclassified codec. Never
    // infer a hardware encoder from its name. Decoder results are labelled.
    static int priority(boolean encode, boolean hardware, boolean software, boolean vendor) {
        if (encode) return hardware && !software ? 0 : -1;
        if (software && !hardware) return 0;
        if (!vendor && !hardware) return 1;
        return vendor ? 3 : 2;
    }
}
