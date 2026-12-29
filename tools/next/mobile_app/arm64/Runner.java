package org.ctclab.bits;

import android.os.Build;
import android.os.Process;

final class Runner {
    static final boolean SIMULATED=false;
    private final Main page;
    Runner(Main page) {this.page=page;}
    void start(){
        try{
            if(!Process.is64Bit())throw new IllegalStateException();
            Engine.start(false);
            page.running(this,"原生 ARM64  ·  Android "+Build.VERSION.RELEASE+"  ·  JNI 64 位");
        }catch(LinkageError | RuntimeException e){page.ended(this,"此设备未能加载 ARM64 计算库");}
    }
    void send(String line){page.answer(this,Engine.answer(line));}
    void close(){}
}
