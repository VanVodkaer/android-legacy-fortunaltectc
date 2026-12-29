// SPDX-License-Identifier: Apache-2.0
package org.ctclab.livecam;

import android.app.Activity;
import android.Manifest;
import android.content.pm.PackageManager;
import android.graphics.ImageFormat;
import android.graphics.SurfaceTexture;
import android.hardware.Camera;
import android.hardware.camera2.*;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.os.*;
import android.util.Log;
import android.view.*;
import android.widget.*;
import java.util.Collections;

/**
 * Feed a covered preview target only, with the flash off. No still capture,
 * recording, microphone, files, pixel dumps or network permissions.
 */
@SuppressWarnings("deprecation")
public final class Live extends Activity implements TextureView.SurfaceTextureListener {
    private final Handler h=new Handler(Looper.getMainLooper());
    private Camera one;
    private CameraDevice two;
    private CameraCaptureSession session;
    private Surface target;
    private int index,api,frames,changes,texture,failed,level=-1,invalid;
    private boolean closed,opening;
    private long prev,first,last,lit,sum,samples;
    private int lo=255,hi=0;
    private static final String TAG="CtcCam12";
    private static final int W=640,H=480;
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE | WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        WindowManager.LayoutParams p=getWindow().getAttributes();
        p.screenBrightness=0.025f;
        getWindow().setAttributes(p);
        index=getIntent().getIntExtra("index",-1);
        api=getIntent().getIntExtra("api",-1);
        if (Build.VERSION.SDK_INT!=32 || !Build.MODEL.equals("SM-G5309W") ||
                (index!=0&&index!=1) || (api!=1&&api!=2) ||
                checkSelfPermission(Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED) {
            finishNow("guard");return;
        }
        FrameLayout view=new FrameLayout(this);
        TextureView tv=new TextureView(this);
        tv.setSurfaceTextureListener(this);
        view.addView(tv,new FrameLayout.LayoutParams(1,1));
        TextView label=new TextView(this);
        label.setText("相机预览自检\\n只统计帧数和亮度，不保存画面".replace("\\n","\n"));
        label.setGravity(Gravity.CENTER);
        label.setTextColor(0xff77938f);label.setBackgroundColor(0xff081311);
        view.addView(label,new FrameLayout.LayoutParams(-1,-1));
        setContentView(view);
        h.postDelayed(()->finishNow("timeout"),12500);
    }
    private void previewStart() {
        h.postDelayed(()->finishNow(frames>0 && texture>0?"ok":"empty"),4800);
    }
    @Override public void onSurfaceTextureAvailable(SurfaceTexture st,int width,int height) {
        if (opening||closed)return;
        opening=true;
        st.setDefaultBufferSize(W,H);
        try{
            if(api==1) legacy(st); else modern(st);
        } catch(Exception e){finishNow("setup"+e.getClass().getSimpleName());}
    }
    private void legacy(SurfaceTexture st)throws Exception{
        Camera.CameraInfo ci=new Camera.CameraInfo();
        Camera.getCameraInfo(index,ci);
        if (ci.facing!=(index==0?Camera.CameraInfo.CAMERA_FACING_BACK:Camera.CameraInfo.CAMERA_FACING_FRONT)) {
            finishNow("lens");return;
        }
        one=Camera.open(index);
        one.setErrorCallback((code,c)->finishNow("hal"+code));
        Camera.Parameters p=one.getParameters();
        if(p.getSupportedFlashModes()!=null&&p.getSupportedFlashModes().contains(Camera.Parameters.FLASH_MODE_OFF))
            p.setFlashMode(Camera.Parameters.FLASH_MODE_OFF);
        boolean size=false;
        for(Camera.Size s:p.getSupportedPreviewSizes()) if(s.width==W && s.height==H)size=true;
        if(!size || !p.getSupportedPreviewFormats().contains(ImageFormat.NV21)){finishNow("format");return;}
        p.setPreviewSize(W,H);
        p.setPreviewFormat(ImageFormat.NV21);
        one.setParameters(p);
        p=one.getParameters();
        if(p.getFlashMode()!=null&&!Camera.Parameters.FLASH_MODE_OFF.equals(p.getFlashMode())){finishNow("flash");return;}
        one.setPreviewTexture(st);
        for(int k=0;k<3;k++)one.addCallbackBuffer(new byte[W*H*3/2]);
        one.setPreviewCallbackWithBuffer((buf,c)->{
            if(closed)return;
            if(buf==null || buf.length<W*H){invalid++;return;}
            long total=0;
            for(int j=512;j<W*H-512;j+=311) {
                int y=buf[j]&255;
                if(y<lo)lo=y;
                if(y>hi)hi=y;
                if(y>35)lit++;
                total+=y;samples++;
            }
            sum+=total;
            if(frames>0&&prev!=total)changes++;
            prev=total;tick();
            if(!closed)c.addCallbackBuffer(buf);
        });
        one.startPreview();
        previewStart();
    }
    private void tick(){
        last=SystemClock.elapsedRealtime();
        if(frames==0)first=last;
        ++frames;
    }
    private void modern(SurfaceTexture st)throws Exception{
        CameraManager cm=getSystemService(CameraManager.class);
        String id=Integer.toString(index);
        CameraCharacteristics cc=cm.getCameraCharacteristics(id);
        level=cc.get(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL);
        Integer facing=cc.get(CameraCharacteristics.LENS_FACING);
        if(facing==null||facing!=(index==0?CameraCharacteristics.LENS_FACING_BACK:CameraCharacteristics.LENS_FACING_FRONT)){
            finishNow("lens");return;
        }
        StreamConfigurationMap map=cc.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
        boolean size=false;
        for(android.util.Size s:map.getOutputSizes(SurfaceTexture.class))if(s.getWidth()==W&&s.getHeight()==H)size=true;
        if(!size){finishNow("format");return;}
        target=new Surface(st);
        cm.openCamera(id,new CameraDevice.StateCallback(){
            @Override public void onError(CameraDevice d,int code){d.close();finishNow("device"+code);}
            @Override public void onDisconnected(CameraDevice d){d.close();finishNow("disconnect");}
            @Override public void onOpened(CameraDevice d) {
                if(closed){d.close();return;}
                two=d;
                try {
                    final CaptureRequest.Builder request=d.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
                    request.addTarget(target);
                    request.set(CaptureRequest.FLASH_MODE,CaptureRequest.FLASH_MODE_OFF);
                    request.set(CaptureRequest.CONTROL_AE_MODE,CaptureRequest.CONTROL_AE_MODE_ON);
                    d.createCaptureSession(Collections.singletonList(target),new CameraCaptureSession.StateCallback(){
                        @Override public void onConfigureFailed(CameraCaptureSession cs){cs.close();finishNow("configure");}
                        @Override public void onConfigured(CameraCaptureSession cs) {
                            if(closed){cs.close();return;}
                            session=cs;
                            try{
                                cs.setRepeatingRequest(request.build(),new CameraCaptureSession.CaptureCallback(){
                                    @Override public void onCaptureCompleted(CameraCaptureSession s,CaptureRequest r,TotalCaptureResult v){if(!closed)tick();}
                                    @Override public void onCaptureFailed(CameraCaptureSession s,CaptureRequest r,CaptureFailure v){failed++;}
                                },h);
                                previewStart();
                            }catch(Exception e){finishNow("repeat"+e.getClass().getSimpleName());}
                        }
                    },h);
                }catch(Exception e){finishNow("open"+e.getClass().getSimpleName());}
            }
        },h);
    }
    @Override public void onSurfaceTextureUpdated(SurfaceTexture t){if(!closed)texture++;}
    @Override public void onSurfaceTextureSizeChanged(SurfaceTexture t,int w,int h){}
    @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture t){finishNow("surface");return true;}
    @Override public void onPause(){finishNow("paused");super.onPause();}
    private void finishNow(String status){
        if(closed)return;
        closed=true;
        h.removeCallbacksAndMessages(null);
        if(one!=null){
            try {one.setPreviewCallbackWithBuffer(null);one.stopPreview();}catch(Exception ignored){}
            one.release();one=null;
        }
        if(session!=null)session.close();
        if(two!=null)two.close();
        if(target!=null)target.release();
        long elapsed=last-first;
        Log.i(TAG,"done status="+status+" api="+api+" index="+index+" level="+level+" frames="+frames+
            " updates="+texture+" failures="+failed+" invalid="+invalid+" span_ms="+elapsed+
            " fps10="+(elapsed>0?(frames-1)*10000L/elapsed:0)+" changes="+changes+
            " ymean="+(samples==0?-1:sum/samples)+" ylo="+(samples==0?-1:lo)+
            " yhi="+(samples==0?-1:hi)+" lit1000="+(samples==0?-1:(lit*1000)/samples));
        finish();
    }
}
