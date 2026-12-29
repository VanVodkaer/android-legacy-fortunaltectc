package org.ctclab.panel;

import android.app.Activity;
import android.os.Bundle;
import android.os.Build;
import android.content.ComponentName;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.view.inputmethod.InputMethodManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.util.TimeZone;

public final class Panel extends Activity {
    private static final int PAPER=0xfff2f5f3, INK=0xff0d2630, SOFT=0xff4b6468, GREEN=0xff006d60;
    private static final int FILL=-1, WRAP=-2;
    private float density;
    private EditText input;
    private int dp(int i){ return Math.round(i*density); }
    private GradientDrawable shape(int fill, int rad, int stroke){
        GradientDrawable s=new GradientDrawable();
        s.setCornerRadius(dp(rad));
        s.setColor(fill);
        if(stroke!=0) s.setStroke(dp(1),stroke);
        return s;
    }
    private void text(LinearLayout parent,String s,int size,int color,boolean bold,int top){
        TextView label=new TextView(this);
        label.setText(s);label.setTextColor(color);label.setTextSize(size);
        if(bold) label.setTypeface(Typeface.DEFAULT_BOLD);
        label.setIncludeFontPadding(false);label.setPadding(0,dp(top),0,dp(3));
        parent.addView(label,new LinearLayout.LayoutParams(FILL,WRAP));
    }
    private void launch(Intent i) {
        try {startActivity(i);}
        catch (RuntimeException e) {Toast.makeText(this,"本次镜像没有可用的对应应用",Toast.LENGTH_SHORT).show();}
    }
    private void open(String pkg,String activity){
        launch(new Intent(Intent.ACTION_MAIN).setComponent(new ComponentName(pkg,activity)));
    }
    private LinearLayout row(LinearLayout p){
        LinearLayout r=new LinearLayout(this);
        r.setOrientation(LinearLayout.HORIZONTAL);r.setBaselineAligned(false);
        LinearLayout.LayoutParams l=new LinearLayout.LayoutParams(FILL,dp(47));l.topMargin=dp(9);
        p.addView(r,l);return r;
    }
    private void button(LinearLayout r,String s,boolean dark,View.OnClickListener click){
        Button b=new Button(this);
        b.setText(s);b.setTextSize(15);b.setAllCaps(false);b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setBackground(shape(dark?GREEN:Color.WHITE,12,dark?0:0xffcedbd7));
        b.setTextColor(dark?Color.WHITE:INK);
        b.setStateListAnimator(null);b.setPadding(dp(4),0,dp(4),0);b.setOnClickListener(click);
        LinearLayout.LayoutParams l=new LinearLayout.LayoutParams(0,FILL,1);
        if(r.getChildCount()>0) l.leftMargin=dp(9);
        r.addView(b,l);
    }
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        density=getResources().getDisplayMetrics().density;
        getWindow().setStatusBarColor(INK);getWindow().setNavigationBarColor(INK);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN|WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        ScrollView canvas=new ScrollView(this);canvas.setBackgroundColor(PAPER);canvas.setFillViewport(true);
        LinearLayout root=new LinearLayout(this);
        root.setFocusableInTouchMode(true);root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(19),dp(15),dp(19),dp(20));
        canvas.addView(root,new ScrollView.LayoutParams(FILL,WRAP));
        text(root,"A53    /    QEMU 虚拟设备",12,GREEN,true,2);
        text(root,"Android "+Build.VERSION.RELEASE,29,INK,true,4);
        String abi=Build.SUPPORTED_64_BIT_ABIS.length>0?"ARM64":"";
        if(Build.SUPPORTED_32_BIT_ABIS.length>0)abi+=(abi.isEmpty()?"":"  +  ")+"ARM32";
        text(root,"API "+Build.VERSION.SDK_INT+"    ·    "+abi+"    ·    "+TimeZone.getDefault().getID(),12,SOFT,false,1);
        text(root,"应用运行测试",16,INK,true,16);
        LinearLayout r=row(root);
        button(r,"32 位计算",true,v -> open("org.ctclab.test32","org.ctclab.probe.ProbeActivity"));
        button(r,"64 位计算",true,v -> open("org.ctclab.test64","org.ctclab.probe.ProbeActivity"));
        r=row(root);
        button(r,"32 位绘图",false,v -> open("org.ctclab.image32","org.ctclab.probe.ImageActivity"));
        button(r,"64 位绘图",false,v -> open("org.ctclab.image64","org.ctclab.probe.ImageActivity"));
        r=row(root);
        button(r,"位尺 64",false,v -> open("org.ctclab.bits","org.ctclab.bits.Main"));
        button(r,"系统设置",false,v -> launch(new Intent(Settings.ACTION_SETTINGS)));
        text(root,"中文输入测试",16,INK,true,16);
        r=row(root);
        button(r,"启用输入法",false,v -> launch(new Intent(Settings.ACTION_INPUT_METHOD_SETTINGS)));
        button(r,"切换输入法",false,v -> {
            input.requestFocus();
            getSystemService(InputMethodManager.class).showInputMethodPicker();
        });
        input=new EditText(this);input.setSingleLine(true);
        input.setHint("试试输入「你好」");input.setTextSize(18);
        input.setTextColor(INK);input.setHintTextColor(SOFT);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        input.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        input.setSaveEnabled(false);
        input.setBackground(shape(Color.WHITE,12,0xffb4ccc4));
        input.setPadding(dp(13),0,dp(13),0);
        input.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        LinearLayout.LayoutParams e=new LinearLayout.LayoutParams(FILL,dp(50));e.topMargin=dp(10);root.addView(input,e);
        r=row(root);
        button(r,"检查内存、桌面与音频",true,v -> new Interfaces(this).show());
        text(root,"仅在电脑上运行，关闭窗口会清空本次输入。",12,SOFT,false,10);
        setContentView(canvas);
    }
}

