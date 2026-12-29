// SPDX-License-Identifier: Apache-2.0
package org.ctclab.route;

import android.app.Instrumentation;
import android.content.Context;
import android.media.*;
import android.os.Build;
import android.os.Bundle;
import android.os.Process;
import android.os.SystemClock;
import java.util.Locale;

/** Emulator-only. No recording, system volume changes, networking or access to media files. */
public final class Route extends Instrumentation {
    private void row(String value) {
        Bundle status=new Bundle();
        status.putString("route",value);
        sendStatus(1,status);
    }
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        start();
    }
    private boolean curve(AudioManager m,int stream,String label) {
        int lo=m.getStreamMinVolume(stream),hi=m.getStreamMaxVolume(stream);
        float prior=Float.NEGATIVE_INFINITY;
        boolean ordered=true;
        int steps=0;
        StringBuilder samples=new StringBuilder();
        for(int index=lo;index<=hi;++index){
            float v=m.getStreamVolumeDb(stream,index,AudioDeviceInfo.TYPE_BUILTIN_SPEAKER);
            if(Float.isNaN(v) || v < prior || !Float.isFinite(v) && index!=lo)ordered=false;
            if(index>lo && v>prior)steps++;
            if(index>lo)samples.append(',');
            samples.append(Float.isFinite(v)?String.format(Locale.US,"%.2f",v):String.valueOf(v));
            prior=v;
        }
        row("CURVE name="+label+" min="+lo+" max="+hi+" up="+steps+" monotonic="+ordered+" db="+samples);
        return ordered && steps>=2 && hi>lo && Float.isFinite(prior);
    }
    private boolean output(int hz,int channels) {
        int layout=channels==1?AudioFormat.CHANNEL_OUT_MONO:AudioFormat.CHANNEL_OUT_STEREO;
        int min=AudioTrack.getMinBufferSize(hz,layout,AudioFormat.ENCODING_PCM_16BIT);
        if(min<=0)throw new IllegalStateException("minimum buffer "+min);
        int frames=hz*3;
        AudioFormat format=new AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT)
            .setChannelMask(layout).setSampleRate(hz).build();
        AudioTrack player=new AudioTrack.Builder().setAudioFormat(format)
            .setAudioAttributes(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setBufferSizeInBytes(frames*channels*2).setTransferMode(AudioTrack.MODE_STATIC).build();
        try {
            // Only zero-valued PCM. The guest has neither a host audio device nor a microphone.
            short[] silence=new short[frames*channels];
            int accepted=player.write(silence,0,silence.length,AudioTrack.WRITE_BLOCKING);
            if(accepted!=silence.length || player.getState()!=AudioTrack.STATE_INITIALIZED)
                throw new IllegalStateException("static buffer "+accepted);
            player.play();
            int route=0,before=0,pos=0,steps=0;
            long end=SystemClock.elapsedRealtime()+8000;
            boolean monotonic=true;
            while(SystemClock.elapsedRealtime()<end) {
                SystemClock.sleep(40);
                pos=player.getPlaybackHeadPosition();
                if(pos<before || pos>frames)monotonic=false;
                if(pos>before)steps++;
                before=pos;
                if(route==0){
                    AudioDeviceInfo device=player.getRoutedDevice();
                    if(device!=null)route=device.getType();
                }
                if(pos>=hz/2 && route!=0)break;
            }
            row("TRACK rate="+hz+" channels="+channels+" written="+(accepted/channels)+
                " head="+pos+" device="+route+" up="+steps+" monotonic="+monotonic+" minbuf="+min);
            return monotonic && pos>=hz/2 && steps>0 && route==AudioDeviceInfo.TYPE_BUILTIN_SPEAKER;
        } finally {
            if(player.getPlayState()==AudioTrack.PLAYSTATE_PLAYING)player.stop();
            player.release();
        }
    }
    @Override public void onStart() {
        Bundle result=new Bundle();
        if(!"ctcvirt".equals(Build.HARDWARE) || Build.VERSION.SDK_INT!=32 || !"fortunaltectc".equals(Build.DEVICE) || Process.is64Bit() || !"3.10.28-ctc32-virt".equals(android.system.Os.uname().release)){
            result.putString("summary","wrong platform");finish(0,result);return;
        }
        int bits=Process.is64Bit()?64:32;
        row("BEGIN bits="+bits+" sdk=32");
        try {
            AudioManager m=getTargetContext().getSystemService(AudioManager.class);
            boolean speaker=false;
            for(AudioDeviceInfo dev:m.getDevices(AudioManager.GET_DEVICES_OUTPUTS)) {
                if(dev.getType()==AudioDeviceInfo.TYPE_BUILTIN_SPEAKER)speaker=true;
            }
            row("OUTPUT built_in="+speaker);
            int curves=0,tracks=0;
            if(curve(m,AudioManager.STREAM_MUSIC,"media"))curves++;
            if(curve(m,AudioManager.STREAM_RING,"ring"))curves++;
            if(curve(m,AudioManager.STREAM_ALARM,"alarm"))curves++;
            if(curve(m,AudioManager.STREAM_NOTIFICATION,"notification"))curves++;
            if(output(48000,2))tracks++;
            if(output(44100,1))tracks++;
            row("END bits="+bits+" curves="+curves+" tracks="+tracks);
            result.putString("summary",curves==4 && tracks==2 && speaker?"success":"incomplete");
        } catch(Exception e) {
            row("ERROR class="+e.getClass().getSimpleName());
            result.putString("summary","error");
        }
        finish(-1,result);
    }
}
