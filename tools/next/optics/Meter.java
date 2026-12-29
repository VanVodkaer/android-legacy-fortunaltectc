package org.ctclab.optics;
import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.SystemClock;
import android.util.Log;
import android.view.TextureView;
import android.view.WindowManager;
import android.view.Gravity;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.graphics.ImageFormat;
import android.graphics.SurfaceTexture;
import android.hardware.Camera;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import java.util.Locale;

/** Single rear-facing NV21 meter. No still capture, files, network or microphone. */
@SuppressWarnings("deprecation")
public final class Meter extends Activity implements TextureView.SurfaceTextureListener,
        Camera.PreviewCallback,SensorEventListener {
    static final String TAG="CTCOptics";
    final Handler handler=new Handler();
    Camera camera;
    private SensorManager sensors;
    private int n,step,lo,hi,frames,changes,textureCount,phase=-1;
    private long first,last,started,samples,sum,squares,below,high,prev,totalZ;
    private int zCount;
    private boolean ended,invert;
    private float unit;
    private String label;
    private static final int W=640,H=480;
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE|WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        WindowManager.LayoutParams a=getWindow().getAttributes();
        a.screenBrightness=0.018f;
        getWindow().setAttributes(a);
        getWindow().setNavigationBarColor(0xff050809);
        getWindow().setStatusBarColor(0xff050809);
        FrameLayout box=new FrameLayout(this);
        box.setBackgroundColor(0xff050809);
        TextureView viewer=new TextureView(this);
        viewer.setSurfaceTextureListener(this);
        // The consumer is only one pixel and is covered by an opaque label.
        box.addView(viewer,new FrameLayout.LayoutParams(1,1));
        TextView caption=new TextView(this);
        caption.setGravity(Gravity.CENTER);
        caption.setBackgroundColor(0xff050809);
        caption.setTextColor(0xff607879);
        caption.setTextSize(14);
        caption.setText("后摄接口自检\n仅统计帧率和亮度，完成后自动退出");
        box.addView(caption,new FrameLayout.LayoutParams(-1,-1));
        setContentView(box);
        sensors=(SensorManager)getSystemService(SENSOR_SERVICE);
        Sensor g=sensors.getDefaultSensor(Sensor.TYPE_ACCELEROMETER);
        if(g!=null)sensors.registerListener(this,g,SensorManager.SENSOR_DELAY_NORMAL);
        handler.postDelayed(new Runnable(){public void run(){end("timeout");}},25500);
        Log.i(TAG,"begin");
    }
    @Override public void onSensorChanged(SensorEvent e) {
        if(zCount<200) {totalZ+=Math.round(e.values[2]*1000);++zCount;}
    }
    @Override public void onAccuracyChanged(Sensor s,int a) {}
    static boolean off(Camera.Parameters p) {
        return p.getFlashMode()==null || Camera.Parameters.FLASH_MODE_OFF.equals(p.getFlashMode());
    }
    @Override public void onSurfaceTextureAvailable(SurfaceTexture texture,int w,int h) {
        if(ended || camera!=null)return;
        try {
            Camera.CameraInfo info=new Camera.CameraInfo();
            Camera.getCameraInfo(0,info);
            if(info.facing!=Camera.CameraInfo.CAMERA_FACING_BACK) {end("wrong-camera");return;}
            camera=Camera.open(0);
            camera.setErrorCallback(new Camera.ErrorCallback(){
                public void onError(int e,Camera c){end("hal-"+e);}
            });
            Camera.Parameters p=camera.getParameters();
            if(p.getSupportedFlashModes()!=null && p.getSupportedFlashModes().contains(Camera.Parameters.FLASH_MODE_OFF))
                p.setFlashMode(Camera.Parameters.FLASH_MODE_OFF);
            if(!off(p)){end("flash-state");return;}
            p.setPreviewSize(W,H);
            p.setPreviewFormat(ImageFormat.NV21);
            if(p.isAutoExposureLockSupported())p.setAutoExposureLock(false);
            if(p.getSupportedColorEffects()!=null && p.getSupportedColorEffects().contains("none"))
                p.setColorEffect("none");
            p.setExposureCompensation(0);
            camera.setParameters(p);
            p=camera.getParameters();
            if(!off(p) || p.getPreviewSize().width!=W || p.getPreviewSize().height!=H || p.getPreviewFormat()!=17) {
                end("unsupported-format");return;
            }
            unit=p.getExposureCompensationStep();
            step=unit>0 ? Math.min(Math.min(p.getMaxExposureCompensation(),-p.getMinExposureCompensation()),
                          Math.max(1,Math.round(1.5f/unit))) : 0;
            invert=p.getSupportedColorEffects()!=null && p.getSupportedColorEffects().contains("negative");
            Log.i(TAG,String.format(Locale.ROOT,"config facing=back width=640 height=480 flash=off unit=%.4f min=%d max=%d negative=%b",
                unit,p.getMinExposureCompensation(),p.getMaxExposureCompensation(),invert));
            camera.setPreviewTexture(texture);
            camera.setPreviewCallbackWithBuffer(this);
            for(int i=0;i<4;i++) camera.addCallbackBuffer(new byte[W*H*3/2]);
            camera.startPreview();
            advance();
        } catch(Exception e){end("open-"+e.getClass().getSimpleName());}
    }
    private void advance() {
        if(ended)return;
        if(phase>=0) {
            if(samples==0 || frames<8 || first>=last){end("no-frames");return;}
            double mean=(double)sum/samples;
            double sd=Math.sqrt(Math.max(0,(double)squares/samples-mean*mean));
            Log.i(TAG,String.format(Locale.ROOT,
              "phase=%s fps=%.2f frames=%d texture=%d samples=%d y=%.3f sd=%.3f lo=%d hi=%d dark_pct=%.2f bright_pct=%.2f varied=%d/%d",
              label,1000.0*(frames-1)/(last-first),frames,textureCount,n,mean,sd,lo,hi,100.0*below/samples,
              100.0*high/samples,changes,n-1));
        }
        ++phase;
        if(step==0 && phase==1)phase=3;
        if(!invert && phase==3)phase=4;
        if(phase>=5){end("done");return;}
        try {
            Camera.Parameters p=camera.getParameters();
            int bias=phase==1?step:phase==2?-step:0;
            if(!off(p)){end("unexpected-flash");return;}
            if(phase>0){
                p.setExposureCompensation(bias);
                if(invert)p.setColorEffect(phase==3?"negative":"none");
                camera.setParameters(p);
            }
            Camera.Parameters applied=camera.getParameters();
            if(!off(applied) || applied.getExposureCompensation()!=bias ||
               (invert && !(phase==3?"negative":"none").equals(applied.getColorEffect()))) {
                end("not-applied");return;
            }
            label=new String[]{"auto","plus","minus","negative","restored"}[phase];
            Log.i(TAG,String.format(Locale.ROOT,"applied=%s ev=%.3f",label,unit*bias));
            n=frames=textureCount=changes=0;
            sum=squares=first=last=samples=prev=below=high=0;
            lo=256;hi=-1;
            started=SystemClock.elapsedRealtime();
            handler.postDelayed(new Runnable(){public void run(){advance();}},phase==0?3900:3150);
        } catch(Exception e){end("parameters-"+e.getClass().getSimpleName());}
    }
    @Override public void onPreviewFrame(byte[] data,Camera c) {
        if(ended || c!=camera || data==null)return;
        if(data.length<W*H){end("size");return;}
        long now=SystemClock.elapsedRealtime();
        if(now-started>=1000) {
            if(frames++==0)first=now;
            last=now;
            long cur=0;
            for(int y=4;y<H;y+=8)for(int x=4;x<W;x+=8){
                int v=data[y*W+x]&255;
                ++samples;sum+=v;squares+=v*v;cur+=v;
                lo=Math.min(lo,v);hi=Math.max(hi,v);
                if(v<=12)below++;
                if(v>=243)high++;
            }
            if(n>0 && prev!=cur) ++changes;
            prev=cur;
            ++n;
        }
        if(!ended) c.addCallbackBuffer(data);
    }
    @Override public void onSurfaceTextureUpdated(SurfaceTexture t){
        if(!ended && SystemClock.elapsedRealtime()-started>=1000)textureCount++;
    }
    @Override public void onSurfaceTextureSizeChanged(SurfaceTexture t,int w,int h){}
    @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture t){end("surface");return true;}
    @Override protected void onPause(){end("pause");super.onPause();}
    private void end(String status) {
        if(ended)return;
        ended=true;handler.removeCallbacksAndMessages(null);
        if(sensors!=null)sensors.unregisterListener(this);
        if(camera!=null){
            try{camera.setPreviewCallbackWithBuffer(null);camera.stopPreview();}catch(Exception ignored){}
            camera.release();camera=null;
        }
        String pose=zCount==0?"unknown":totalZ>zCount*8700L?"screen-up":totalZ<zCount*(-8700L)?"screen-down":"tilted";
        Log.i(TAG,"end status="+status+" pose="+pose+" released=1");
        finish();
    }
}
