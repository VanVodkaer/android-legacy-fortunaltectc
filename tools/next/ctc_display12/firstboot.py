# SPDX-License-Identifier: Apache-2.0
"""Read first-boot platform failures on the disposable image. Only numeric
matches against locally installed Android sources and fixed categories are kept.
No exception messages, client data, images, or raw log text leave RAM.
"""
from pathlib import Path
import sys,re,gzip,io
T=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(T/'ctc_trial12'))
import inspect_session as base
ROOT=Path.home()/'g5309w/lab/los19'
PLATFORM=('packages/apps/Trebuchet','packages/apps/SetupWizard','frameworks/base/core/java/android/app','frameworks/base/core/java/android/content','frameworks/base/core/java/android/view','frameworks/base/core/java/android/graphics','frameworks/base/core/java/android/os','frameworks/base/graphics/java/android/graphics','frameworks/base/libs/WindowManager/Shell/src','frameworks/base/packages/SystemUI/shared/src')
def files():
    return sorted(set(p.name for r in PLATFORM for p in (ROOT/r).rglob('*') if p.suffix in ('.java','.kt') and p.is_file()))
types=('RuntimeException','NullPointerException','IllegalArgumentException','SecurityException','ClassNotFoundException','NoClassDefFoundError','ClassCastException','NoSuchMethodError','NoSuchFieldError','ExceptionInInitializerError','InflateException','Resources$NotFoundException','SQLiteException','UnsatisfiedLinkError','OutOfMemoryError','RemoteException','IllegalStateException','ArrayIndexOutOfBoundsException','StackOverflowError','VerifyError','AbstractMethodError','BadParcelableException','IllegalAccessError','IllegalAccessException','FileNotFoundException','DeadObjectException','UnsupportedOperationException','ActivityNotFoundException','ConcurrentModificationException','IndexOutOfBoundsException','TimeoutException','NumberFormatException','ArrayStoreException','TransactionTooLargeException','WindowManager$BadTokenException','IncompatibleClassChangeError','InstantiationException','RejectedExecutionException')
signals=('com.android.launcher3','com.android.phone','system_server','android.hardware.radio','com.android.systemui','Launcher3QuickStepGo','QuickstepLauncher','android.intent.category.HOME','Unable to start activity','Unable to instantiate activity','Unable to inflate','could not inflate','Attempt to invoke','Attempt to read','Problem starting','lock task','android.permission.','Permission Denial','android.os.ServiceManager','layout/','Could not initialize','Missing','not found','android.database','android.widget','com.android.quickstep','DeviceProfile','InvariantDeviceProfile','LauncherAppState','RecentsView','Taskbar','Hotseat','LauncherProvider','IconProvider','AppSharing','ViewRootImpl','Bitmap','HardwareRenderer','low_ram','AppWidget','RecentsActivity','QuickstepModelDelegate','Unable to bind','Overview','Resources','layout_width','Could not find','android.hardware.wifi','android.hardware.health','WifiService','WifiNative','BatteryService','avc: denied','WCNSS','com.android.settings','ClassLoader','SystemUiProxy','monochrome','Gesture','wallpaper','is not allowed','Search','No implementation found','Unable to open','invalid','not supported','does not exist','android.view','DeadSystemException','androidx.','newInstance','already','requires','Failed to','cannot','ClassCast','TextView','Application onCreate','Launcher.onCreate','onStart','LauncherApps','Bad notification','is not a','Inflation','ActivityThread','Unexpected','update','grid','overlay','window','config','onCreate','launcher3.go','setupwizard','prepare','memory','storage','read-only','wifi','netd','power_supply','recents','channel','resolution','secondaryDisplay','SIGSEGV','traces','splash','Toast','Thermal','alarm','Bluetooth','SystemUI','UserManager','getSystemService','notification','android.software','Exception while inflating','Resource ID','not a child','null object reference','TaskOverlayFactoryGo','Widget','Shortcut','ActivityManager','ViewGroup','InputMethod','system_app','setContentView','unable to parse','aapt','measure','rank','searchbar','visibility','load','xposed','dex','resources.arsc','adaptive','ObjectAnimator','AppInfo','recycler','stack','Surface','bind','PREDICTION','resize','length=','unknown','interface','Drawable','PNG','XML')
tags=('system_app_crash','system_server_crash','system_app_anr','system_server_wtf','SYSTEM_TOMBSTONE')
def examine(im):
    names=files()
    known={n:i for i,n in enumerate(names)}
    fs=base.Ext4(im)
    rows=[]
    root='/system/dropbox'
    for n,v in sorted(fs.ls(root).items())[:120]:
        if not re.fullmatch(r'[a-zA-Z_]+@[0-9]{1,20}\.(?:txt|dat)(?:\.gz)?',n) or n.split('@')[0] not in tags:continue
        if not v[0].startswith('10') or int(v[3])>4*1024**2:continue
        b=fs.read(root+'/'+n)
        if b.startswith(b'\x1f\x8b'):
            try:
                with gzip.GzipFile(fileobj=io.BytesIO(b)) as g:b=g.read(3*1024**2)
            except (OSError,EOFError):continue
        s=b.decode('utf8','ignore')
        stack=s.split('\n\n',1)[-1][:24576]
        e=[j for j,f in enumerate(types) if f in stack]
        hits=[j for j,f in enumerate(signals) if f.lower() in s[:32768].lower()]
        traces=[]
        for a,b in re.findall(r'(?m)^\s*at [\w.$<>]+\(([A-Za-z_0-9$]+\.(?:java|kt)):(\d{1,6})\)',stack)[:54]:
            if a in known:traces.append([known[a],int(b)])
        lines=[int(j) for j in re.findall(r'(?:line #|line:|line )(\d{1,4})',stack)][:8]
        rows.append([tags.index(n.split('@')[0]),e,hits,traces,lines])
    return dict(failures=rows,source_count=len(names))
if __name__=='__main__':
    base.examine=examine
    base.run()
