// SPDX-License-Identifier: Apache-2.0
package org.ctclab.audiocheck;

import android.app.Instrumentation;
import android.media.MediaCodec;
import android.media.MediaFormat;
import android.os.Bundle;
import android.os.SystemClock;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.io.DataInputStream;

// A fixed test vector from libopus. No speaker, microphone or user media.
public final class Probe extends Instrumentation {
    public void onCreate(Bundle b) { super.onCreate(b); start(); }
    private void out(String line) {
        Bundle b=new Bundle();
        b.putString("row",line);
        sendStatus(1,b);
    }
    private ByteBuffer packet(int n) {
        return ByteBuffer.allocateDirect(n).order(ByteOrder.LITTLE_ENDIAN);
    }
    private void decode(String which) throws Exception {
        MediaFormat f=MediaFormat.createAudioFormat("audio/opus",48000,1);
        ByteBuffer h=packet(19);
        h.put("OpusHead".getBytes("US-ASCII")).put((byte)1).put((byte)1)
            .putShort((short)312).putInt(48000).putShort((short)0).put((byte)0).flip();
        f.setByteBuffer("csd-0",h);
        ByteBuffer delay=packet(8),pre=packet(8);
        delay.putLong(6500000L).flip();pre.putLong(80000000L).flip();
        f.setByteBuffer("csd-1",delay);f.setByteBuffer("csd-2",pre);
        MediaCodec codec=which==null?MediaCodec.createDecoderByType("audio/opus"):MediaCodec.createByCodecName(which);
        int frames=0,pcm=0,n=0;
        boolean done=false,eos=false;
        double a=0,b=0;
        int na=0,nb=0;
        try(DataInputStream in=new DataInputStream(getContext().getAssets().open("test.packets"))) {
            codec.configure(f,null,null,0);codec.start();
            long end=SystemClock.elapsedRealtime()+5500;
            MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
            while(!done && SystemClock.elapsedRealtime()<end) {
                if(!eos) {
                    int id=codec.dequeueInputBuffer(6000);
                    if(id>=0) {
                        if(n==40) {
                            codec.queueInputBuffer(id,0,0,n*20000L,MediaCodec.BUFFER_FLAG_END_OF_STREAM);eos=true;
                        } else {
                            int len=in.readUnsignedShort();
                            if(len<=0 || len>1275) throw new IllegalArgumentException();
                            byte[] bytes=new byte[len];in.readFully(bytes);
                            ByteBuffer buf=codec.getInputBuffer(id);buf.clear();buf.put(bytes);
                            codec.queueInputBuffer(id,0,len,n*20000L,0);n++;
                        }
                    }
                }
                int id=codec.dequeueOutputBuffer(info,5000);
                if(id>=0) {
                    if(info.size>0 && (info.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)==0) {
                        ByteBuffer buf=codec.getOutputBuffer(id).duplicate().order(ByteOrder.LITTLE_ENDIAN);
                        buf.position(info.offset);buf.limit(info.offset+info.size);
                        while(buf.remaining()>=2) {
                            double v=buf.getShort();
                            int group=(pcm/960)%10;
                            if(group>=2 && group<=4) {a+=v*v;na++;}
                            if(group>=7 && group<=9) {b+=v*v;nb++;}
                            pcm++;
                        }
                        frames++;
                    }
                    done=(info.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0;
                    codec.releaseOutputBuffer(id,false);
                }
            }
            int ratio=(int)Math.round(10*Math.sqrt((a/Math.max(1,na))/Math.max(1,b/Math.max(1,nb))));
            boolean ok=done && frames>0 && n==40 && pcm>37200 && pcm<=38400 && ratio>=55;
            out("OPUS decoder="+codec.getName()+" in="+n+" frames="+frames+" samples="+pcm+
                    " ratio_x10="+ratio+" eos="+done+" pass="+ok);
        } finally {codec.release();}
    }
    public void onStart() {
        for(String s:new String[]{null,"OMX.google.opus.decoder"}) {
            try { decode(s); } catch(Exception ex) { out("OPUS mode="+(s==null?"auto":"omx")+" error="+ex.getClass().getSimpleName()); }
        }
        try {
            MediaCodec enc=MediaCodec.createEncoderByType("audio/opus");
            out("OPUS encoder="+enc.getName());
            enc.release();
        } catch(Exception ex) { out("OPUS encoder_error="+ex.getClass().getSimpleName()); }
        finish(-1,new Bundle());
    }
}
