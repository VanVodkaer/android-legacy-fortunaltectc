"""用本地 Android 12L 源码树的 SDK 构建两个普通应用，不请求系统权限。"""
from pathlib import Path
import hashlib,json,os,re,secrets,shutil,subprocess as sp,sys,tempfile,zipfile
here=Path(__file__).resolve().parent
lab=Path(os.environ['LAB']).resolve()
root=lab/'los19'
host=lab/'mobile64'
jdk=root/'prebuilts/jdk/jdk11/linux-x86/bin'
sdk=root/'prebuilts/sdk'
tools=sdk/'tools/linux'
jar=sdk/'32/public/android.jar'
clang=root/'prebuilts/clang/host/linux-x86/clang-r416183b1/bin/clang'
aapt=root/'out/host/linux-x86/bin/aapt2'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def build(tag,abi,appliance=None):
    assert re.fullmatch('w[0-9]+',tag) and abi in ('arm64','arm','armv7')
    native=abi!='arm'
    direct=abi=='armv7'
    dest=host/tag/abi
    dest.mkdir(exist_ok=False,parents=True)
    package='org.ctclab.bits'+('' if native else '.lab')
    title='位尺 64' if native else '位尺 64 · 模拟版'
    name='Weichi64.apk' if native else 'WeichiLab32.apk'
    if direct:package,title,name='org.ctclab.bits.armv7','位尺 · 本机版','WeichiARMv7.apk'
    with tempfile.TemporaryDirectory(dir=host) as td:
        t=Path(td)
        env=dict(os.environ,CTC_DEV_KEY=secrets.token_urlsafe(24),LANG='C.UTF-8')
        def call(*args):
            proc=sp.run(args,cwd=t,stdout=sp.PIPE,stderr=sp.STDOUT,env=env)
            output=proc.stdout.decode(errors='replace')
            if proc.returncode:raise RuntimeError((str(args[0]),proc.returncode,output[-1700:]))
            return output
        files=[]
        if native:
            inc=root/'bionic/libc'
            target=['--target=armv7a-linux-androideabi26','-mfloat-abi=softfp','-mfpu=neon','-mthumb'] if direct else ['--target=aarch64-linux-android26']
            call(clang,*target,'-O2','-nostdlib','-fuse-ld=lld','-shared','-fPIC',
                '-Werror','-Wall','-Wextra','-isystem',root/'libnativehelper/include_jni',
                '-isystem',inc/'include','-isystem',inc/'kernel/uapi','-isystem',inc/'kernel/uapi'/('asm-arm' if direct else 'asm-arm64'),
                '-isystem',inc/'kernel/android/uapi',
                '-Wl,-soname,libweichi.so,--no-undefined,-z,relro,-z,now,-z,noexecstack,--strip-all',
                here/abi/'metric.c','-o','metric.so')
            files.append(('lib/'+('armeabi-v7a' if direct else 'arm64-v8a')+'/libweichi.so',t/'metric.so',8))
            dyn=call('readelf','-d','metric.so')
            assert 'NEEDED' not in dyn
        else:
            assert appliance and re.fullmatch('ui[0-9]+',appliance)
            folder=host/appliance
            index=json.loads((folder/'index.json').read_bytes())
            assert index['app'] and index['art'] and index['tag']==appliance
            for n,h in index['inputs'].items():assert sha(folder/n)==h,n
            emu=folder/'qemu-a53-armv7'
            guest=folder/'guest.erofs'
            kernel=folder/'Image'
            assert sha(emu)=='0513e1f2daa4fa48ae4c702ca824ec229307aa2fa3e94b2d05b18232b6c21303'
            files.extend([('lib/armeabi-v7a/libctcvirt.so',emu,8),('assets/guest.erofs',guest,0),('assets/Image',kernel,8)])
            (t/'Parts.java').write_text('package org.ctclab.bits;\nfinal class Parts {\n'+
                'static final String IMAGE="'+sha(kernel)+'",BOOT="'+sha(emu)+'",DISK="'+sha(guest)+'";\n'+
                'static final long KSIZE='+str(kernel.stat().st_size)+'L,DSIZE='+str(guest.stat().st_size)+'L;\n}\n')
        elf=files[0][1].read_bytes()
        assert elf[:4]==b'\x7fELF' and elf[4]==(2 if abi=='arm64' else 1) and int.from_bytes(elf[18:20],'little')==(183 if abi=='arm64' else 40)
        (t/'AndroidManifest.xml').write_text('''<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="'''+package+'''" android:versionCode="1" android:versionName="1.0">
  <uses-sdk android:minSdkVersion="26" android:targetSdkVersion="32"/>
  <application android:label="'''+title+'''" android:icon="@drawable/mark" android:allowBackup="false"
     android:extractNativeLibs="true" android:usesCleartextTraffic="false"
     android:theme="@android:style/Theme.Material.Light.NoActionBar">
   <activity android:name="org.ctclab.bits.Main" android:exported="true"
      android:screenOrientation="portrait" android:windowSoftInputMode="adjustResize|stateAlwaysHidden">
    <intent-filter>
     <action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/>
    </intent-filter>
   </activity>
  </application>
</manifest>\n''')
        (t/'classes').mkdir()
        shared=sorted((here/'shared').glob('*.java'))
        if direct:
            s=(here/'arm64/Engine.java').read_text().split('    private static void send(')[0]+'}\n'
            s=s.replace('Runtime shared by the arm64 APK activity and its private offline console.', 'ARMv7 build of the unsigned integer calculator.')
            s=s.replace('if(embedded) System.load("/system/lib64/libweichi.so");','if(embedded) throw new IllegalArgumentException();')
            s=s.replace('width()!=64 || !"aarch64".equals(System.getProperty("os.arch"))','width()!=32 || android.os.Process.is64Bit()').replace('ARM64 self-test','ARMv7 self-test')
            assert 'lib64' not in s and 'width()!=32' in s and 'aarch64' not in s
            (t/'Engine.java').write_text(s)
            s=(here/'shared/Main.java').read_text().replace('在 64 位 Android 上直接运行 ARM64 计算库。','直接用 32 位处理器指令计算 64 位整数。')
            s=s.replace('原生 ARM64','本机 ARMv7').replace('仅支持 ARM64 设备','需要 ARMv7 应用支持')
            (t/'Main.java').write_text(s)
            shared.remove(here/'shared/Main.java')
        call(jdk/'javac','-encoding','UTF-8','-g:none','--release','8','-classpath',jar,
            '-d','classes',*shared,*sorted((here/abi).glob('*.java')),*sorted(t.glob('*.java')))
        call(jdk/'java','-cp',root/'prebuilts/r8/r8.jar','com.android.tools.r8.D8','--release','--lib',jar,'--min-api','26',
             *sorted((t/'classes').rglob('*.class')))
        call(aapt,'compile','--dir',here/'res','-o','res.zip')
        call(aapt,'link','-I',jar,'--manifest','AndroidManifest.xml','-o','base.apk','res.zip')
        files.append(('classes.dex',t/'classes.dex',8))
        with zipfile.ZipFile(t/'base.apk','a') as z:
            for n,path,method in files:z.writestr(zipfile.ZipInfo(n,(2026,1,1,0,0,0)),path.read_bytes(),method)
        call(tools/'bin/zipalign','-f','4','base.apk','aligned.apk')
        sign=(jdk/'java','-jar',tools/'lib/apksigner.jar')
        key=host/'local-signing'
        key.mkdir(mode=0o700,exist_ok=True)
        ks=key/'app.p12'
        pw=key/'app.txt'
        if not ks.exists() and not pw.exists():
            pw.write_text(env['CTC_DEV_KEY']+'\n')
            pw.chmod(0o600)
            call(jdk/'keytool','-genkeypair','-alias','local','-dname','CN=Weichi offline test','-keystore',ks,
                 '-storepass:env','CTC_DEV_KEY','-validity','3650','-keyalg','RSA','-keysize','2048','-noprompt')
            ks.chmod(0o600)
        dst=dest/name
        call(*sign,'sign','--ks',ks,'--ks-pass','file:'+str(pw),'--ks-key-alias','local',
            '--v4-signing-enabled','false','--out',dst,'aligned.apk')
        verification=call(*sign,'verify','--verbose','--print-certs',dst)
        assert 'Verified using v2 scheme (APK Signature Scheme v2): true' in verification
        perms=call(aapt,'dump','permissions',dst)
        assert 'uses-permission' not in perms
        out=call(aapt,'dump','badging',dst)
        assert package in out and 'org.ctclab.bits.Main' in out and ("'arm64-v8a'" if abi=='arm64' else "'armeabi-v7a'") in out
        with zipfile.ZipFile(dst) as z:
            for n,p,method in files:
                assert z.read(n)==p.read_bytes() and z.getinfo(n).compress_type==method
        meta={'package':package,'release':'1.0','tag':tag,'apk':name,'abi':abi,'bytes':dst.stat().st_size,
            'sha256':sha(dst),'permissions':[],'contents':{n:sha(path) for n,path,_ in files},
            'signer_sha256':re.search(r'certificate SHA-256 digest: ([0-9a-f]+)',verification).group(1)}
        (dest/'app.json').write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')
        (dest/'AndroidManifest.xml').write_bytes((t/'AndroidManifest.xml').read_bytes())
        print(name,meta['bytes'],meta['sha256'])
if __name__=='__main__':build(*sys.argv[1:])
