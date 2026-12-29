// SPDX-License-Identifier: Apache-2.0
package org.ctclab.panel;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.appwidget.AppWidgetManager;
import android.content.pm.PackageManager;
import android.media.AudioAttributes;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.os.Build;
import android.os.Process;
import android.os.SystemClock;
import android.system.Os;
import android.util.Log;
import android.widget.TextView;
import java.util.Locale;

/** Uses public Android interfaces only. The isolated guest has no sound card. */
final class Interfaces {
    private final Activity app;
    private final TextView view;
    private final StringBuilder rows=new StringBuilder();
    private volatile boolean closed;
    private boolean all=true;
    Interfaces(Activity app){
        this.app=app;
        view=new TextView(app);
    }
    void show(){
        if(!"ctcvirt".equals(Build.HARDWARE) || Build.VERSION.SDK_INT!=33){
            new AlertDialog.Builder(app).setMessage("仅适用于本次 Android 13 虚拟设备").setPositiveButton("返回",null).show();
            return;
        }
        int p=(int)(app.getResources().getDisplayMetrics().density*18);
        view.setTextSize(14);view.setPadding(p,p,p,p);view.setLineSpacing(2,1.14f);
        view.setTextColor(0xff162f38);
        view.setBackgroundColor(0xfff2f5f3);
        view.setText("正在检查系统接口…");
        android.widget.ScrollView sc=new android.widget.ScrollView(app);sc.addView(view);
        AlertDialog dialog=new AlertDialog.Builder(app).setTitle("虚拟设备自检").setView(sc).setPositiveButton("返回",null).create();
        dialog.setOnDismissListener(d -> closed=true);
        dialog.show();
        new Thread(this::run,"LabInterfaces").start();
    }
    private void line(String human,String name,boolean pass){
        all &=pass;
        Log.i("CtcLab","CTC_INTERFACE "+name+" ok="+pass);
        rows.append(human).append(pass?"\n":"  ·  未通过\n");
        final String result=rows.toString();
        app.runOnUiThread(()->{if(!closed && !app.isDestroyed())view.setText(result);});
    }
    private void stream(AudioManager m,int stream,String type,String name){
        int lo=m.getStreamMinVolume(stream),hi=m.getStreamMaxVolume(stream);
        boolean ordered=hi>lo && hi-lo<=256;
        float previous=Float.NEGATIVE_INFINITY;int steps=0;
        if(ordered)for(int i=lo;i<=hi;i++){
            float v=m.getStreamVolumeDb(stream,i,AudioDeviceInfo.TYPE_BUILTIN_SPEAKER);
            if(Float.isNaN(v) || v<previous || (!Float.isFinite(v) && i!=lo))ordered=false;
            if(i>lo && v>previous)steps++;
            previous=v;
        }
        line(type+"    "+lo+" – "+hi+"  ·  递增 "+steps+" 级","curve id="+name+" min="+lo+" max="+hi+" inc="+steps,ordered && steps>=2 && Float.isFinite(previous));
    }
    private void track(int hz,int channels){
        int layout=channels==1?AudioFormat.CHANNEL_OUT_MONO:AudioFormat.CHANNEL_OUT_STEREO;
        int min=AudioTrack.getMinBufferSize(hz,layout,AudioFormat.ENCODING_PCM_16BIT);
        if(min<=0)throw new IllegalStateException("buffer");
        int frames=hz*3;
        AudioFormat format=new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                .setChannelMask(layout).setSampleRate(hz).build();
        AudioTrack player=new AudioTrack.Builder().setAudioFormat(format)
                .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).build())
                .setTransferMode(AudioTrack.MODE_STATIC).setBufferSizeInBytes(frames*channels*2).build();
        try {
            short[] zero=new short[frames*channels];
            int n=player.write(zero,0,zero.length);
            if(n!=zero.length)throw new IllegalStateException("short write");
            player.play();
            int steps=0,prev=0,pos=0,route=0;
            boolean ordered=true;
            long end=SystemClock.elapsedRealtime()+10500;
            while(!closed && SystemClock.elapsedRealtime()<end){
                SystemClock.sleep(50);
                pos=player.getPlaybackHeadPosition();
                if(pos<prev || pos>frames)ordered=false;
                if(pos>prev)steps++;
                prev=pos;
                if(route==0){
                    AudioDeviceInfo device=player.getRoutedDevice();
                    if(device!=null)route=device.getType();
                }
                if(pos>=frames)break;
            }
            boolean ok=ordered && steps>=2 && pos==frames && route==AudioDeviceInfo.TYPE_BUILTIN_SPEAKER;
            line((hz==48000?"48 kHz 双声道":"44.1 kHz 单声道")+"    "+pos+" 帧","pcm hz="+hz+" channels="+channels+
                    " frames="+pos+" target="+frames+" steps="+steps+" route="+route+" ordered="+ordered,ok);
        }finally{
            if(player.getPlayState()==AudioTrack.PLAYSTATE_PLAYING)player.stop();
            player.release();
        }
    }
    private void run(){
        try {
            ActivityManager am=app.getSystemService(ActivityManager.class);
            ActivityManager.MemoryInfo mem=new ActivityManager.MemoryInfo();
            am.getMemoryInfo(mem);
            long total=mem.totalMem/1048576,avail=mem.availMem/1048576;
            String rel=Os.uname().release;
            int bits=Process.is64Bit()?64:32;
            line("Linux  "+rel+"\n控制面板    "+bits+" 位  ·  API "+Build.VERSION.SDK_INT,"kernel="+rel+" bits="+bits+" sdk=33",bits==64);
            line("内存    可用 "+avail+" / 共 "+total+" MiB","memory free="+avail+" total="+total+" lowram="+am.isLowRamDevice(),avail>0 && avail<=total);
            PackageManager pm=app.getPackageManager();
            boolean widgets=pm.hasSystemFeature(PackageManager.FEATURE_APP_WIDGETS) && AppWidgetManager.getInstance(app)!=null;
            boolean bt=pm.hasSystemFeature(PackageManager.FEATURE_BLUETOOTH);
            boolean camera=pm.hasSystemFeature(PackageManager.FEATURE_CAMERA_ANY) || pm.hasSystemFeature(PackageManager.FEATURE_CAMERA);
            line("桌面小部件    "+(widgets?"已连接":"不可用"),"widgets="+widgets,widgets);
            line("蓝牙  "+(bt?"已声明":"未声明")+"  ·  相机  "+(camera?"已声明":"未声明")+"\n","radio="+bt+" camera="+camera,!bt && !camera);
            AudioManager audio=app.getSystemService(AudioManager.class);
            stream(audio,AudioManager.STREAM_MUSIC,"媒体","music");stream(audio,AudioManager.STREAM_RING,"铃声","ring");
            stream(audio,AudioManager.STREAM_ALARM,"闹钟","alarm");stream(audio,AudioManager.STREAM_NOTIFICATION,"通知","notification");
            if(!closed)track(48000,2);
            if(!closed)track(44100,1);
        }catch(RuntimeException | LinkageError e){
            line("检查中止    "+e.getClass().getSimpleName(),"error="+e.getClass().getSimpleName(),false);
        }
        if(!closed)line(all?"\n检查通过  ·  播放仅使用静音数据":"\n检查结束  ·  存在异常","complete",all);
    }
}

