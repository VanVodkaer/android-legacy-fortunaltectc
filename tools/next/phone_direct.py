"""Test only our temporary ARMv7 build on the already-authorized SM-G5309W."""
import phone_weichi as ui
from mobile_vm import p,sh,d,stamp,sample,ready,require,filehash
import re,time,json,sys
def main(tag):
    root=d/'w04'
    apk=root/'armv7/WeichiARMv7.apk'
    digest='1accb5fb143c0c844370be29fa555725ac69a3b36ed0f1042af85ad7dc42b486'
    require(filehash(apk)==digest and re.fullmatch(r'run[0-9]{2}',tag),'APK/label')
    pkg=ui.pkg='org.ctclab.bits.armv7'
    ui.activity=pkg+'/org.ctclab.bits.Main'
    ui.focus="dumpsys window|grep 'mCurrentFocus='|grep -qF '"+ui.activity+"'"
    dst=root/tag
    require(not dst.exists() and not ui.path() and not sh('pm list packages '+pkg),'fresh test')
    require('secure=false' in ui.policy() and not sh('pidof com.genymobile.scrcpy || true'),'lock or mirroring')
    boot=lambda:sh('cat /proc/sys/kernel/random/boot_id')
    state=boot()
    info=ready(18)
    dst.mkdir()
    check=dict(sha256=digest,before=info,when=stamp(),tests=[],checks=[],removed=False,passed=False)
    print('Running three ARMv7 process launches',flush=True)
    require('Success' in p.raw('install',str(apk),timeout=81),'installation')
    try:
        ui.verify_installed(digest)
        ready(18)
        ui.wake()
        for i in range(3):
            opt='-S ' if i else ''
            if i:ui.foreground()
            result=sh('am start '+opt+'-W -n '+ui.activity)
            require('Status: ok' in result,'launch')
            time.sleep(.7)
            ui.foreground()
            pid=sh('pidof '+pkg)
            require(re.fullmatch('[0-9]{2,6}',pid),'test pid')
            value=sh('logcat -b main -d --pid='+pid+' -s WeichiLocal:I -v raw|tail -4')
            records=re.findall('READY_ARMV7_JNI32 us=([0-9]+)',value)
            require(len(records)==1,'real ARMv7 JNI sample')
            m=re.search(r'TotalTime:\s*(\d+)',result)
            require(m is not None,'timing')
            rss=sh('ps -p '+pid+' -o RSS|tail -1')
            check['tests'].append(dict(android_total_ms=int(m[1]),engine_us=int(records[0]),rss_kib=int(rss)))
        print(check['tests'],flush=True)
        nodes=ui.xml()
        vals=[n.get('text') for n in nodes]
        require('本机 ARMv7' in vals and '0000 0001 0000 0000' in vals,'page')
        ui.capture(dst/'value32.png')
        for command,expected in [('最大值','FFFF FFFF FFFF FFFF'),('十六进制','18446744073709551615'),('2⁶³','8000 0000 0000 0000'),('反转位序','1'),('十进制','0000 0000 0000 0001')]:
            ui.foreground();ui.press(nodes,command);time.sleep(.45)
            nodes=ui.xml()
            vals=[n.get('text') for n in nodes]
            require(expected in vals and '本机 ARMv7' in vals,'result check')
            check['checks'].append([command,expected])
            if command=='2⁶³':ui.capture(dst/'value63.png')
        check['passed']=True
    finally:
        try:
            check['same_boot']=state==boot()
            if check['same_boot']:
                ui.verify_installed(digest)
                sh('if '+ui.focus+';then input keyevent KEYCODE_SLEEP;fi')
                require('Success' in p.raw('uninstall',pkg,timeout=80),'cleanup')
                check['removed']=not ui.path()
                check['after']=sample()
        finally:(dst/'result.json').write_text(json.dumps(check,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf8')
    require(check['same_boot'] and check['removed'],'device state')
    print('PASS ARMv7 native, test removed',flush=True)
if __name__=='__main__':main(sys.argv[1])

