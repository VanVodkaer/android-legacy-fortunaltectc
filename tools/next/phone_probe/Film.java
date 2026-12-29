package org.ctclab.interfacecheck;
import android.content.Context;
import android.content.res.AssetFileDescriptor;
import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;
import android.os.SystemClock;
import java.nio.ByteBuffer;
import java.util.Arrays;
import java.util.ArrayList;
import static org.ctclab.interfacecheck.Frames.require;

/** 240-frame High@L3.1 AVC, B frames, motion, alternating colour reference.
 * Data comes only from the synthetic asset in this signed APK. */
final class Film {
    private static long clock(){return SystemClock.elapsedRealtimeNanos();}
    static String run(Context ctx,boolean soft,boolean pace) throws Exception{
        final int N=240;
        MediaExtractor reader=new MediaExtractor();
        MediaFormat format;
        ArrayList<Frames.Unit> data=new ArrayList<>();
        try(AssetFileDescriptor file=ctx.getAssets().openFd("film.mp4")){
            reader.setDataSource(file.getFileDescriptor(),file.getStartOffset(),file.getLength());
            require(reader.getTrackCount()==1);
            reader.selectTrack(0);format=reader.getTrackFormat(0);
            require("video/avc".equals(format.getString("mime")) && format.getInteger("width")==1280 &&
                    format.getInteger("height")==720);
            ByteBuffer buf=ByteBuffer.allocateDirect(1024*1024);
            for(int n=0;n<=N;n++){
                buf.clear();int size=reader.readSampleData(buf,0);
                if(size<0)break;
                require(size>0 && size<=buf.capacity());
                byte[] a=new byte[size];buf.position(0);buf.get(a);
                data.add(new Frames.Unit(a,reader.getSampleTime()));
                if(!reader.advance())break;
            }
            require(data.size()==N);
        }finally{reader.release();}
        format.removeKey(MediaFormat.KEY_MAX_INPUT_SIZE);
        int[] work=new int[N],late=new int[N];
        try(Screen sc=new Screen(1280,720)){
            long started=clock(),appStart=android.os.Process.getElapsedCpuTime();
            MediaCodec d=soft?MediaCodec.createByCodecName("OMX.google.h264.decoder"):MediaCodec.createDecoderByType("video/avc");
            try{
                d.configure(format,sc.output,null,0);d.start();
                String codec=d.getName();
                long active=clock(),base=0,finish=0;
                int n=0,count=0,miss=0,pt=0;
                boolean sent=false,end=false;
                MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
                while(!end && clock()-active<27000000000L){
                    if(!sent){
                        int slot=d.dequeueInputBuffer(0);
                        if(slot>=0){
                            if(n==N){d.queueInputBuffer(slot,0,0,8000000,MediaCodec.BUFFER_FLAG_END_OF_STREAM);sent=true;}
                            else{
                                Frames.Unit unit=data.get(n++);
                                ByteBuffer input=d.getInputBuffer(slot);
                                require(input!=null&&input.capacity()>=unit.payload.length);
                                input.clear();input.put(unit.payload);
                                d.queueInputBuffer(slot,0,unit.payload.length,unit.time,0);
                            }
                        }
                    }
                    int out=d.dequeueOutputBuffer(info,sent?6000:1500);
                    if(out<0)continue;
                    end=(info.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0;
                    if(info.size<=0){d.releaseOutputBuffer(out,false);continue;}
                    require(count<N);
                    if(count==0)base=clock();
                    long expectedUs=count*1000000L/30;
                    if(Math.abs(info.presentationTimeUs-expectedUs)<=2)pt++;
                    long due=base+expectedUs*1000;
                    if(pace){
                        long left=due-clock();
                        if(left>1000000L)SystemClock.sleep(left/1000000L);
                    }
                    long dispatch=clock();
                    d.releaseOutputBuffer(out,info.presentationTimeUs*1000L);
                    sc.consume(count,info.presentationTimeUs);
                    finish=clock();
                    work[count]=(int)((finish-dispatch)/1000L);
                    if(pace){
                        late[count]=(int)Math.max(0,(finish-due)/1000L);
                        if(late[count]>33333)miss++;
                    }
                    count++;
                }
                long endTime=clock();
                d.stop();
                long appCpu=android.os.Process.getElapsedCpuTime()-appStart;
                require(end && count==N);
                Arrays.sort(work);Arrays.sort(late);
                return "PLAY decoder="+codec+" paced="+pace+" frames="+count+" marks="+sc.marks+
                    " pts="+pt+" exact="+sc.timestamps+" distinct="+sc.distinct+
                    " init_ms="+((active-started)/1000000L)+" first_ms="+((base-active)/1000000L)+
                    " active_ms="+((endTime-active)/1000000L)+" play_ms="+((finish-base)/1000000L)+
                    " late_p95_us="+late[227]+" late_max_us="+late[239]+" late_33ms="+miss+
                    " rgb_p95_us="+work[227]+" process_cpu_ms="+appCpu;
            }finally{d.release();}
        }
    }
}
