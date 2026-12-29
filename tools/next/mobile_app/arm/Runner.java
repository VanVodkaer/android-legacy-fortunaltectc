package org.ctclab.bits;

import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.res.AssetFileDescriptor;
import android.os.BatteryManager;
import android.os.Build;
import android.os.SystemClock;
import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.IOException;
import java.io.OutputStream;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.concurrent.TimeUnit;

/** 只读 APK 中一段 EROFS 数据。计算进程没有外部存储、网络、系统分区或交互命令。 */
final class Runner {
    static final boolean SIMULATED=true;
    private final Main page;
    private final long born=SystemClock.elapsedRealtime();
    private volatile long last=born;
    private volatile boolean end,ready;
    private volatile Process process;
    private final Object writeLock=new Object();
    private volatile int ticket;
    private static final int MiB=1024*1024;
    Runner(Main owner){page=owner;}
    private void note(String s){page.runOnUiThread(()->page.update(this,s));}
    private void stop(String reason){page.runOnUiThread(()->page.ended(this,reason));}
    private static void check(boolean good) throws IOException{if(!good)throw new IOException("verification");}
    private static void trace(String message){android.util.Log.i("WeichiLab",message);}
    private String resources(boolean start){
        Intent i=page.registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if(i!=null){
            int level=i.getIntExtra(BatteryManager.EXTRA_LEVEL,-1);
            int temp=i.getIntExtra(BatteryManager.EXTRA_TEMPERATURE,-1);
            if(level>=0 && level<(start?18:10))return "电量较低，请充电后重试";
            if(temp>=(start?380:395))return "电池温度较高，稍后再试";
        }
        ActivityManager.MemoryInfo info=new ActivityManager.MemoryInfo();
        ((ActivityManager)page.getSystemService(Context.ACTIVITY_SERVICE)).getMemoryInfo(info);
        if(info.lowMemory || info.availMem < (start?183L:64L)*MiB)return "手机内存不足，请关闭其他应用";
        return null;
    }
    private void verify(InputStream in,OutputStream out,long size,String digest) throws Exception{
        MessageDigest hash=MessageDigest.getInstance("SHA-256");
        int got;long used=0;
        byte[] buf=new byte[65536];
        while((got=in.read(buf))!=-1){
            if(end)throw new InterruptedException();
            used+=got;check(used<=size);hash.update(buf,0,got);
            if(out!=null)out.write(buf,0,got);
        }
        StringBuilder text=new StringBuilder();
        for(byte n:hash.digest()){text.append(Character.forDigit((n&255)>>4,16));text.append(Character.forDigit(n&15,16));}
        check(used==size && digest.equals(text.toString()));
    }
    void start(){
        new Thread(this::boot,"weichi-start").start();
    }
    private void guard(){
        try{
            while(!end){
                Thread.sleep(1800);
                if(end)break;
                long now=SystemClock.elapsedRealtime();
                String limit=resources(false);
                if(limit==null && !ready && now-born>235000L)limit="启动超时，已停止模拟";
                if(limit==null && ready && now-last>180000L)limit="已空闲 3 分钟，模拟已停止";
                if(limit==null && now-born>900000L)limit="本次体验已满 15 分钟，模拟已停止";
                if(limit!=null){stop(limit);return;}
            }
        }catch(Exception e){if(!end)stop("资源检查失败，已停止模拟");}
    }
    private void boot(){
        int checkpoint=1;
        File f=null;
        Process local=null;
        try{
            android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_BACKGROUND);
            String limit=resources(true);
            if(limit!=null){stop(limit);return;}
            if(!Arrays.asList(Build.SUPPORTED_32_BIT_ABIS).contains("armeabi-v7a") || android.os.Process.is64Bit()){
                stop("此版本仅供 32 位 ARM 手机测试");return;
            }
            File cache=page.getCacheDir();
            if(cache.getUsableSpace()<20L*MiB){stop("请先留出约 20 MB 可用空间");return;}
            if(end)return;
            new Thread(this::guard,"weichi-check").start();
            checkpoint=2;
            File executable=new File(page.getApplicationInfo().nativeLibraryDir,"libctcvirt.so");
            check(executable.canExecute());
            try(InputStream src=new FileInputStream(executable)){
                verify(src,null,executable.length(),Parts.BOOT);
            }
            checkpoint=3;
            long offset;
            try(AssetFileDescriptor desc=page.getAssets().openFd("guest.erofs");InputStream src=desc.createInputStream()){
                check(desc.getLength()==Parts.DSIZE);
                offset=desc.getStartOffset();check(offset>0);
                verify(src,null,Parts.DSIZE,Parts.DISK);
            }
            File apk=new File(page.getApplicationInfo().sourceDir);
            check(apk.isFile() && apk.length()>=offset+Parts.DSIZE && apk.getPath().indexOf(',')<0);
            checkpoint=4;
            f=File.createTempFile("kernel-",".img",cache);
            try(InputStream in=page.getAssets().open("Image");FileOutputStream out=new FileOutputStream(f)){
                verify(in,out,Parts.KSIZE,Parts.IMAGE);
            }
            check(f.setReadOnly());
            if(end)return;
            checkpoint=5;
            note("启动模拟内核");
            ProcessBuilder pb=new ProcessBuilder(executable.getPath(),
                    "-nodefaults","-no-user-config","-display","none","-monitor","none","-serial","stdio","-nic","none","-no-reboot",
                    "-machine","virt,gic-version=2,highmem=off","-cpu","cortex-a53","-accel","tcg,thread=single,tb-size=12",
                    "-smp","1","-m","96M","-kernel",f.getPath(),
                    "-blockdev","driver=file,filename="+apk.getPath()+",node-name=asset,read-only=on",
                    "-blockdev","driver=raw,file=asset,node-name=osdisk,read-only=on,offset="+offset+",size="+Parts.DSIZE,
                    "-device","virtio-blk-device,drive=osdisk","-append",
                    "console=ttyAMA0,115200 root=/dev/vda rootfstype=erofs ro rootwait=12 init=/init loglevel=4 panic=1");
            pb.directory(cache);pb.redirectErrorStream(true);
            pb.environment().clear();pb.environment().put("LANG","C");pb.environment().put("TMPDIR",cache.getPath());
            pb.environment().put("HOME",cache.getPath());
            local=pb.start();process=local;
            if(end)return;
            checkpoint=6;
            trace("EMU_STARTED");
            boolean kernel=false,art=false;
            try(BufferedReader in=new BufferedReader(new InputStreamReader(local.getInputStream(),"US-ASCII"),2048)){
                String text;
                while(!end && (text=in.readLine())!=null){
                    if(text.startsWith("CTC_KERNEL arch=aarch64 ") && text.contains(" word=64 ") && text.endsWith("binder=8 ashmem=1")){
                        kernel=true;trace("KERNEL_AARCH64");
                        if(f.delete())f=null;
                    }else if(text.equals("WEICHI START_ART") && kernel){
                        art=true;checkpoint=7;note("载入 Android 12L");
                    }else if(text.equals("WEICHI READY os=aarch64 vm=Dalvik jni=64") && art && !ready){
                        ready=true;last=SystemClock.elapsedRealtime();checkpoint=8;
                        trace("READY_AARCH64_ART_JNI64 ms="+(last-born));
                        page.runOnUiThread(()->page.running(this,"模拟 Android 12L  ·  ARM64  ·  JNI 64 位"));
                    }else if(ready && text.length()<100 && (text.startsWith("WEICHI OK ")||text.startsWith("WEICHI ERR "))){
                        String response=text.substring(7);last=SystemClock.elapsedRealtime();
                        page.runOnUiThread(()->page.answer(this,response));
                    }else if(!ready && text.startsWith("qemu-")){
                        trace("EMU_ERROR "+(text.contains("Permission denied")?"permission":text.contains("memory")?"memory":text.contains("blockdev")?"blockdev":"startup"));
                    }
                }
            }
            if(!end){
                int code=local.waitFor(1,TimeUnit.SECONDS)?local.exitValue():-1;
                trace("EXIT stage="+checkpoint+" code="+code);
                stop("模拟进程已结束（"+checkpoint+" / "+code+"）");
            }
        }catch(Exception e){
            if(!end){trace("ERROR stage="+checkpoint+" type="+e.getClass().getSimpleName());stop("无法启动，请检查安装包（"+checkpoint+"）");}
        }finally{
            if(local!=null && local.isAlive())local.destroyForcibly();
            if(f!=null && f.isFile())f.delete();
        }
    }
    void send(String command){
        if(!ready||end||!command.matches("[0-9]{1,8} [DH] [0-9A-F]{1,20}"))return;
        last=SystemClock.elapsedRealtime();
        int id=++ticket;
        new Thread(()->{
            synchronized(writeLock){
                if(id!=ticket||end)return;
                try{
                    OutputStream wire=process.getOutputStream();
                    wire.write((command+"\n").getBytes("US-ASCII"));wire.flush();
                }catch(IOException e){if(!end)stop("模拟器连接中断，已停止");}
            }
        },"weichi-number").start();
    }
    void close(){
        end=true;
        Process p=process;
        if(p==null)return;
        new Thread(()->{
            try{
                if(p.isAlive()&&ready){
                    synchronized(writeLock){
                        OutputStream wire=p.getOutputStream();
                        wire.write("QUIT\n".getBytes("US-ASCII"));wire.flush();
                    }
                    if(p.waitFor(2500,TimeUnit.MILLISECONDS))return;
                }
            }catch(Exception ignored){}
            finally{
                if(p.isAlive())p.destroyForcibly();
                trace("CLOSED");
            }
        },"weichi-stop").start();
    }
}
