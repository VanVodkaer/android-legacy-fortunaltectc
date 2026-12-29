package org.ctclab.bits;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.view.View;

/** 高位在左，先读第一行。图形只展示真实计算返回的值。 */
final class Bits extends View {
    private final Paint ink=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF r=new RectF();
    private final float d;
    private String hex;
    Bits(Main activity){
        super(activity);
        d=getResources().getDisplayMetrics().density;
        ink.setTypeface(Typeface.MONOSPACE);
        ink.setTextSize(10*d);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }
    void set(String text){hex=text;invalidate();}
    @Override protected void onDraw(Canvas c){
        super.onDraw(c);
        float unit=(getWidth()-34*d)/32f,h=getHeight()/2f;
        for(int row=0;row<2;row++){
            ink.setColor(0xffb3ceca);
            ink.setTextAlign(Paint.Align.LEFT);
            c.drawText(row==0?"63":"31",0,(row+0.5f)*h+3.5f*d,ink);
            ink.setTextAlign(Paint.Align.RIGHT);
            c.drawText(row==0?"32":"0",getWidth(),(row+0.5f)*h+3.5f*d,ink);
            for(int i=0;i<32;i++){
                int k=row*8+i/4;
                int digit=hex==null ? 0:Character.digit(hex.charAt(k),16);
                boolean chosen=(digit&(8>>(i%4)))!=0;
                float x=17*d+unit*i,y=row*h,first=i%4==0?1.2f:0.55f,last=i%4==3?1.2f:0.55f;
                r.set(x+first*d,y+2.2f*d,x+unit-last*d,y+h-2.2f*d);
                ink.setColor(chosen?0xffa4f5b3:(hex==null?0xff295056:0xff3b6569));
                c.drawRoundRect(r,1.4f*d,1.4f*d,ink);
            }
        }
    }
}
