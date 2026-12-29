package org.ctclab.interfacecheck;

import android.media.MediaCodec;
import android.media.MediaCodecInfo;
import android.media.MediaFormat;
import android.opengl.EGL14;
import android.opengl.EGLExt;
import android.opengl.EGLConfig;
import android.opengl.EGLContext;
import android.opengl.EGLDisplay;
import android.opengl.EGLSurface;
import android.opengl.GLES20;
import android.os.SystemClock;
import android.view.Surface;
import java.nio.ByteBuffer;
import java.util.ArrayList;

/** Only synthetic frames and all-zero PCM. No file input, speaker, microphone or camera. */
final class Frames {
    private static final int EOS=MediaCodec.BUFFER_FLAG_END_OF_STREAM;
    static void require(boolean b){if(!b)throw new IllegalStateException("media test at "+new Throwable().getStackTrace()[1]);}
    static class EGL implements AutoCloseable {
        EGLDisplay display;
        EGLContext context;
        EGLSurface surface;
        EGL(Surface sink) {
            display=EGL14.eglGetDisplay(EGL14.EGL_DEFAULT_DISPLAY);
            require(display!=EGL14.EGL_NO_DISPLAY);
            int[] v=new int[2];
            require(EGL14.eglInitialize(display,v,0,v,1));
            int[] spec={EGL14.EGL_RENDERABLE_TYPE,EGL14.EGL_OPENGL_ES2_BIT,
                EGL14.EGL_RED_SIZE,8,EGL14.EGL_GREEN_SIZE,8,EGL14.EGL_BLUE_SIZE,8,
                EGL14.EGL_SURFACE_TYPE,sink==null?EGL14.EGL_PBUFFER_BIT:EGL14.EGL_WINDOW_BIT,
                sink==null?EGL14.EGL_NONE:0x3142,1,EGL14.EGL_NONE};
            EGLConfig[] options=new EGLConfig[1];int[] amount=new int[1];
            require(EGL14.eglChooseConfig(display,spec,0,options,0,1,amount,0)&&amount[0]>0);
            context=EGL14.eglCreateContext(display,options[0],EGL14.EGL_NO_CONTEXT,
                new int[]{EGL14.EGL_CONTEXT_CLIENT_VERSION,2,EGL14.EGL_NONE},0);
            require(context!=EGL14.EGL_NO_CONTEXT);
            if(sink==null)surface=EGL14.eglCreatePbufferSurface(display,options[0],
                new int[]{EGL14.EGL_WIDTH,64,EGL14.EGL_HEIGHT,64,EGL14.EGL_NONE},0);
            else surface=EGL14.eglCreateWindowSurface(display,options[0],sink,new int[]{EGL14.EGL_NONE},0);
            require(surface!=EGL14.EGL_NO_SURFACE);
            require(EGL14.eglMakeCurrent(display,surface,surface,context));
        }
        void draw(int i,int w,int h){
            GLES20.glViewport(0,0,w,h);
            GLES20.glClearColor((i&1)==0?1f:.1f,(i%4)*.22f,(i%3)*.3f,1f);
            GLES20.glClear(GLES20.GL_COLOR_BUFFER_BIT);
            require(GLES20.glGetError()==GLES20.GL_NO_ERROR);
        }
        @Override public void close(){
            EGL14.eglMakeCurrent(display,EGL14.EGL_NO_SURFACE,EGL14.EGL_NO_SURFACE,EGL14.EGL_NO_CONTEXT);
            EGL14.eglDestroySurface(display,surface);EGL14.eglDestroyContext(display,context);
            EGL14.eglReleaseThread();EGL14.eglTerminate(display);
        }
    }
    static String checkGles(){
        try(EGL g=new EGL(null)){
            ByteBuffer buf=ByteBuffer.allocateDirect(4);
            int pass=0;
            for(int n=0;n<8;n++){
                g.draw(n,64,64);buf.clear();
                GLES20.glReadPixels(31,31,1,1,GLES20.GL_RGBA,GLES20.GL_UNSIGNED_BYTE,buf);
                int r=buf.get(0)&255;
                require(GLES20.glGetError()==0 && ((n&1)==0?r>245:r>=20&&r<32));
                pass++;
            }
            return "GL renderer="+GLES20.glGetString(GLES20.GL_RENDERER)+" readbacks="+pass;
        }
    }
    static class Unit {
        final byte[] payload;
        final long time;
        Unit(byte[] b,long t){payload=b;time=t;}
    }
    static class Record {
        MediaFormat format;
        ArrayList<Unit> frames=new ArrayList<>();
        int bytes=0;
        boolean ended;
        void collect(MediaCodec codec,boolean wait) {
            MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
            for(int i=0;i<128;i++){
                int o=codec.dequeueOutputBuffer(info,wait?15000:0);
                if(o==MediaCodec.INFO_TRY_AGAIN_LATER)return;
                if(o==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED){
                    format=codec.getOutputFormat();continue;
                }
                if(o<0)continue;
                try{
                    if(info.size>0 && (info.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)==0){
                        ByteBuffer v=codec.getOutputBuffer(o);
                        require(v!=null&&info.size<2*1024*1024 && bytes+info.size<5*1024*1024);
                        v.position(info.offset);v.limit(info.offset+info.size);
                        byte[] b=new byte[info.size];v.get(b);
                        frames.add(new Unit(b,info.presentationTimeUs));bytes+=info.size;
                    }
                    ended|=(info.flags&EOS)!=0;
                }finally{codec.releaseOutputBuffer(o,false);}
                if(ended)return;
            }
        }
        void drain(MediaCodec e){
            long until=SystemClock.elapsedRealtime()+75000;
            while(!ended&&SystemClock.elapsedRealtime()<until)collect(e,true);
            require(ended&&format!=null&&frames.size()>0);
            for(String k:new String[]{"csd-0","csd-1","csd-2"}){
                if(format.containsKey(k)){
                    ByteBuffer a=format.getByteBuffer(k).duplicate();
                    ByteBuffer b=ByteBuffer.allocateDirect(a.remaining());b.put(a);b.flip();format.setByteBuffer(k,b);
                }
            }
        }
        String decode(boolean video) throws Exception{return decode(video,null);}
        String decode(boolean video,String explicit) throws Exception{
            return decode(video,explicit,null);
        }
        String decode(boolean video,String explicit,Screen screen) throws Exception{
            String mime=format.getString(MediaFormat.KEY_MIME);
            long start=SystemClock.elapsedRealtimeNanos();
            MediaCodec d=explicit==null?MediaCodec.createDecoderByType(mime):MediaCodec.createByCodecName(explicit);
            try{
                if(screen!=null)format.removeKey(MediaFormat.KEY_COLOR_FORMAT);
                else if(video)format.setInteger(MediaFormat.KEY_COLOR_FORMAT,MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible);
                format.removeKey(MediaFormat.KEY_MAX_INPUT_SIZE);
                d.configure(format,screen==null?null:screen.output,null,0);d.start();
                long active=SystemClock.elapsedRealtimeNanos();
                long until=SystemClock.elapsedRealtime()+75000;
                int n=0,done=0,used=0,signals=0;
                boolean sent=false,complete=false;
                MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
                while(SystemClock.elapsedRealtime()<until&&!complete){
                    if(!sent){
                        int slot=d.dequeueInputBuffer(1000);
                        if(slot>=0){
                            if(n==frames.size()){
                                d.queueInputBuffer(slot,0,0,frames.get(n-1).time+33000,EOS);sent=true;
                            }else{
                                Unit unit=frames.get(n++);
                                ByteBuffer input=d.getInputBuffer(slot);
                                require(input!=null&&input.capacity()>=unit.payload.length);
                                input.clear();input.put(unit.payload);
                                d.queueInputBuffer(slot,0,unit.payload.length,unit.time,0);
                            }
                        }
                    }
                    int out=d.dequeueOutputBuffer(info,sent?10000:1000);
                    if(out>=0){
                        try{
                            if(info.size>0){
                                done++;used+=info.size;
                                ByteBuffer frame=screen==null?d.getOutputBuffer(out):null;
                                if(video && frame!=null && frame.limit()>info.offset+32) {
                                    int y=frame.get(info.offset+32)&255;
                                    if(y>15&&y<240)signals++;
                                }
                            }
                            complete=(info.flags&EOS)!=0;
                        }finally{
                            if(screen!=null&&info.size>0){
                                d.releaseOutputBuffer(out,info.presentationTimeUs*1000L);
                                screen.consume(done-1,info.presentationTimeUs);
                            }else d.releaseOutputBuffer(out,false);
                        }
                    }
                }
                long end=SystemClock.elapsedRealtimeNanos();
                String name=d.getName();
                d.stop();
                require(complete && done>0 && used>0 && (!video || done==frames.size()));
                return " decoder="+name+" decoded="+done+" decoded_bytes="+used+" init_us="+((active-start)/1000L)
                    +" decode_us="+((end-active)/1000L)+(screen!=null?" rgb_ok="+screen.matches+
                    " different_ts="+screen.distinct+" exact_ts="+screen.timestamps:(video?" luma_in_range="+signals:""));
            }finally{d.release();}
        }
    }
    static String audio(String mime,String name) throws Exception {return audio(mime,name,null,false);}
    // Tests use only the 48 kHz, mono, all-zero stream created below.
    // The 12L C2 encoder can bundle three pieces of Opus initialization
    // data. Older OMX decoders take three csd buffers instead.
    static String unpackMonoOpus(MediaFormat f,boolean split) {
        require(f.containsKey("csd-0"));
        ByteBuffer b=f.getByteBuffer("csd-0").duplicate().order(java.nio.ByteOrder.LITTLE_ENDIAN);
        int length=b.remaining();
        boolean combined=length>=8&&b.getLong(b.position())==0x5244485355504f41L;
        String tag=" csd_bytes="+length+" bundled="+combined;
        if(!split)return tag;
        if(!combined){
            require(f.containsKey("csd-1")&&f.containsKey("csd-2"));
            return tag+" already_split=true";
        }
        String[] tags={"AOPUSHDR","AOPUSDLY","AOPUSPRL"};
        for(int i=0;i<3;i++){
            require(b.remaining()>=16);
            byte[] key=new byte[8];b.get(key);
            require(tags[i].equals(new String(key,java.nio.charset.StandardCharsets.US_ASCII)));
            long size=b.getLong();
            require(size==(i==0?19:8)&&b.remaining()>=size);
            byte[] value=new byte[(int)size];b.get(value);
            if(i==0)require(new String(value,0,8,java.nio.charset.StandardCharsets.US_ASCII).equals("OpusHead")&&value[9]==1);
            ByteBuffer field=ByteBuffer.allocateDirect(value.length);
            field.put(value);field.flip();f.setByteBuffer("csd-"+i,field);
        }
        require(!b.hasRemaining());
        return tag+" split=true";
    }
    static String audio(String mime,String name,String decoder,boolean split) throws Exception {
        MediaFormat fmt=MediaFormat.createAudioFormat(mime,48000,1);
        fmt.setInteger(MediaFormat.KEY_BIT_RATE,64000);
        if(mime.equals("audio/mp4a-latm"))fmt.setInteger(MediaFormat.KEY_AAC_PROFILE,MediaCodecInfo.CodecProfileLevel.AACObjectLC);
        MediaCodec c=name==null?MediaCodec.createEncoderByType(mime):MediaCodec.createByCodecName(name);
        Record r=new Record();String encoder;
        try{
            encoder=c.getName();
            c.configure(fmt,null,null,MediaCodec.CONFIGURE_FLAG_ENCODE);c.start();
            int n=0;
            final int step=mime.equals("audio/opus")?960:1024;
            byte[] silence=new byte[step*2];
            long until=SystemClock.elapsedRealtime()+7000;
            while(n<=24&&SystemClock.elapsedRealtime()<until){
                int s=c.dequeueInputBuffer(14000);
                if(s>=0){
                    ByteBuffer b=c.getInputBuffer(s);require(b!=null);b.clear();
                    if(n<24)b.put(silence);
                    c.queueInputBuffer(s,0,n<24?silence.length:0,n*step*1000000L/48000,n==24?EOS:0);
                    n++;
                }
                r.collect(c,false);
            }
            r.drain(c);c.stop();
        }finally{c.release();}
        String prefix="AUDIO mime="+mime+" encoder="+encoder+" count="+r.frames.size()+" bytes="+r.bytes;
        if(mime.equals("audio/opus")&&decoder!=null)prefix+=unpackMonoOpus(r.format,split);
        if("encode-only".equals(decoder))return prefix;
        return prefix+r.decode(false,decoder);
    }
    static String video(int w,int h,int count) throws Exception{return video(w,h,count,null);}
    static String video(int w,int h,int count,String decoder) throws Exception{
        return video(w,h,count,decoder,false);
    }
    static String video(int w,int h,int count,String decoder,boolean texture) throws Exception{
        MediaFormat fmt=MediaFormat.createVideoFormat("video/avc",w,h);
        fmt.setInteger(MediaFormat.KEY_BIT_RATE,2000000);
        fmt.setInteger(MediaFormat.KEY_FRAME_RATE,30);
        fmt.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL,1);
        fmt.setInteger(MediaFormat.KEY_COLOR_FORMAT,MediaCodecInfo.CodecCapabilities.COLOR_FormatSurface);
        Record r=new Record();
        MediaCodec e=MediaCodec.createEncoderByType("video/avc");
        Surface sink=null;String encoder;long cost;
        try{
            encoder=e.getName();
            e.configure(fmt,null,null,MediaCodec.CONFIGURE_FLAG_ENCODE);
            sink=e.createInputSurface();
            e.start();
            try(EGL g=new EGL(sink)){
                long before=SystemClock.elapsedRealtime();
                for(int n=0;n<count;n++){
                    require(SystemClock.elapsedRealtime()-before<75000);
                    r.collect(e,false);g.draw(n,w,h);
                    require(EGLExt.eglPresentationTimeANDROID(g.display,g.surface,1000000000L+n*1000000000L/30));
                    require(EGL14.eglSwapBuffers(g.display,g.surface));
                }
                e.signalEndOfInputStream();r.drain(e);
                cost=SystemClock.elapsedRealtime()-before;
            }
            require(r.frames.size()==count);
            e.stop();
        }finally{
            if(sink!=null)sink.release();
            e.release();
        }
        java.util.zip.CRC32 crc=new java.util.zip.CRC32();
        for(Unit u:r.frames)crc.update(u.payload);
        String prefix=(texture?"SURFACE":"VIDEO")+" size="+w+"x"+h+" encoder="+encoder+" count="+r.frames.size()+" bytes="+r.bytes+" crc="+crc.getValue()+" encode_ms="+cost;
        if(texture)try(Screen sc=new Screen(w,h)){return prefix+r.decode(true,decoder,sc);}
        return prefix+r.decode(true,decoder);
    }
}
