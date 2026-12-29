package org.ctclab.interfacecheck;

import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.os.Build;
import android.os.Process;
import java.util.Locale;

// Only loaded by the offline ctcvirt test fixture, with silence and generated PCM.
// No audio input, audio output, Surface, app installation or external storage.
public final class AudioStandalone {
    private static int skipped = 0;
    private static void out(String s) {
        System.out.println("CTC_MEDIA " + s);
        System.out.flush();
    }
    private static void run(String test, String mime, String decoder, boolean split) {
        try {
            out(test + " " + Frames.audio(mime, null, decoder, split));
        } catch (Exception | LinkageError e) {
            ++skipped;
            out(test + " UNAVAILABLE " + e.getClass().getSimpleName());
        }
    }
    public static void main(String[] args) {
        if (!Build.HARDWARE.equals("ctcvirt") || !Build.DEVICE.equals("fortunaltectc") ||
            Build.VERSION.SDK_INT != 30 || Process.is64Bit() || args.length != 0)
            throw new IllegalStateException("isolated Android R/ARM laboratory required");
        out("SDK=" + Build.VERSION.SDK_INT + " ISA=" + Build.SUPPORTED_ABIS[0]);
        MediaCodecInfo[] enc = new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos();
        out("REGULAR=" + enc.length);
        for (MediaCodecInfo c : enc) {
            out("REGULAR_ENTRY " + c.getName());
            out("CANONICAL " + c.getName() + " " + c.getCanonicalName() +
                " alias=" + c.isAlias() + " hw=" + c.isHardwareAccelerated());
            for (String mime : c.getSupportedTypes()) {
                if (mime.equals("audio/opus") || mime.equals("audio/mp4a-latm") || mime.equals("video/avc"))
                    out("LIST " + mime + " " + (c.isEncoder() ? "encoder " : "decoder ") + c.getName());
            }
        }
        run("aac", "audio/mp4a-latm", null, false);
        run("opus-encode", "audio/opus", "encode-only", false);
        run("opus-default", "audio/opus", null, false);
        run("opus-c2", "audio/opus", "c2.android.opus.decoder", false);
        run("opus-split-omx", "audio/opus", "OMX.google.opus.decoder", true);
        for (String mime : new String[]{"audio/mp4a-latm","audio/opus"}) {
            try {
                out(Stereo.test(mime));
            } catch(Exception | LinkageError e) {
                ++skipped;
                out("SIGNAL_FAIL mime="+mime+" "+e.getClass().getSimpleName()+" "+e.getMessage());
            }
        }
        out("COMPLETE unavailable=" + skipped);
    }
}
