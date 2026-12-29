"""Run the exact disposable public-API probe without touching the foreground UI."""
from mobile_vm import sample,p,sh,stamp,d,require,filehash
import json,re,sys,time,subprocess
host=d.parent/'interface'
pkg='org.ctclab.interfacecheck'
known={'v03':'7ed60c818919a4520846a375e88a655548326dca202d458dc27645d8791298da'}
known['v04']='5422278777431daec824d745893bf4ea5c62717f67707ede2004fe8f3d0f9bd2'
known['v05']='aaf96c9049d560260dc595b12e59e35d21c54e7426bdd730b28e4974fcd446ce'
known['v06']='8350071a7eb9355b7bc6a0a5f5838d006f8f39b94f42f28f12882133ab9cf068'
def playback(mode):
    counters="""snapshot() {
for name in media.codec media.swcodec;do
 pid=$(pidof $name)
 if [ -n "$pid" ];then
   awk -v n="$name" '{print "TIME",n,$1,$14+$15}' /proc/$pid/stat
 fi
done
}
snapshot
"""
    require(sh("getconf CLK_TCK")=='100','clock')
    log=p.raw('shell',counters+'am instrument -w -r -e mode '+mode+' '+pkg+'/.Probe\nsnapshot',timeout=69)
    total={}
    for name in ('media.codec','media.swcodec'):
        both=re.findall(r'(?m)^TIME '+re.escape(name)+r' ([0-9]+) ([0-9]+)$',log)
        require(len(both)==2 and both[0][0]==both[1][0],name+' measurement')
        total[name]=(int(both[1][1])-int(both[0][1]))*10
    print('Codec CPU ms',total,flush=True)
    return log,total
def safe():
    require(p.raw('get-state')=='device' and sh('id -u')=='2000','ADB')
    require(sh('getprop ro.product.device;getprop ro.bootloader;getprop ro.ctc.revision;getprop sys.boot_completed;uname -m').splitlines()==
        ['fortunaltectc','G5309WKEU1AOI1','11.4-Lite','1','armv7l'],'target')
    require(sh("dumpsys telephony.registry|grep 'mCallState=' |grep -cv 'mCallState=0' || true")=='0','call')
    require(sh("ps -A -o NAME,ARGS |grep -c '^app_process.*com.genymobile.scrcpy.Server' || true")=='0','screen sharing')
    m=sample()
    require(m['battery']>=35 and 100<m['temp']<360 and m['free_plus_file_cache_kib']>210000,'capacity')
    state=sh("dumpsys power |grep -E 'mLastUserActivityTime=|mWakefulness='|head -2")
    elapsed=re.search(r'mLastUserActivityTime=.*\((\d+) ms ago\)',state)
    require('mWakefulness=Asleep' in state or elapsed and int(elapsed[1])>90000,'defer until idle')
    return m
def code():
    f=sh('pm path '+pkg+' || true').removeprefix('package:')
    if not f:return ''
    require(re.fullmatch(r'/data/app/[~a-zA-Z0-9+/=_\-.]+/base\.apk',f) and '..' not in f,'package')
    return sh('toybox sha256sum '+f).split()[0]
def run(v,label,mode='all'):
    require(re.fullmatch('run[0-9]+',label) and v in known and mode in ('all','list','audio','video','direct','surface','vendor','google','film','filmsoft','filmfast','filmsoftfast'),'experiment')
    apk=host/v/'probe.apk';result=apk.parent/(label+'.json')
    require(not result.exists() and filehash(apk)==known[v],'apk')
    state=safe();getboot=lambda:sh('cat /proc/sys/kernel/random/boot_id')
    initial=getboot()
    require(not sh('pm list packages '+pkg) and not code(),'occupied')
    doc=dict(when=stamp(),build='11.4-Lite',mode=mode,sha256=known[v],samples=[],before=state,removed=False)
    require('Success' in p.raw('install',str(apk),timeout=90),'install')
    try:
        require(code()==known[v],'package')
        safe()
        start=time.monotonic()
        if mode.startswith('film'):
            log,doc['codec_cpu_ms']=playback(mode)
        else:
            log=p.raw('shell','am instrument -w -r -e mode '+mode+' '+pkg+'/.Probe',timeout=90)
        doc['elapsed']=round(time.monotonic()-start,3)
        rows=[l.removeprefix('INSTRUMENTATION_STATUS: row=') for l in log.splitlines() if l.startswith('INSTRUMENTATION_STATUS: row=')]
        doc['results']=rows
        doc['completed']='INSTRUMENTATION_CODE: -1' in log and any(s.startswith('COMPLETE') for s in rows)
        print('\n'.join(l for l in rows if not l.startswith('CODEC ')),flush=True)
        if not doc['completed']:print(log[-390:]);raise RuntimeError('incomplete')
    finally:
        try:
            doc['same_boot']=getboot()==initial
            if doc['same_boot'] and code()==known[v]:
                require('Success' in p.raw('uninstall',pkg,timeout=90),'uninstall')
                doc['removed']=not code()
                doc['after']=sample()
                print('removed',doc['removed'],'same boot',doc['same_boot'],flush=True)
        finally:result.write_text(json.dumps(doc,indent=2,sort_keys=True)+'\n')
    require(doc['same_boot'] and doc['removed'],'cleanup')
if __name__=='__main__':run(*sys.argv[1:])
