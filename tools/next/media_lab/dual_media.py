"""Run the same neutral test APK in both zygotes of the ARM64 R3 virtual device."""
import os,sys,shutil,subprocess as sp,json,hashlib
from pathlib import Path
from raw_ext4 import Ext4
from run_android_lab import sha,check
probe='14d71cfd8252929088f604b0c86aa1c3ebdaa4b3b88bf4bea6bccb620a84248c'
def main(prev,src,dest,apk,gfx=None,diagnostics=None,hidl=None):
    check(os.getuid()!=0 and not dest.exists() and not dest.is_symlink(),'new directory, Linux user')
    check(sha(apk)==probe,'media APK')
    check(sha(prev/'guest.json')=='b80f536c1d2f7bc6de3e974f90c004327dfba6859065bd0f12b9e13c3b27a554','R2')
    check(sha(src/'guest.json')=='ea2fe04c5cdf056f105b539058236d78a162a504b37042ac272784e9394bf29d','R3')
    desc=json.loads((src/'guest.json').read_bytes())
    old=json.loads((prev/'guest.json').read_bytes())
    check(desc['arch']=='arm64' and desc['sdk']==32 and sha(src/'system.ext4')==desc['guest_system'],'image')
    dest.mkdir()
    out=dest/'demo';out.mkdir()
    for n in ['first.gz','Image.gz','monitor_init.py','run_android_lab.py']:
        check(sha(prev/n)==old['sha256'][n],n)
        shutil.copyfile(prev/n,out/n)
    img=out/'system.ext4'
    sp.run(['cp','--sparse=always','--reflink=auto',src/'system.ext4',img],check=True)
    check(sha(img)==desc['guest_system'],'R3 copy')
    shutil.copyfile(apk,out/'Audio.apk')
    edit=Ext4(img,readonly=False)
    if gfx is not None:
        pairs={'lib':('507d17b0aa3c2ea1d537d01b0222cd88c6b355a541bd0b7cc322343b66a62254',
                      'c37022fd245ba7c721b45724ca9d1b0034c291c8025df7116ca55de4f15e8f99'),
               'lib64':('d8b6982dd62a873354e146cd3893b52528f1fc42096c26530c2bd1388d0c24e4',
                        'c20a1ad1ac668b161369ac617434919fd13743e82d7ddfc981b3e1bdc4a957a8')}
        for lib,(before,after) in pairs.items():
            p='/system/vendor/'+lib+'/hw/gralloc.default.so'
            q=gfx/lib/'gralloc.default.so'
            check(hashlib.sha256(edit.read(p)).hexdigest()==before and sha(q)==after,lib)
            edit.replace(p,q.read_bytes())
            check(edit.read(p)==q.read_bytes(),lib)
    if hidl is not None:
        from yuv_lab.hidl_pair import update
        check(gfx is not None,'YUV required')
        update(edit,hidl)
    post='/system/etc/ctc-postboot.sh'
    b=edit.read(post)
    key=b'echo CTC_LAB_ID_READY\n'
    check(b.count(key)==1 and b'ctcvirt64' in b and b'CTCLAB' in b,'isolated guest')
    actions=r'''
echo CTC_LAB_CODEC_PROBE
(
    set -e
    [ "$(getprop ro.product.device)" = ctcvirt64 ]
    [ "$(getprop ro.zygote)" = zygote64_32 ]
    [ "$(getprop ro.build.version.sdk)" = 32 ]
    # This test runs before the normal screen timeout is configured. Keep this
    # virtual machine awake until both transient instrumentation runs finish.
    settings put system screen_off_timeout 1800000
    input keyevent KEYCODE_WAKEUP
    file=/data/local/tmp/ctc-lab-apps/Audio.apk
    echo "ccodec=$(getprop debug.stagefright.ccodec)"
    echo "swcodec=$(getprop init.svc.media.swcodec)"
    sha256sum "$file"
    [ "$(sha256sum "$file"|cut -d' ' -f1)" = APKHASH ]
    pm install -t --user 0 "$file"
    for abi in arm64-v8a armeabi-v7a; do
        echo "PROCESS $abi"
        am instrument --abi "$abi" -w -r org.ctclab.interfacecheck/.Probe
        echo "DONE $abi"
    done
    echo CTC_MEDIA_TEST_END
) >codec.txt 2>&1
echo "CTC_LAB_CODEC_RESULT=$?"
sync
'''.replace('APKHASH',probe)
    if str(diagnostics)=='clean':diagnostics=None
    if diagnostics is not None:
        check(str(diagnostics)=='trace','diagnostic mode')
        actions=actions.replace('        echo "DONE $abi"',r'''        logcat -d -v threadtime -s CCodec:V CCodecBufferChannel:V CCodecBuffers:V C2AllocatorGralloc:V C2SoftAvcEnc:V C2BqBuffer:V MediaCodec:V GraphicBufferAllocator:V |tail -520 > "trace-$abi.log" || true
        echo "DONE $abi"''')
    new=b.replace(key,key+actions.encode())
    sp.run(['bash','-n'],input=new,check=True)
    edit.replace(post,new)
    check(edit.read(post)==new,'postboot')
    sp.run(['e2fsck','-fn',img],stdout=sp.DEVNULL,check=True)
    runner=out/'run_android_lab.py'; text=runner.read_text()
    for a,b in [("names=['identity.txt'","names=['codec.txt','identity.txt'"),
                ("            drop.mkdir(parents=True)","            drop.mkdir(parents=True)\n            shutil.copyfile(home/'Audio.apk',drop/'Audio.apk')"),
                ("if apps or a.ui_cycle or a.ime or a.weichi:","if 'Audio.apk' in lab['sha256']:"),
                ("if name=='data' and (apps or a.ui_cycle or a.ime or a.weichi) else []","if name=='data' else []")]:
        check(text.count(a)==1,a)
        text=text.replace(a,b)
    if diagnostics is not None:
        check(text.count("names=['codec.txt'")==1,'capture')
        text=text.replace("names=['codec.txt'","names=['trace-arm64-v8a.log','trace-armeabi-v7a.log','codec.txt'")
    compile(text,'runner','exec')
    runner.write_text(text)
    desc['guest_system']=sha(img)
    desc['sha256']={p.name:sha(p) for p in sorted(out.iterdir())}
    (out/'guest.json').write_text(json.dumps(desc,indent=2,sort_keys=True)+'\n')
    print('ARM64 R3 virtual media exercise ready',desc['guest_system'])
if __name__=='__main__':main(*map(Path,sys.argv[1:]))
