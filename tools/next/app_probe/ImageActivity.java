package org.ctclab.probe;

import android.app.Activity;
import android.os.Bundle;
import android.os.Process;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.content.Context;
import android.view.View;

/** Synthetic cards only. No permissions, storage, camera, network or disk cache. */
public final class ImageActivity extends Activity {
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        int bits = Process.is64Bit() ? 64 : 32;
        if (!getPackageName().endsWith(String.valueOf(bits))) throw new AssertionError("Unexpected ABI");
        setContentView(new Cards(this, bits));
    }
    private static final class Cards extends View {
        private final int bits;
        private final Bitmap[] images=new Bitmap[3];
        private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
        Cards(Context c, int width) {
            super(c);
            bits=width;
            int[] colors=bits==64 ? new int[]{0xff1b5f69,0xff167268,0xff35834b}
                                : new int[]{0xff24456f,0xff594995,0xff964e6f};
            for (int i=0;i<images.length;i++) {
                Bitmap b=Bitmap.createBitmap(1280,720,Bitmap.Config.ARGB_8888);
                Canvas a=new Canvas(b);
                a.drawColor(colors[i]);
                paint.setColor(0x26c3efff);
                for (int j=0; j<6; j++) a.drawCircle(1140,230+i*110,680-90*j,paint);
                paint.setColor(0xffffffff);
                paint.setTextSize(84);
                a.drawText("0"+(i+1),78,544,paint);
                paint.setTextSize(48);
                a.drawText("1280 × 720    /    ARGB",80,620,paint);
                images[i]=b;
            }
        }
        @Override protected void onDraw(Canvas c) {
            c.drawColor(0xff0b1c27);
            float scale=Math.min(getWidth()/540f,getHeight()/838f);
            c.save();
            c.translate((getWidth()-540*scale)/2,(getHeight()-838*scale)/2);
            c.scale(scale,scale);
            paint.setColor(0xfff8fcff);
            paint.setTextSize(30);
            c.drawText("色卡预览     /     "+bits+" 位",70,57,paint);
            for (int i=0;i<images.length;i++) {
                c.save();c.translate(70,91+i*243);c.scale(0.3125f,0.3125f);
                c.drawBitmap(images[i],0,0,null);c.restore();
            }
            c.restore();
        }
    }
}
