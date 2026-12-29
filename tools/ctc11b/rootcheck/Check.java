package local.ctc.rootcheck;
import android.app.Activity;
import android.os.Bundle;
import android.util.Log;
import android.widget.TextView;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.util.concurrent.TimeUnit;

public final class Check extends Activity {
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        TextView status=new TextView(this);
        status.setText("CTC Root 验证\n仅检查一次身份");
        setContentView(status);
        if(state!=null){ finish(); return; }
        new Thread(new Runnable(){
            public void run(){
                try{
                    Log.i("CTCRoot","requesting uid check from uid="+android.os.Process.myUid());
                    Process child=new ProcessBuilder("su","-c","/system/bin/id -u").start();
                    if(!child.waitFor(65,TimeUnit.SECONDS)){
                        child.destroy(); Log.i("CTCRoot","timeout");return;
                    }
                    String line=new BufferedReader(new InputStreamReader(child.getInputStream())).readLine();
                    Log.i("CTCRoot","exit="+child.exitValue()+" root="+(child.exitValue()==0 && "0".equals(line)));
                }catch(Exception e){ Log.e("CTCRoot",e.getClass().getSimpleName()); }
                finally{ finish(); }
            }
        }).start();
    }
}
