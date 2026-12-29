"""Turn a validated disposable CTC12R2 emulator into controlled Codec2 A/B tests."""
import os,sys,json,shutil,subprocess as sp
from pathlib import Path
from run_android_lab import sha,check
from raw_ext4 import Ext4
modes={'8350071a7eb9355b7bc6a0a5f5838d006f8f39b94f42f28f12882133ab9cf068':'audio',
       '6403777a50ee35c7047351c2ac4bd721bd240c09226bb9fcdc5e4aed74367738':'media',
       '14d71cfd8252929088f604b0c86aa1c3ebdaa4b3b88bf4bea6bccb620a84248c':'chart',
       'de195a609277d49f79a9a03d5faf961e0768902ffb7ec2be95bf7aaf5bb86eef':'csd'}
def main(ready,dest,apk,value,ion_kernel=None,rank='unchanged'):
    probe=sha(apk)
    check(value in ('0','1','4') and not dest.exists() and probe in modes,value)
    check(rank in ('unchanged','opus-omx','opus-c2','opus-only'),rank)
    src=ready/'demo'
    descriptor=json.loads((src/'guest.json').read_bytes())
    check(descriptor['arch']=='arm' and descriptor['sdk']==32 and descriptor['guest_system']=='de11eded174fb3d77f1e99cfc596bdc0e526a6b3dd130498aa7e89335ab6d00c','R2 VM only')
    check(sha(ready/'guest.ext4')==descriptor['guest_system'],'test image')
    dest.mkdir()
    out=dest/'demo';out.mkdir()
    def copy(n):
        check(sha(src/n)==descriptor['sha256'][n],n)
        shutil.copyfile(src/n,out/n)
    if ion_kernel:
        check(sha(ion_kernel)=='0cb809700430c9303ad6aedda9943c1c0c8a9885049f4c3e85cdca7780426031','ARM virt ION')
        shutil.copyfile(ion_kernel,out/'zImage')
    else:copy('zImage')
    copy('monitor_init.py');copy('first.gz')
    shutil.copyfile(apk,out/'Audio.apk')
    img=out/'system.ext4'
    sp.run(['cp','--sparse=always','--reflink=auto',ready/'guest.ext4',img],check=True)
    check(sha(img)==descriptor['guest_system'],'VM copy')
    edit=Ext4(img,readonly=False)
    post='/system/etc/ctc-postboot.sh'
    build='/system/build.prop'
    old=edit.read(post)
    check(old==(ready/'scripts/ctc-postboot.sh').read_bytes() and b'ctcvirt' in old and b'CTCLAB' in old,'guest guards')
    test=r'''
echo CTC_LAB_CODEC_PROBE
(
   set -e
   [ "$(getprop ro.hardware)" = ctcvirt ]
   [ "$(getprop ro.boot.serialno)" = CTCLAB ]
   [ "$(getprop ro.product.device)" = fortunaltectc ]
   [ "$(getprop ro.build.version.sdk)" = 32 ]
   f=/data/local/tmp/ctc-lab-apps/Audio.apk
   echo "ccodec=$(getprop debug.stagefright.ccodec)"
   echo "omx=$(getprop debug.stagefright.omx_default_rank)"
   echo "swcodec=$(getprop init.svc.media.swcodec)"
   sha256sum "$f"
   [ "$(sha256sum "$f" |cut -d' ' -f1)" = PROBE_DIGEST ]
   pm install -t --user 0 "$f"
   am instrument -w -r -e mode audio org.ctclab.interfacecheck/.Probe
   echo 'CTC_MEDIA_TEST_END'
) >codec.txt 2>&1
echo "CTC_LAB_CODEC_RESULT=$?"
sync
'''.replace('PROBE_DIGEST',probe).replace('-e mode audio','-e mode '+modes[probe])
    if modes[probe]=='chart':
        test=test.replace('   f=/data/local/tmp/ctc-lab-apps/Audio.apk','   settings put system screen_off_timeout 1800000\n   input keyevent KEYCODE_WAKEUP\n   f=/data/local/tmp/ctc-lab-apps/Audio.apk')
    key=b'echo CTC_LAB_ID_READY\n'
    check(old.count(key)==1,'anchor')
    revised=old.replace(key,key+test.encode())
    sp.run(['bash','-n'],input=revised,check=True)
    edit.replace(post,revised)
    prop=edit.read(build)
    oldline=b'\ndebug.stagefright.ccodec=0\n'
    check(prop.count(oldline)==1,'property')
    # Edit both copies identically apart from the single value under test.
    edit.replace(build,prop.replace(oldline,b'\ndebug.stagefright.ccodec='+value.encode()+b'\n'))
    if rank=='opus-only':
        from media_lab.opus_only import install
        check(value=='4',value)
        install(edit,32,dest)
    elif rank!='unchanged':
        vendor=rank=='opus-omx'
        path=('/system/vendor/etc/media_codecs_google_audio.xml' if vendor else
              '/system/apex/com.android.media.swcodec/etc/media_codecs.xml')
        name='OMX.google' if vendor else 'c2.android'
        original=edit.read(path)
        anchor=('<MediaCodec name="'+name+'.opus.decoder" type="audio/opus">').encode()
        check(original.count(anchor)==1,'expected unique opus decoder')
        revised_xml=original.replace(anchor,anchor[:-1]+(b' rank="1024">' if vendor else b' rank="0">'))
        import xml.etree.ElementTree as ET
        ET.fromstring(revised_xml)
        edit.replace(path,revised_xml)
        check(edit.read(path)==revised_xml,'XML readback')
        check(ET.fromstring(revised_xml).findall('.//MediaCodec')!=[],path)
    check(edit.read(post)==revised,'guest init script')
    sp.run(['e2fsck','-fn',img],stdout=sp.DEVNULL,check=True)
    runner=(src/'run_android_lab.py').read_text()
    for anchor,new in [("names=['identity.txt'","names=['codec.txt','identity.txt'"),("            drop.mkdir(parents=True)","            drop.mkdir(parents=True)\n            shutil.copyfile(home/'Audio.apk',drop/'Audio.apk')"),('if apps or a.ui_cycle or a.ime or a.weichi:',"if 'Audio.apk' in lab['sha256']:"),("if name=='data' and (apps or a.ui_cycle or a.ime or a.weichi) else []","if name=='data' else []")]:
        check(anchor in runner,anchor)
        runner=runner.replace(anchor,new)
    compile(runner,'probe','exec')
    (out/'run_android_lab.py').write_text(runner)
    descriptor['guest_system']=sha(img)
    descriptor['sha256']={p.name:sha(p) for p in sorted(out.iterdir())}
    descriptor['ccodec']=int(value)
    descriptor['rank_variant']=rank
    (out/'guest.json').write_text(json.dumps(descriptor,indent=2)+'\n')
    print('read-only CTC VM prepared',value,descriptor['guest_system'])
if __name__=='__main__':main(*map(Path,sys.argv[1:4]),sys.argv[4],Path(sys.argv[5]) if len(sys.argv)>=6 else None,*sys.argv[6:])
