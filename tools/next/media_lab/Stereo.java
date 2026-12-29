package org.ctclab.interfacecheck;

import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.os.SystemClock;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Locale;
import java.util.Random;

/** Two repeatable, unrelated streams of low-pass test noise. Memory only. */
final class Stereo {
    private static final int RATE=48000, N=48, SEARCH=3072;
    private static void check(boolean good,String reason) {
        if (!good) throw new IllegalStateException(reason);
    }
    private static short[] stimulus(int samples) {
        short[] pcm=new short[2*samples];
        Random random=new Random(822001L);
        for (int side=0;side<2;side++) {
            int value=0, next=0, stride=side==0?11:13;
            for (int t=0;t<samples;t++) {
                if (t%stride==0) {
                    value=next;
                    next=random.nextInt(28001)-14000;
                }
                pcm[t*2+side]=(short)(value+(next-value)*(t%stride)/stride);
            }
        }
        return pcm;
    }
    private static Frames.Record process(MediaCodec codec,MediaFormat format,int step,short[] input,
                                         Frames.Record encoded) {
        boolean encoding=(input!=null);
        int frames=encoding?N:encoded.frames.size();
        Frames.Record output=new Frames.Record();
        try {
            codec.configure(format,null,null,encoding?MediaCodec.CONFIGURE_FLAG_ENCODE:0);
            codec.start();
            long deadline=SystemClock.elapsedRealtime()+20000;
            long pts=0;
            for(int i=0;i<=frames;) {
                check(SystemClock.elapsedRealtime()<deadline,"codec timeout");
                int slot=codec.dequeueInputBuffer(12000);
                if(slot>=0) {
                    ByteBuffer data=codec.getInputBuffer(slot);
                    data.clear(); data.order(ByteOrder.LITTLE_ENDIAN);
                    if(i<frames) {
                        if(encoding) {
                            data.asShortBuffer().put(input,2*i*step,step*2);
                            data.position(step*4);
                            pts=i*step*1000000L/RATE;
                        } else {
                            Frames.Unit packet=encoded.frames.get(i);
                            data.put(packet.payload);pts=packet.time;
                        }
                    } else pts+=step*1000000L/RATE;
                    codec.queueInputBuffer(slot,0,data.position(),pts,i==frames?MediaCodec.BUFFER_FLAG_END_OF_STREAM:0);
                    ++i;
                }
                output.collect(codec,false);
            }
            output.drain(codec);
            codec.stop();
            return output;
        } finally {codec.release();}
    }
    private static double corr(short[] a,short[] b,int lag,int side,int other,int begin,int end,int stride) {
        long xy=0, xx=0, yy=0;
        for(int i=begin;i<end;i+=stride) {
            int x=a[2*i+side],y=b[2*(i+lag)+other];
            xy+=x*y;xx+=x*x;yy+=y*y;
        }
        return xy/Math.sqrt((double)Math.max(1L,xx)*Math.max(1L,yy));
    }
    static String test(String mime) throws Exception {
        boolean opus=mime.equals("audio/opus");
        int step=opus?960:1024;
        short[] leftRight=stimulus(N*step);
        MediaFormat fmt=MediaFormat.createAudioFormat(mime,RATE,2);
        fmt.setInteger(MediaFormat.KEY_BIT_RATE,128000);
        if(!opus) fmt.setInteger(MediaFormat.KEY_AAC_PROFILE,MediaCodecInfo.CodecProfileLevel.AACObjectLC);
        MediaCodec enc=MediaCodec.createEncoderByType(mime);
        String encoder=enc.getName();
        Frames.Record packets=process(enc,fmt,step,leftRight,null);
        MediaCodec dec=MediaCodec.createDecoderByType(mime);
        String decoder=dec.getName();
        Frames.Record decoded=process(dec,packets.format,step,null,packets);
        check(decoded.format.getInteger(MediaFormat.KEY_SAMPLE_RATE)==RATE,"sample rate");
        check(decoded.format.getInteger(MediaFormat.KEY_CHANNEL_COUNT)==2,"channels");
        check(decoded.format.getInteger(MediaFormat.KEY_PCM_ENCODING,2)==2,"not s16");
        check(decoded.bytes%4==0 && decoded.bytes/4>=step*(N-2),"truncated");
        short[] result=new short[decoded.bytes/2];
        int pos=0;
        for (Frames.Unit packet:decoded.frames) {
            check(packet.payload.length%4==0,"alignment");
            ByteBuffer.wrap(packet.payload).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer()
                      .get(result,pos,packet.payload.length/2);
            pos+=packet.payload.length/2;
        }
        // Estimate codec delay on channel 0. Score both channels at the same lag.
        int begin=SEARCH,end=Math.min(leftRight.length,result.length)/2-SEARCH;
        int bestLag=0;double score=-2;
        for(int lag=-SEARCH;lag<=SEARCH;lag++) {
            double s=corr(leftRight,result,lag,0,0,begin,end,113);
            if(s>score){score=s;bestLag=lag;}
        }
        double l=corr(leftRight,result,bestLag,0,0,begin,end,1);
        double r=corr(leftRight,result,bestLag,1,1,begin,end,1);
        double cross=Math.max(Math.abs(corr(leftRight,result,bestLag,0,1,begin,end,1)),
                              Math.abs(corr(leftRight,result,bestLag,1,0,begin,end,1)));
        double worst=1;
        for(int n=begin;n+step<=end;n+=step)
            for(int ch=0;ch<2;ch++) worst=Math.min(worst,corr(leftRight,result,bestLag,ch,ch,n,n+step,1));
        String line=String.format(Locale.US,
            "SIGNAL mime=%s encoder=%s decoder=%s rate=48000 channels=2 input=%d output=%d compared=%d lag=%d L=%.5f R=%.5f cross=%.5f worst=%.5f",
            mime,encoder,decoder,N*step,result.length/2,end-begin,bestLag,l,r,cross,worst);
        check(l>=.90&&r>=.90&&cross<=.10&&worst>=.75,line);
        return line;
    }
}
