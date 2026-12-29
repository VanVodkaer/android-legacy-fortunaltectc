package org.ctclab.interfacecheck;
import android.media.Image;
import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.os.SystemClock;
import java.nio.ByteBuffer;

/** 12 synthetic 4:2:0 test pictures with independent moving luma and chroma blocks. */
final class VideoLoop {
    static final int W=320,H=240,N=12,EOS=MediaCodec.BUFFER_FLAG_END_OF_STREAM;
    static final String MIME="video/avc";
    static void expect(boolean p,String reason){if(!p)throw new IllegalStateException(reason);}
    static long pts(int n){return 1000000L+n*1000000L/30;}
    static int value(int p,int n,int block){
        if(p==0)return 38+46*((n+block)%4);
        return 86+39*((n+(p==1?block:3-block)+p)%3);
    }
    static void paint(Image img,int n) {
        expect(img!=null && img.getPlanes().length==3,"missing YUV input planes");
        for(int p=0;p<3;p++){
            Image.Plane plane=img.getPlanes()[p];
            int w=W>>(p==0?0:1), h=H>>(p==0?0:1);
            ByteBuffer dst=plane.getBuffer().duplicate();
            int row=plane.getRowStride(), pixel=plane.getPixelStride(),start=dst.position();
            byte[] line=new byte[(w-1)*pixel+1];
            for(int half=0;half<2;half++) {
                for(int x=0;x<w;x++)line[x*pixel]=(byte)value(p,n,half*2+(x<w/2?0:1));
                for(int y=half*h/2;y<(half+1)*h/2;y++){
                    int off=start+y*row;
                    if(pixel==1){dst.position(off);dst.put(line);}
                    else for(int x=0;x<w;x++)dst.put(off+x*pixel,line[x*pixel]);
                }
            }
        }
    }
    static int compare(Image img,int n){
        expect(img!=null && img.getPlanes().length==3,"missing decoded YUV image");
        int worst=0;
        for(int p=0;p<3;p++){
            Image.Plane plane=img.getPlanes()[p];
            int w=W>>(p==0?0:1),h=H>>(p==0?0:1);
            ByteBuffer src=plane.getBuffer().duplicate();
            for(int k=0;k<4;k++){
                int x=w/4+(k%2)*(w/2),y=h/4+(k/2)*(h/2);
                int actual=src.get(src.position()+y*plane.getRowStride()+x*plane.getPixelStride())&255;
                worst=Math.max(worst,Math.abs(actual-value(p,n,k)));
            }
        }
        return worst;
    }
    static String test() throws Exception{
        MediaFormat f=MediaFormat.createVideoFormat(MIME,W,H);
        f.setInteger(MediaFormat.KEY_FRAME_RATE,30);
        f.setInteger(MediaFormat.KEY_BIT_RATE,1500000);
        f.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL,1);
        f.setInteger(MediaFormat.KEY_COLOR_FORMAT,MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible);
        Frames.Record packets=new Frames.Record();
        MediaCodec c=MediaCodec.createEncoderByType(MIME);
        String encoder=c.getName();
        try{
            c.configure(f,null,null,MediaCodec.CONFIGURE_FLAG_ENCODE);
            c.start();
            long until=SystemClock.elapsedRealtime()+75000;
            for(int n=0;n<=N;) {
                expect(SystemClock.elapsedRealtime()<until,"encoder timeout "+n);
                int slot=c.dequeueInputBuffer(15000);
                if(slot>=0){
                    if(n<N)paint(c.getInputImage(slot),n);
                    c.queueInputBuffer(slot,0,n<N?W*H*3/2:0,pts(n),n==N?EOS:0);n++;
                }
                packets.collect(c,false);
            }
            packets.drain(c);c.stop();
        } finally {c.release();}
        expect(packets.frames.size()==N,"encoded count="+packets.frames.size());
        packets.format.setInteger(MediaFormat.KEY_COLOR_FORMAT,MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible);
        MediaCodec dec=MediaCodec.createDecoderByType(MIME);
        String decoder=dec.getName();
        int done=0,worst=0;
        try {
            dec.configure(packets.format,null,null,0);dec.start();
            MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
            boolean eos=false;
            long until=SystemClock.elapsedRealtime()+75000;
            int n=0;
            while(!eos && SystemClock.elapsedRealtime()<until){
                if(n<=N){
                    int slot=dec.dequeueInputBuffer(10000);
                    if(slot>=0){
                        if(n<N) {
                            Frames.Unit u=packets.frames.get(n);
                            ByteBuffer b=dec.getInputBuffer(slot);b.clear();b.put(u.payload);
                            dec.queueInputBuffer(slot,0,u.payload.length,u.time,0);
                        } else dec.queueInputBuffer(slot,0,0,pts(N),EOS);
                        n++;
                    }
                }
                int out=dec.dequeueOutputBuffer(info,12000);
                if(out>=0){
                    try {
                        if(info.size>0 && (info.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)==0){
                            expect(done<N && info.presentationTimeUs==pts(done),"PTS "+done+" got="+info.presentationTimeUs);
                            worst=Math.max(worst,compare(dec.getOutputImage(out),done));done++;
                        }
                        eos=(info.flags&EOS)!=0;
                    } finally {dec.releaseOutputBuffer(out,false);}
                }
            }
            expect(done==N && eos,"decoder count="+done+" eos="+eos);
            dec.stop();
        } finally {dec.release();}
        expect(worst<=12,"YUV error="+worst);
        return "YUV420 size=320x240 encoder="+encoder+" decoder="+decoder+" encoded="+N+" decoded="+done+
               " exact_ts="+done+" samples="+(done*12)+" maxerr="+worst;
    }
}
