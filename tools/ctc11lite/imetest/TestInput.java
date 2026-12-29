package local.ctc.imetest;
import android.app.Activity;
import android.content.Context;
import android.os.Bundle;
import android.graphics.Rect;
import android.text.*;
import android.util.Log;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;

/** No permissions or screenshots. Only state flags, geometry and fixed-string comparisons are logged. */
public final class TestInput extends Activity {
    static final String TAG="CTCInputTest";
    int bottom=-1;
    private EditText field;
    private boolean done;
    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        LinearLayout box=new LinearLayout(this);
        box.setBackgroundColor(0xfff1f4f6);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(32,24,32,18);
        TextView title=new TextView(this);
        title.setTextSize(24); title.setTextColor(0xff0c3335);
        title.setText("中文输入测试");
        box.addView(title);
        field=new EditText(this);
        field.setSaveEnabled(false);
        if (android.os.Build.VERSION.SDK_INT>=26)
            field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        field.setSingleLine(true);
        field.setTextSize(22);
        field.setTextColor(0xff123434);
        field.setInputType(InputType.TYPE_CLASS_TEXT);
        field.setImeOptions(EditorInfo.IME_ACTION_DONE|EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING|EditorInfo.IME_FLAG_NO_EXTRACT_UI);
        field.setHint("正在检查拼音和候选词");
        box.addView(field);
        final TextView caption=new TextView(this);
        caption.setText("仅在本地测试，不保存输入内容。");
        caption.setTextColor(0xff4b6268);
        caption.setTextSize(15);
        box.addView(caption);
        field.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int a,int c,int d){}
            public void onTextChanged(CharSequence s,int i,int c,int n){}
            public void afterTextChanged(Editable s){
                boolean chinese="你好".contentEquals(s) || "中文".contentEquals(s);
                boolean composing=BaseInputConnection.getComposingSpanStart(s)>=0;
                Log.i(TAG,"edit nonempty="+(s.length()!=0)+" composing="+composing+" correct="+chinese);
                if(chinese&&!composing&&!done){
                    done=true;
                    caption.setText("已选中中文候选词");
                    Log.i(TAG,"PINYIN_COMMIT_OK");
                }
            }
        });
        setContentView(box);
        box.getViewTreeObserver().addOnGlobalLayoutListener(new ViewTreeObserver.OnGlobalLayoutListener(){
            public void onGlobalLayout(){
                Rect r=new Rect();getWindow().getDecorView().getWindowVisibleDisplayFrame(r);
                if(bottom!=r.bottom){
                    bottom=r.bottom;
                    Log.i(TAG,"visible bottom="+bottom+" width="+r.width()+" arch="+(android.os.Process.is64Bit()?64:32));
                }
            }
        });
        field.requestFocus();
        field.postDelayed(new Runnable(){public void run(){
            if(!isFinishing())((InputMethodManager)getSystemService(Context.INPUT_METHOD_SERVICE)).showSoftInput(field,InputMethodManager.SHOW_IMPLICIT);
        }},650);
        field.postDelayed(new Runnable(){public void run(){if(!isFinishing())finish();}},110000);
        Log.i(TAG,"BEGIN");
    }
    @Override protected void onPause(){super.onPause();if(!isFinishing())finish();}
}
