package org.ctclab.bits;
import android.os.Build;
import android.os.Process;
import android.os.SystemClock;
import android.util.Log;

final class Runner {
    static final boolean SIMULATED=false;
    private final Main page;
    Runner(Main page){this.page=page;}
    void start(){
        long t=SystemClock.elapsedRealtimeNanos();
        try {
            if(Process.is64Bit())throw new IllegalStateException();
            Engine.start(false);
            Log.i("WeichiLocal","READY_ARMV7_JNI32 us="+((SystemClock.elapsedRealtimeNanos()-t)/1000));
            page.running(this,"原生 ARMv7  ·  Android "+Build.VERSION.RELEASE+"  ·  JNI 32 位");
        }catch(LinkageError | RuntimeException e){
            page.ended(this,"未能加载 ARMv7 计算库");
        }
    }
    void send(String line){page.answer(this,Engine.answer(line));}
    void close(){}
}

