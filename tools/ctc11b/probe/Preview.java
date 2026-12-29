package local.ctc.probe;

import android.app.Activity;
import android.graphics.Bitmap;
import android.graphics.ImageFormat;
import android.graphics.SurfaceTexture;
import android.hardware.Camera;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.SystemClock;
import android.util.Log;
import android.view.TextureView;
import android.view.WindowManager;
import java.util.Locale;

/** In-memory HAL and compositor counters. No storage, still capture or network. */
@SuppressWarnings("deprecation")
public final class Preview extends Activity implements TextureView.SurfaceTextureListener, Camera.PreviewCallback {
    private static final String TAG = "CTCProbe";
    private final Handler main = new Handler();
    private Camera camera;
    private TextureView view;
    private Bitmap tiny;
    private int facing, width, height, preferred, sec;
    private boolean only, opened, ended;
    private SensorManager sensors;
    private SensorEventListener orientation;
    private boolean negative;
    private long start;
    private static final class Stats {
        int n, samples, changed, min=256, max=-1;
        long first, last, prev;
        double means, stds;
        void frame(long now) {
            if (n++ == 0) first = now;
            last = now;
        }
        void sample(int low, int high, long s, long sq, int k) {
            ++samples;
            min=Math.min(min,low); max=Math.max(max,high);
            if (samples>1 && s!=prev) ++changed;
            prev=s;
            double avg=(double)s/k;
            means+=avg; stds+=Math.sqrt(Math.max(0,(double)sq/k-avg*avg));
        }
        String line() {
            return String.format(Locale.US,"n=%d fps=%.1f k=%d mean=%.1f sd=%.1f range=%d..%d varied=%d",
                n,n<=1?0.0:1000.0*(n-1)/Math.max(1,last-first),samples,
                means/Math.max(1,samples),stds/Math.max(1,samples),min,max,changed);
        }
    }
    private final Stats raw=new Stats(), screen=new Stats();

    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON|WindowManager.LayoutParams.FLAG_SECURE);
        facing=getIntent().getIntExtra("facing",0);
        preferred=getIntent().getIntExtra("preferred",640);
        sec=Math.max(4,Math.min(38,getIntent().getIntExtra("secs",10)));
        only=getIntent().getBooleanExtra("textureOnly",false);
        negative=getIntent().getBooleanExtra("negative",false);
        if(negative){
            sensors=(SensorManager)getSystemService(SENSOR_SERVICE);
            orientation=new SensorEventListener(){
                public void onAccuracyChanged(Sensor s,int a){}
                public void onSensorChanged(SensorEvent e) {
                    float z=e.values[2];
                    Log.i(TAG,"pose="+(z>9.0f?"screen-up":z< -9.0f?"screen-down":"tilted"));
                    sensors.unregisterListener(this);
                }
            };
            Sensor gravity=sensors.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
            if(gravity!=null)sensors.registerListener(orientation,gravity,SensorManager.SENSOR_DELAY_NORMAL);
        }
        start=SystemClock.elapsedRealtime();
        view=new TextureView(this);
        view.setSurfaceTextureListener(this);
        setContentView(view);
        main.postDelayed(new Runnable(){public void run(){ done("deadline"); }},sec*1000L);
    }
    @Override public void onSurfaceTextureAvailable(SurfaceTexture st,int w,int h) {
        if(opened||ended) return;
        opened=true;
        try {
            int id=-1;
            Camera.CameraInfo info=new Camera.CameraInfo();
            for(int i=0;i<Camera.getNumberOfCameras();i++) {
                Camera.getCameraInfo(i,info);
                if(info.facing==facing){id=i;break;}
            }
            if(id<0) throw new IllegalArgumentException("no camera");
            Log.i(TAG,"open id="+id+" facing="+facing);
            camera=Camera.open(id);
            camera.setErrorCallback(new Camera.ErrorCallback(){
                public void onError(int error,Camera c) {Log.e(TAG,"camera error "+error); done("HAL error");}
            });
            Camera.Parameters p=camera.getParameters();
            if(preferred!=0) {
                int targetW=preferred==360?640:preferred;
                int targetH=preferred==360?360:preferred>=1280?targetW*9/16:preferred==352?288:preferred==176?144:targetW*3/4;
                for(Camera.Size z:p.getSupportedPreviewSizes()) {
                    if(z.width==targetW && z.height==targetH){p.setPreviewSize(z.width,z.height);break;}
                }
                p.setPreviewFormat(ImageFormat.NV21);
                if(negative && p.getSupportedColorEffects()!=null &&
                    p.getSupportedColorEffects().contains(Camera.Parameters.EFFECT_NEGATIVE)) {
                    p.setColorEffect(Camera.Parameters.EFFECT_NEGATIVE);
                    WindowManager.LayoutParams win=getWindow().getAttributes();
                    win.screenBrightness=0.04f;
                    getWindow().setAttributes(win);
                }
                camera.setParameters(p);
            }
            p=camera.getParameters();
            Camera.Size sz=p.getPreviewSize(); width=sz.width; height=sz.height;
            int angle=facing==1?(360-info.orientation)%360:info.orientation;
            camera.setDisplayOrientation(angle);
            camera.setPreviewTexture(st);
            if(!only && p.getPreviewFormat()==ImageFormat.NV21) {
                camera.setPreviewCallbackWithBuffer(this);
                for(int i=0;i<3;i++) camera.addCallbackBuffer(new byte[width*height*3/2]);
            }
            Log.i(TAG,"selected="+width+"x"+height+" fmt="+p.getPreviewFormat()+" textureOnly="+only+" displayRotation="+angle+" effect="+p.getColorEffect());
            camera.startPreview();
            Log.i(TAG,"started after "+(SystemClock.elapsedRealtime()-start)+" ms");
        } catch(Exception e) {Log.e(TAG,"preview failure "+e.getClass().getSimpleName()+" "+e.getMessage());done("failed");}
    }
    @Override public void onPreviewFrame(byte[] b,Camera c) {
        if(ended || c!=camera || b==null || b.length<width*height) return;
        raw.frame(SystemClock.elapsedRealtime());
        if(raw.n%4==1) {
            long sum=0,sq=0; int low=256,high=-1,n=0;
            for(int y=4;y<height;y+=8)for(int x=4;x<width;x+=8){
                int v=b[y*width+x]&255;sum+=v;sq+=v*v;low=Math.min(v,low);high=Math.max(v,high);n++;
            }
            raw.sample(low,high,sum,sq,n);
        }
        c.addCallbackBuffer(b);
    }
    @Override public void onSurfaceTextureUpdated(SurfaceTexture surface) {
        if(ended || camera==null)return;
        screen.frame(SystemClock.elapsedRealtime());
        if(screen.n%12==1) {
            if(tiny==null)tiny=Bitmap.createBitmap(24,32,Bitmap.Config.ARGB_8888);
            if(view.getBitmap(tiny)!=null) {
                long sum=0,sq=0; int low=256,high=-1;
                for(int y=0;y<32;y++)for(int x=0;x<24;x++){
                    int p=tiny.getPixel(x,y);
                    int v=(77*((p>>16)&255)+150*((p>>8)&255)+29*(p&255))>>8;
                    sum+=v;sq+=v*v;low=Math.min(v,low);high=Math.max(v,high);
                }
                screen.sample(low,high,sum,sq,768);
                tiny.eraseColor(0);
            }
        }
    }
    private void done(String reason) {
        if(ended)return;
        ended=true;
        main.removeCallbacksAndMessages(null);
        if(sensors!=null)sensors.unregisterListener(orientation);
        Log.i(TAG,"result facing="+facing+" "+reason+" duration="+(SystemClock.elapsedRealtime()-start));
        Log.i(TAG,"NV21 "+raw.line());
        Log.i(TAG,"Texture "+screen.line());
        if(camera!=null){
            try{camera.setPreviewCallbackWithBuffer(null);camera.stopPreview();}catch(Exception ignored){}
            camera.release();camera=null;
        }
        if(tiny!=null){tiny.recycle();tiny=null;}
        Log.i(TAG,"released");
        finish();
    }
    @Override protected void onPause(){done("pause");super.onPause();}
    @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture st){done("view removed");return true;}
    @Override public void onSurfaceTextureSizeChanged(SurfaceTexture st,int w,int h){}
}
