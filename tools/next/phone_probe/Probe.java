package org.ctclab.interfacecheck;

import android.app.ActivityManager;
import android.app.Instrumentation;
import android.content.Context;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.params.StreamConfigurationMap;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaCodecList;
import android.os.Bundle;
import android.os.Process;
import android.os.SystemClock;
import android.util.Size;
import java.util.ArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

public final class Probe extends Instrumentation {
    private Bundle options;
    private int count;
    private static final String AAC="audio/mp4a-latm", OPUS="audio/opus", AVC="video/avc";
    @Override public void onCreate(Bundle b){super.onCreate(b);options=b;start();}
    private void report(String line){
        Bundle b=new Bundle();b.putString("row",line);sendStatus(1,b);
    }
    private void sensor(SensorManager sm,int type) throws Exception{
        Sensor s=sm.getDefaultSensor(type);
        if(s==null){report("SENSOR type="+type+" missing");return;}
        CountDownLatch first=new CountDownLatch(1);
        SensorEventListener l=new SensorEventListener(){
            @Override public void onSensorChanged(SensorEvent e){
                if(e.sensor.getType()==type && e.timestamp>0 && e.values.length>0 && Float.isFinite(e.values[0]))first.countDown();
            }
            @Override public void onAccuracyChanged(Sensor s,int accuracy){}
        };
        boolean active=sm.registerListener(l,s,SensorManager.SENSOR_DELAY_NORMAL);
        try{report("SENSOR type="+type+" registered="+active+" event="+(active && first.await(2400,TimeUnit.MILLISECONDS)));}
        finally{sm.unregisterListener(l);}
    }
    private void cameras() throws Exception{
        CameraManager cm=(CameraManager)getTargetContext().getSystemService(Context.CAMERA_SERVICE);
        String[] list=cm.getCameraIdList();
        report("CAMERAS count="+list.length);
        for(String id:list){
            CameraCharacteristics v=cm.getCameraCharacteristics(id);
            StreamConfigurationMap cfg=v.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
            int[] types=cfg==null?new int[0]:cfg.getOutputFormats();
            Size[] sizes=cfg==null?null:cfg.getOutputSizes(android.graphics.SurfaceTexture.class);
            boolean vga=false,hd=false,fhd=false;
            if(sizes!=null)for(Size xy:sizes){
                vga|=xy.getWidth()==640&&xy.getHeight()==480;
                hd|=xy.getWidth()==1280&&xy.getHeight()==720;
                fhd|=xy.getWidth()==1920&&xy.getHeight()==1080;
            }
            report("CAMERA facing="+v.get(CameraCharacteristics.LENS_FACING)+" level="+v.get(CameraCharacteristics.INFO_SUPPORTED_HARDWARE_LEVEL)
               +" formats="+types.length+" preview="+(sizes==null?0:sizes.length)+" vga="+vga+" hd="+hd+" fhd="+fhd);
        }
    }
    private void codecs(){
        for(MediaCodecInfo c:new MediaCodecList(MediaCodecList.ALL_CODECS).getCodecInfos()){
            if(c.getName().contains("qcom.video.decoder") || c.getName().equals("c2.android.opus.encoder"))report("ALL "+c.getName());
        }
        MediaCodecList catalog=new MediaCodecList(MediaCodecList.REGULAR_CODECS);
        MediaCodecInfo[] entries=catalog.getCodecInfos();
        report("REGULAR_CODECS total="+entries.length);
        for(MediaCodecInfo codec:entries){
            for(String m:codec.getSupportedTypes()){
                if(!m.equals(AVC)&&!m.equals("video/hevc")&&!m.equals(AAC)&&!m.equals(OPUS)&&!m.equals("video/x-vnd.on2.vp8"))continue;
                report("CODEC "+(codec.isEncoder()?"enc":"dec")+" "+m+" "+codec.getName()+" hw="+codec.isHardwareAccelerated());
            }
        }
    }
    private interface Job {void run() throws Exception;}
    private void part(String name,Job j){
        long t=SystemClock.elapsedRealtime();
        try{j.run();report("PART "+name+" ok ms="+(SystemClock.elapsedRealtime()-t));}
        catch(Exception|LinkageError e){
            String why=e instanceof MediaCodec.CodecException?((MediaCodec.CodecException)e).getDiagnosticInfo():e.getClass().getSimpleName();
            report("PART "+name+" unavailable="+why+" ms="+(SystemClock.elapsedRealtime()-t));count++;
        }
    }
    @Override public void onStart(){
        String mode=options==null?"all":options.getString("mode","all");
        ActivityManager am=(ActivityManager)getTargetContext().getSystemService(Context.ACTIVITY_SERVICE);
        report("BEGIN sdk="+android.os.Build.VERSION.SDK_INT+" mode="+mode+" bits="+(Process.is64Bit()?64:32)+" lowram="+am.isLowRamDevice()+" class="+am.getMemoryClass());
        if(mode.equals("all")){
            SensorManager sm=(SensorManager)getTargetContext().getSystemService(Context.SENSOR_SERVICE);
            part("accelerometer",()->sensor(sm,Sensor.TYPE_ACCELEROMETER));
            part("proximity",()->sensor(sm,Sensor.TYPE_PROXIMITY));
            part("camera2",this::cameras);
            part("gles",()->report(Frames.checkGles()));
        }
        part("codec-list",this::codecs);
        if(mode.equals("csd")){
            part("aac",()->report(Frames.audio(AAC,null)));
            part("opus-encoder",()->report(Frames.audio(OPUS,null,"encode-only",false)));
            part("opus-default",()->report(Frames.audio(OPUS,null)));
            part("opus-c2",()->report(Frames.audio(OPUS,null,"c2.android.opus.decoder",false)));
            part("opus-split-omx",()->report(Frames.audio(OPUS,null,"OMX.google.opus.decoder",true)));
        }else if(mode.startsWith("film")){
            part("playback",()->report(Film.run(getTargetContext(),mode.contains("soft"),!mode.endsWith("fast"))));
        }else if(mode.equals("surface")||mode.equals("google")||mode.equals("vendor")){
            String target=mode.equals("google")?"OMX.google.h264.decoder":(mode.equals("vendor")?"OMX.qcom.video.decoder.avc":null);
            part("buffer-480p",()->report(Frames.video(640,480,60,target,false)));
            part("display-480p",()->report(Frames.video(640,480,60,target,true)));
            part("buffer-720p",()->report(Frames.video(1280,720,60,target,false)));
            part("display-720p",()->report(Frames.video(1280,720,60,target,true)));
        }else if(mode.equals("direct")){
            part("c2-opus",()->report(Frames.audio(OPUS,"c2.android.opus.encoder")));
            part("direct-qcom-avc",()->report(Frames.video(640,480,12,"OMX.qcom.video.decoder.avc")));
        }else if(!mode.equals("list")){
            part("aac",()->report(Frames.audio(AAC,null)));
            part("opus",()->report(Frames.audio(OPUS,null)));
            if(mode.equals("all")||mode.equals("video")){
                part("h264-480p",()->report(Frames.video(640,480,30)));
                part("h264-720p",()->report(Frames.video(1280,720,30)));
            }
        }
        report("COMPLETE unavailable="+count);
        Bundle result=new Bundle();result.putString("summary","completed");finish(-1,result);
    }
}
