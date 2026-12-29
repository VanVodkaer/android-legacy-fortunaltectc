package org.ctclab.interfacecheck;
import android.app.Instrumentation;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.os.Build;
import android.os.Bundle;
import android.os.Process;

/** No permissions. Only synthetic in-memory samples on this project's isolated API 32 guest. */
public final class Probe extends Instrumentation {
    int failures=0;
    private interface Part {String collect() throws Exception;}
    private void report(String s) {
        Bundle b=new Bundle();
        b.putString("row",s);
        sendStatus(1,b);
    }
    private void test(String label,Part p) {
        try {report(label+" "+p.collect());}
        catch(Exception | LinkageError e){++failures;report(label+" FAILED "+e.getClass().getSimpleName()+" "+e.getMessage());}
    }
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);start();
    }
    @Override public void onStart() {
        Bundle b=new Bundle();
        if(!"ctcvirt".equals(Build.HARDWARE) || Build.VERSION.SDK_INT!=32 ||
           !("ctcvirt64".equals(Build.DEVICE)||"fortunaltectc".equals(Build.DEVICE))) {
            b.putString("summary","wrong virtual platform");finish(0,b);return;
        }
        int bits=Process.is64Bit()?64:32;
        report("BEGIN sdk=32 device="+Build.DEVICE+" bits="+bits);
        MediaCodecInfo[] list=new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos();
        report("REGULAR_CODECS total="+list.length);
        for(MediaCodecInfo c:list)
            report("CANONICAL "+c.getName()+" "+c.getCanonicalName()+" alias="+c.isAlias()+" hw="+c.isHardwareAccelerated());
        test("aac",()->Frames.audio("audio/mp4a-latm",null));
        test("opus",()->Frames.audio("audio/opus",null));
        test("stereo",()->Stereo.test("audio/mp4a-latm"));
        test("stereo",()->Stereo.test("audio/opus"));
        test("chart",VideoLoop::test);
        test("avc",()->Frames.video(320,240,12));
        report("COMPLETE bits="+bits+" unavailable="+failures);
        b.putString("summary","completed");
        finish(-1,b);
    }
}
