// SPDX-License-Identifier: Apache-2.0
package org.ctclab.textfield;
import android.app.Activity;
import android.os.Bundle;
import android.graphics.Color;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;
import android.text.*;
import android.util.Log;

/** No permissions, no storage, never logs text. Test the fixed "nihao" example. */
public final class Field extends Activity {
    private EditText field;
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        LinearLayout area=new LinearLayout(this);
        area.setOrientation(LinearLayout.VERTICAL);
        area.setPadding(24,48,24,0);
        area.setBackgroundColor(Color.WHITE);
        TextView title=new TextView(this);
        title.setText("中文输入测试 · 你好");
        title.setTextColor(0xff004030);
        title.setTextSize(20);
        area.addView(title);
        field=new EditText(this);
        field.setSingleLine(true);
        field.setSaveEnabled(false);
        field.setInputType(InputType.TYPE_CLASS_TEXT);
        field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS);
        field.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING | EditorInfo.IME_FLAG_NO_EXTRACT_UI | EditorInfo.IME_ACTION_DONE);
        area.addView(field,-1,-2);
        field.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence t,int s,int n,int a){}
            public void onTextChanged(CharSequence t,int s,int q,int c){}
            public void afterTextChanged(Editable e) {
                int count=0;
                for (int i=0;i<e.length();i++) if (Character.UnicodeScript.of(e.charAt(i))==Character.UnicodeScript.HAN) count++;
                boolean match=e.toString().startsWith("\u4f60\u597d");
                Log.i("CtcField","chars="+e.length()+" han="+count+" example="+match);
            }
        });
        setContentView(area);
        field.requestFocus();
    }
    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused) field.postDelayed(()->getSystemService(InputMethodManager.class).showSoftInput(field,InputMethodManager.SHOW_IMPLICIT),350);
    }
    @Override protected void onStop() {
        field.setText("");
        super.onStop();
        finish();
    }
}
