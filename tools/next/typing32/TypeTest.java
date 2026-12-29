package org.ctclab.typing;
import android.app.Activity;
import android.os.Build;
import android.os.Bundle;
import android.graphics.Rect;
import android.graphics.Typeface;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.view.inputmethod.BaseInputConnection;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.*;
/** Only runs on the empty CTC virt32 image. Test data is the fixed sample 你好. */
public final class TypeTest extends Activity {
    private static final String TAG="CTCInputTest";
    int last=-1;
    int dp(int n){return Math.round(getResources().getDisplayMetrics().density*n);}
    TextView add(LinearLayout lay,String s,int size,int color,boolean b,int margin){
        TextView text=new TextView(this);
        text.setText(s);
        text.setTextSize(size);
        text.setTextColor(color);
        if(b)text.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);
        p.topMargin=dp(margin);
        lay.addView(text,p);
        return text;
    }
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        if(!"ctcvirt".equals(Build.HARDWARE) || !"fortunaltectc".equals(Build.DEVICE) || android.os.Process.is64Bit()){finish();return;}
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().setStatusBarColor(0xff0b1d28);
        LinearLayout lay=new LinearLayout(this);
        lay.setOrientation(LinearLayout.VERTICAL);
        lay.setBackgroundColor(0xff0b1d28);
        lay.setPadding(dp(24),dp(16),dp(24),dp(12));
        add(lay,"CTC    /    ANDROID LAB     ·     ARMv7",13,0xff7fe3c6,true,4);
        add(lay,"小企鹅中文输入",27,0xffeef5fc,true,14);
        add(lay,"输入 nihao，确认候选词「你好」",15,0xffb5c6ce,false,6);
        EditText field=new EditText(this);
        field.setSingleLine(true);
        field.setSaveEnabled(false);
        field.setTextSize(23);
        field.setInputType(InputType.TYPE_CLASS_TEXT);
        field.setImeOptions(EditorInfo.IME_FLAG_NO_EXTRACT_UI|EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING|EditorInfo.IME_ACTION_DONE);
        field.setTextColor(0xff142f3c);
        field.setHintTextColor(0xff738995);
        field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        field.setBackgroundColor(0xfff5fafc);
        field.setGravity(Gravity.CENTER_VERTICAL);
        field.setPadding(dp(12),0,dp(12),0);
        field.setHint("等待拼音输入");
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,dp(52));
        lp.topMargin=dp(15);
        lay.addView(field,lp);
        TextView result=add(lay,"正在检查输入法",15,0xffa2b5be,true,9);
        setContentView(lay);
        field.addTextChangedListener(new TextWatcher(){
            @Override public void beforeTextChanged(CharSequence s,int i,int c,int n){}
            @Override public void onTextChanged(CharSequence s,int i,int j,int k){}
            @Override public void afterTextChanged(Editable e){
                field.post(new Runnable(){ public void run() {
                    Editable s=field.getText();
                    boolean composing=BaseInputConnection.getComposingSpanStart(s)>=0;
                    boolean ok="你好".contentEquals(s) && !composing;
                    Log.i(TAG,"edit length="+s.length()+" composing="+composing+" ok="+ok);
                    result.setText(ok?"已确认  ·  中文输入通过":(s.length()>0?"正在检查候选词":"等待输入"));
                    if(ok){result.setTextColor(0xff7fe3c6);Log.i(TAG,"PINYIN_COMMIT_OK");}
                }});
            }
        });
        lay.getViewTreeObserver().addOnGlobalLayoutListener(new android.view.ViewTreeObserver.OnGlobalLayoutListener(){public void onGlobalLayout(){
            Rect r=new Rect();lay.getWindowVisibleDisplayFrame(r);
            if(last!=r.bottom){last=r.bottom;Log.i(TAG,"visible bottom="+last+" width="+r.width()+" arch=32");}
        }});
        Log.i(TAG,"BEGIN");
        field.requestFocus();
        field.postDelayed(new Runnable(){public void run(){
            if(!isFinishing())((InputMethodManager)getSystemService(INPUT_METHOD_SERVICE)).showSoftInput(field,InputMethodManager.SHOW_IMPLICIT);
        }},900);
    }
}
