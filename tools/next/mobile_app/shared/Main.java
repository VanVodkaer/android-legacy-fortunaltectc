package org.ctclab.bits;

import android.app.Activity;
import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.os.SystemClock;
import android.text.Editable;
import android.text.InputFilter;
import android.text.InputType;
import android.text.TextWatcher;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.Locale;

public final class Main extends Activity {
    private static final int INK=0xff16383c,SEA=0xff006e62,SOFT=0xffdceee7,BASE=0xfff3f6f2,
        MUTE=0xff4b6668,MINT=0xffa4f5b3,WHITE=Color.WHITE,CARD=0xff11393e;
    private final boolean lab=Runner.SIMULATED;
    private float scale;
    private TextView badge,smallTitle,dec,hex,output,metric,flip,action,stop,line,note;
    private final TextView[] counters=new TextView[3];
    private EditText input;
    private Bits bits;
    private Runner runner;
    private boolean writing,base16,ready,shown;
    private int lastSeq;
    private String rev,lastHex,lastDec;
    private long bootStart;
    private String stage;
    private final Runnable tick=new Runnable(){
        @Override public void run(){
            if(runner==null||ready||!shown)return;
            long age=(SystemClock.elapsedRealtime()-bootStart)/1000L;
            action.setText(stage+"   "+age+" 秒");
            action.postDelayed(this,1000);
        }
    };
    private int dp(float n){return Math.round(n*scale);}
    private GradientDrawable box(int color,int radius) {
        GradientDrawable d=new GradientDrawable();
        d.setColor(color);d.setCornerRadius(dp(radius));return d;
    }
    private LinearLayout row(boolean vertical) {
        LinearLayout l=new LinearLayout(this);
        l.setGravity(Gravity.CENTER_VERTICAL);
        l.setOrientation(vertical?LinearLayout.VERTICAL:LinearLayout.HORIZONTAL);
        return l;
    }
    private void add(LinearLayout l,View v,int w,int h,int top,int left,float weight) {
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(w>0?dp(w):w,h>0?dp(h):h,weight);
        p.topMargin=dp(top);p.leftMargin=dp(left);l.addView(v,p);
    }
    private void full(LinearLayout l,View v,int h,int top){add(l,v,-1,h,top,0,0);}
    private TextView label(String s,int size,int color,boolean bold) {
        TextView t=new TextView(this);t.setText(s);t.setTextSize(TypedValue.COMPLEX_UNIT_DIP,size);
        t.setTextColor(color);t.setGravity(Gravity.CENTER_VERTICAL|Gravity.START);
        t.setIncludeFontPadding(false);t.setSingleLine(true);
        if(bold)t.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
        return t;
    }
    private void fit(TextView t,int min,int max) {
        t.setHorizontallyScrolling(false);t.setMaxLines(1);
        t.setAutoSizeTextTypeUniformWithConfiguration(min,max,1,TypedValue.COMPLEX_UNIT_DIP);
    }
    private TextView button(String s,int size,int color,int bg,int round,View.OnClickListener click) {
        TextView t=label(s,size,color,true);t.setGravity(Gravity.CENTER);
        t.setBackground(box(bg,round));t.setOnClickListener(click);t.setFocusable(true);
        t.setOnTouchListener((view,event)->{view.setAlpha(event.getActionMasked()==0?0.7f:1f);return false;});
        t.setAccessibilityDelegate(new View.AccessibilityDelegate(){
            @Override public void onInitializeAccessibilityNodeInfo(View v,android.view.accessibility.AccessibilityNodeInfo info){
                super.onInitializeAccessibilityNodeInfo(v,info);info.setClassName("android.widget.Button");
            }
        });
        return t;
    }
    private void layout(){
        ScrollView sc=new ScrollView(this);sc.setBackgroundColor(BASE);sc.setFillViewport(true);
        LinearLayout page=row(true);page.setGravity(Gravity.TOP);page.setPadding(dp(18),dp(15),dp(18),dp(11));
        sc.addView(page,new ScrollView.LayoutParams(-1,-2));
        LinearLayout top=row(false);
        ImageView mark=new ImageView(this);mark.setImageDrawable(getApplicationInfo().loadIcon(getPackageManager()));
        add(top,mark,42,42,0,0,0);
        add(top,label("位尺",24,INK,true),0,-1,0,9,1);
        badge=label("",12,SEA,true);badge.setGravity(Gravity.CENTER);add(top,badge,91,28,0,0,0);
        full(page,top,44,0);
        smallTitle=label(lab?"手机运行 32 位界面，计算交给模拟的 ARM64。":"在 64 位 Android 上直接运行 ARM64 计算库。",13,MUTE,false);
        fit(smallTitle,10,13);full(page,smallTitle,24,4);
        LinearLayout controls=row(false);
        add(controls,label("无符号整数",15,INK,true),0,38,0,0,1);
        dec=button("十进制",13,INK,SOFT,11,v->choose(false));
        hex=button("十六进制",13,INK,SOFT,11,v->choose(true));
        add(controls,dec,65,38,0,0,0);add(controls,hex,78,38,0,5,0);
        full(page,controls,38,10);
        input=new EditText(this);input.setBackground(box(WHITE,14));input.setTextColor(INK);
        input.setHint("输入整数");input.setHintTextColor(0xff728788);
        input.setTypeface(Typeface.MONOSPACE);input.setTextSize(TypedValue.COMPLEX_UNIT_DIP,21);
        input.setSingleLine(true);input.setPadding(dp(13),0,dp(13),0);input.setSelectAllOnFocus(true);
        input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        input.setImeOptions(EditorInfo.IME_ACTION_DONE|EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        input.setOnEditorActionListener((v,id,event)->{if(id==EditorInfo.IME_ACTION_DONE){activate();return true;}return false;});
        input.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int s0,int count,int after){}
            public void onTextChanged(CharSequence s,int s0,int before,int count){}
            public void afterTextChanged(Editable s){if(!writing)clearResult();}
        });
        input.setContentDescription("待换算的无符号整数");full(page,input,53,7);
        LinearLayout demos=row(false);
        int k=0;
        for(String[] test:new String[][]{{"2³²","4294967296"},{"2⁶³","9223372036854775808"},{"最大值","18446744073709551615"},{"清空",""}}){
            TextView sample=button(test[0],14,SEA,SOFT,10,v->{setDigits(false,test[1]);if(test[1].length()>0 && ready)convert();});
            add(demos,sample,0,37,0,k++==0?0:6,1);
        }
        full(page,demos,37,7);
        LinearLayout dark=row(true);dark.setBackground(box(CARD,21));dark.setPadding(dp(15),dp(11),dp(15),dp(13));
        LinearLayout face=row(false);
        metric=label("",13,0xffc8deda,true);add(face,metric,0,33,0,0,1);
        flip=button("反转位序",12,MINT,0xff255457,10,v->{if(rev!=null){setDigits(true,rev);convert();}});
        add(face,flip,84,34,0,0,0);full(dark,face,34,0);
        output=label("—",24,WHITE,true);output.setTypeface(Typeface.MONOSPACE,Typeface.BOLD);fit(output,13,25);
        output.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        full(dark,output,39,1);
        bits=new Bits(this);full(dark,bits,43,5);
        LinearLayout counts=row(false);String[] labels={"置 1 的位数","有效位数","最少字节"};
        for(int i=0;i<3;i++){
            LinearLayout metricBox=row(true);
            counters[i]=label("—",21,MINT,true);
            full(metricBox,counters[i],27,0);
            TextView t=label(labels[i],12,0xffbfd5d3,false);fit(t,10,12);
            full(metricBox,t,20,0);add(counts,metricBox,0,48,0,0,1);
        }
        full(dark,counts,48,10);full(page,dark,-2,14);
        LinearLayout actions=row(false);
        action=button("",16,WHITE,SEA,14,v->activate());
        stop=button("停止",15,INK,SOFT,14,v->shutdown("已停止，模拟内存已释放"));
        add(actions,action,0,49,0,0,1);add(actions,stop,73,49,0,8,0);
        full(page,actions,49,13);
        line=label("",13,MUTE,false);line.setGravity(Gravity.CENTER);fit(line,10,13);
        line.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        full(page,line,28,4);
        note=label(lab?"只运行内置程序，离开本页即停止。":"输入范围为 0 至 18,446,744,073,709,551,615",12,MUTE,false);
        note.setGravity(Gravity.CENTER);fit(note,10,12);full(page,note,22,0);
        setContentView(sc);
        setDigits(false,"4294967296");
    }
    private void choose(boolean radix){
        if(base16==radix)return;
        String value=radix?lastHex:lastDec;
        setDigits(radix,value==null?"":value);
        if(value!=null && ready)convert();
    }
    private void setDigits(boolean radix,String number){
        writing=true;base16=radix;
        dec.setBackground(box(radix?SOFT:INK,11));dec.setTextColor(radix?INK:WHITE);
        hex.setBackground(box(!radix?SOFT:INK,11));hex.setTextColor(!radix?INK:WHITE);
        dec.setSelected(!base16);hex.setSelected(base16);
        input.setInputType(radix?InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS|InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS:InputType.TYPE_CLASS_NUMBER);
        input.setFilters(new InputFilter[]{new InputFilter.AllCaps(Locale.ROOT),new InputFilter.LengthFilter(32)});
        input.setText(number);input.setSelection(number.length());writing=false;clearResult();
    }
    private void clearResult(){
        lastSeq++;lastHex=lastDec=rev=null;bits.set(null);output.setText("—");
        metric.setText(base16?"十进制结果":"十六进制结果");
        flip.setEnabled(false);flip.setAlpha(0.45f);
        for(TextView t:counters)t.setText("—");
        line.setTextColor(MUTE);
        line.setText(ready?stage:(runner==null?"首次模拟启动可能需要约两分钟":"正在准备离线环境，请保持本页打开"));
    }
    private void status(String text,boolean active){
        badge.setText(text);badge.setBackground(box(active?MINT:SOFT,16));badge.setTextColor(active?INK:SEA);
        stop.setVisibility(lab && runner!=null?View.VISIBLE:View.GONE);
        action.setEnabled(ready||runner==null);
    }
    private void activate(){
        ((InputMethodManager)getSystemService(Context.INPUT_METHOD_SERVICE)).hideSoftInputFromWindow(input.getWindowToken(),0);
        input.clearFocus();
        if(ready){convert();return;}
        if(runner!=null || !shown || !valid())return;
        runner=new Runner(this);stage="校验文件";bootStart=SystemClock.elapsedRealtime();
        status("启动中",false);clearResult();
        if(lab){getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);tick.run();}
        runner.start();
    }
    private void error(String s){line.setTextColor(0xff9b3325);line.setText(s);}
    private boolean valid(){
        String v=input.getText().toString();
        if(v.isEmpty() || v.length()>(base16?16:20) || !v.matches(base16?"[0-9A-F]+":"[0-9]+") ||
             (!base16 && v.length()==20 && v.compareTo("18446744073709551615")>0)){
            error(base16?"请输入 1 至 16 个十六进制数字，不带 0x":"请输入 0 至 18,446,744,073,709,551,615");
            return false;
        }
        return true;
    }
    private void convert(){
        if(!ready || !valid())return;
        int seq=++lastSeq;
        line.setTextColor(MUTE);line.setText("正在换算…");
        runner.send(seq+(base16?" H ":" D ")+input.getText().toString());
    }
    void answer(Runner sender,String text){
        if(sender!=runner || !ready)return;
        String[] f=text.split(" ");
        if(f.length<2 || !f[1].equals(String.valueOf(lastSeq)))return;
        if(f.length!=7 || !f[0].equals("OK") || !f[2].matches("[0-9A-F]{16}") || !f[3].matches("[0-9]{1,20}") ||
           !f[4].matches("[0-9]{1,2}") || !f[5].matches("[0-9]{1,2}") || !f[6].matches("[0-9A-F]{16}")){
            clearResult();error("无法换算，检查输入范围后重试");return;
        }
        lastHex=f[2];lastDec=f[3];rev=f[6];
        String h=lastHex;
        output.setText(base16?lastDec:h.substring(0,4)+" "+h.substring(4,8)+" "+h.substring(8,12)+" "+h.substring(12));
        bits.set(h);counters[0].setText(f[4]);counters[1].setText(f[5]);
        counters[2].setText(Integer.toString(Math.max(1,(Integer.parseInt(f[5])+7)/8)));
        flip.setEnabled(true);flip.setAlpha(1f);
        line.setTextColor(MUTE);line.setText(stage);
    }
    void update(Runner sender,String s){if(sender==runner && !ready)stage=s;}
    void running(Runner sender,String s){
        if(sender!=runner)return;
        action.removeCallbacks(tick);
        stage=s;ready=true;status(lab?"模拟 ARM64":"原生 ARM64",true);action.setText("换算");
        note.setText(lab?"离开本页会停止模拟，空闲 3 分钟自动退出。":"输入范围为 0 至 18,446,744,073,709,551,615");
        convert();
    }
    void ended(Runner sender,String why){if(sender==runner)shutdown(why);}
    private void shutdown(String why){
        Runner old=runner;runner=null;ready=false;action.removeCallbacks(tick);
        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if(old!=null)old.close();
        clearResult();status("未启动",false);action.setText(lab?"启动 64 位运行时":"重新加载");
        line.setText(why);note.setText(lab?"只运行内置程序，离开本页即停止。":"仅支持 ARM64 设备");
    }
    @Override public void onCreate(Bundle b){
        super.onCreate(b);scale=getResources().getDisplayMetrics().density;
        getWindow().setStatusBarColor(BASE);getWindow().setNavigationBarColor(INK);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        layout();
    }
    @Override public void onStart(){
        super.onStart();shown=true;
        if(lab)shutdown("首次模拟启动可能需要约两分钟");
        else activate();
    }
    @Override public void onStop(){
        shown=false;shutdown("已停止");super.onStop();
    }
}
