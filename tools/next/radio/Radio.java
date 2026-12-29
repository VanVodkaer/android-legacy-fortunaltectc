// SPDX-License-Identifier: Apache-2.0
package org.ctclab.discovery;

import android.Manifest;
import android.app.Activity;
import android.bluetooth.*;
import android.bluetooth.le.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.location.LocationManager;
import android.os.*;
import android.util.Log;
import android.view.*;
import android.widget.TextView;
import java.util.HashSet;

/** One foreground inquiry followed by a bounded BLE scan. No connection or pairing.
 *  Only aggregate counters leave memory. Never log names, addresses or scan records. */
public final class Radio extends Activity {
    private final Handler h=new Handler(Looper.getMainLooper());
    private final HashSet<BluetoothDevice> seen=new HashSet<>(), named=new HashSet<>(),
        audio=new HashSet<>(), br=new HashSet<>(), le=new HashSet<>(), leNames=new HashSet<>();
    private BluetoothAdapter bt;
    private BluetoothLeScanner scanner;
    private boolean listening, own, started, scanning, second, done;
    private int inquiryResults, advertisements, error;
    private TextView info;
    private void show(String text){
        info.setText("蓝牙扫描自检\n\n"+text+"\n\n仅统计数量，不保存名称、地址或位置。\n不会配对或连接。\n\n返回即可停止。");
    }
    private static void log(String msg) {Log.i("CTCRadio",msg);}
    private final BroadcastReceiver rx=new BroadcastReceiver(){
        @Override public void onReceive(Context c,Intent i){
            if(!own||done||second)return;
            String a=i.getAction();
            if(BluetoothAdapter.ACTION_DISCOVERY_STARTED.equals(a)){started=true;return;}
            if(BluetoothAdapter.ACTION_DISCOVERY_FINISHED.equals(a)){
                own=false;
                endInquiry(true);
                return;
            }
            if(!BluetoothDevice.ACTION_FOUND.equals(a))return;
            BluetoothDevice dev=i.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE);
            if(dev==null)return;
            inquiryResults++;
            seen.add(dev);
            String name=i.getStringExtra(BluetoothDevice.EXTRA_NAME);
            if(name==null||name.trim().isEmpty())name=dev.getName();
            if(name!=null&&!name.trim().isEmpty())named.add(dev);
            int type=dev.getType();
            if(type==BluetoothDevice.DEVICE_TYPE_CLASSIC||type==BluetoothDevice.DEVICE_TYPE_DUAL)br.add(dev);
            BluetoothClass cls=i.getParcelableExtra(BluetoothDevice.EXTRA_CLASS);
            if(cls!=null&&cls.getMajorDeviceClass()==BluetoothClass.Device.Major.AUDIO_VIDEO)audio.add(dev);
        }
    };
    private final ScanCallback cb=new ScanCallback(){
        @Override public void onScanResult(int t,ScanResult r) {
            if(done||!scanning||r==null||r.getDevice()==null)return;
            advertisements++;le.add(r.getDevice());
            ScanRecord rec=r.getScanRecord();
            if(rec!=null&&rec.getDeviceName()!=null&&!rec.getDeviceName().trim().isEmpty())leNames.add(r.getDevice());
        }
        @Override public void onScanFailed(int code){if(!done){error=code;finishOnce("ble_error");}}
    };
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON|WindowManager.LayoutParams.FLAG_SECURE);
        info=new TextView(this);info.setTextSize(18f);info.setGravity(Gravity.CENTER);info.setPadding(16,20,16,20);
        setContentView(info);show("正在检查蓝牙状态");
        log("begin");
        h.postDelayed(new Runnable(){public void run(){begin();}},600);
    }
    private void begin(){
        if(done)return;
        if(Build.VERSION.SDK_INT!=30||!Build.MODEL.equals("SM-G5309W")){finishOnce("unsupported");return;}
        if(checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)!=PackageManager.PERMISSION_GRANTED ||
           !getSystemService(LocationManager.class).isLocationEnabled()){finishOnce("permission");return;}
        bt=BluetoothAdapter.getDefaultAdapter();
        if(bt==null||!bt.isEnabled()||bt.isDiscovering() ||
           bt.getProfileConnectionState(BluetoothProfile.A2DP)!=BluetoothProfile.STATE_DISCONNECTED ||
           bt.getProfileConnectionState(BluetoothProfile.HEADSET)!=BluetoothProfile.STATE_DISCONNECTED) {
            finishOnce("busy");return;
        }
        IntentFilter f=new IntentFilter(BluetoothAdapter.ACTION_DISCOVERY_STARTED);
        f.addAction(BluetoothAdapter.ACTION_DISCOVERY_FINISHED);f.addAction(BluetoothDevice.ACTION_FOUND);
        registerReceiver(rx,f);listening=true;
        show("第 1 项，共 2 项\n正在搜索附近蓝牙设备");
        own=bt.startDiscovery();
        if(!own){finishOnce("inquiry_failed");return;}
        h.postDelayed(new Runnable(){public void run(){endInquiry(false);}},21000);
    }
    private void endInquiry(boolean ended){
        if(done||second)return;
        second=true;
        log("inquiry started="+started+" ended="+ended+" reports="+inquiryResults+" devices="+seen.size()+
            " named="+named.size()+" classic_or_dual="+br.size()+" audio_video="+audio.size());
        if(!ended){finishOnce("inquiry_timeout");return;}
        h.postDelayed(new Runnable(){public void run(){startLowEnergy();}},850);
    }
    private void startLowEnergy(){
        if(done)return;
        scanner=bt.getBluetoothLeScanner();
        if(scanner==null||!bt.isEnabled()||bt.isDiscovering()){finishOnce("ble_busy");return;}
        show("第 2 项，共 2 项\n正在接收低功耗蓝牙广播");
        scanning=true;
        scanner.startScan(null,new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(),cb);
        h.postDelayed(new Runnable(){public void run(){finishOnce("done");}},10500);
    }
    private void finishOnce(String status){
        if(done)return;
        done=true;h.removeCallbacksAndMessages(null);
        if(listening){unregisterReceiver(rx);listening=false;}
        if(own&&bt.isDiscovering())bt.cancelDiscovery();
        if(scanning)scanner.stopScan(cb);
        log("ble reports="+advertisements+" devices="+le.size()+" named="+leNames.size()+" error="+error);
        log("end status="+status);
        seen.clear();named.clear();br.clear();audio.clear();le.clear();leNames.clear();finish();
    }
    @Override public void onPause(){if(!done)finishOnce("interrupted");super.onPause();}
}
