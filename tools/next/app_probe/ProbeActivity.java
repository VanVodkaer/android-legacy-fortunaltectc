package org.ctclab.probe;

import android.app.Activity;
import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Bundle;
import android.os.Process;
import android.util.Log;
import android.view.View;

public final class ProbeActivity extends Activity {
    static { System.loadLibrary("ctcprobe"); }
    private static native long compute(int n);

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        int expected = getPackageName().endsWith("64") ? 64 : 32;
        final int bits = Process.is64Bit() ? 64 : 32;
        long answer = compute(2048);
        final int ptr = (int)(answer >>> 32);
        final int sum = (int)answer;
        if (ptr != bits || bits != expected || sum != 2096128) {
            throw new AssertionError("runtime " + bits + ", JNI " + ptr + ", package " + expected + ", sum " + sum);
        }
        final String abi = bits == 64 ? "arm64-v8a" : "armeabi-v7a";
        final String msg = "CTC_PROBE_OK bits=" + bits + " native=" + ptr +
                    " sum=" + sum + " sdk=" + Build.VERSION.SDK_INT + " abi=" + abi;
        Log.i("CtcAppCheck", msg);
        getWindow().setStatusBarColor(Color.rgb(11,28,39));
        getWindow().setNavigationBarColor(Color.rgb(11,28,39));
        setContentView(new Panel(this, bits, abi, sum));
    }

    private static final class Panel extends View {
        final int bits, sum;
        final String abi;
        final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        boolean first = true;
        final int mint = 0xff79e5bd, dim = 0xffabbdc9, white = 0xfff5f9fc;
        Panel(Context c, int b, String a, int s) { super(c); bits=b; abi=a; sum=s; }
        void caption(Canvas c, String s, float x, float y, int sz, int color, boolean bold) {
            p.setColor(color); p.setTextSize(sz);
            p.setTypeface(bold ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT);
            c.drawText(s,x,y,p);
        }
        void item(Canvas c, int row, String name, String value) {
            float y=445+row*88;
            p.setColor(0xff305060);
            c.drawRect(43,y-51,497,y-49,p);
            caption(c,name,44,y,23,dim,false);
            p.setTextAlign(Paint.Align.RIGHT);
            caption(c,value,496,y,25,white,true);
            p.setTextAlign(Paint.Align.LEFT);
        }
        @Override protected void onDraw(Canvas c) {
            c.drawColor(0xff0b1c27);
            float scale=Math.min(getWidth()/540f, getHeight()/838f);
            c.save();
            c.translate((getWidth()-540*scale)/2,(getHeight()-838*scale)/2);
            c.scale(scale,scale);
            for (int i=0;i<4;i++) {
                p.setColor(i==2 ? 0xff388e88 : mint);
                int x=44+18*(i%2), y=46+18*(i/2);
                c.drawRoundRect(x,y,x+14,y+14,3,3,p);
            }
            caption(c,"CTC    /    ANDROID LAB",96,72,20,mint,true);
            caption(c,"应用运行验证",43,165,43,white,true);
            caption(c,"QEMU 虚拟机   ·   API " + Build.VERSION.SDK_INT,44,211,23,dim,false);
            p.setColor(0xff123e42);
            c.drawRoundRect(43,250,497,351,19,19,p);
            caption(c,bits+" 位",68,315,41,mint,true);
            caption(c,"原生运算通过",284,310,28,mint,true);
            item(c,0,"进程 ABI",abi);
            item(c,1,"指针宽度",bits+" bit");
            item(c,2,"计算范围","0 – 2047");
            item(c,3,"JNI 返回值",String.valueOf(sum));
            caption(c,"仅验证虚拟环境中的应用兼容性",44,798,22,dim,false);
            c.restore();
            if (first) {
                first=false;
                Log.i("CtcAppCheck","CTC_DRAW_OK bits="+bits+" hw="+c.isHardwareAccelerated()+
                      " size="+getWidth()+"x"+getHeight());
            }
        }
    }
}

