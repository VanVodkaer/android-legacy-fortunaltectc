"""后摄明暗自检。默认仅核对本地检测记录。只有显式使用 --live 才会调用 ADB。"""
import argparse,hashlib,json,re,shutil,subprocess as sp,sys,time,math
from pathlib import Path
home=Path(__file__).resolve().parent
target='org.ctclab.optics'
known='f9076cbf0fe3564c36d356876651b97b21d78e41e64f89a148fc758c0b3595e0'
def check(ok,why):
    if not ok:raise ValueError(why)
def verify(rows):
    check(len(rows)==13 and rows[0]=='begin' and rows[1].startswith('config facing=back width=640 height=480 flash=off '),'配置记录缺失')
    check(re.fullmatch(r'end status=done pose=(screen-up|screen-down|tilted|unknown) released=1',rows[-1]),'相机没有正常结束')
    metrics={}
    for i,key in enumerate(['auto','plus','minus','negative','restored']):
        check(rows[2+2*i].startswith('applied='+key+' ev=') and rows[3+2*i].startswith('phase='+key+' '),'记录不完整')
        raw=dict(t.split('=',1) for t in rows[3+2*i].split())
        fields={k:float(raw[k]) for k in ['y','sd','lo','hi','fps','dark_pct','bright_pct']}
        counts={k:int(raw[k]) for k in ['texture','frames','samples']}
        check(all(math.isfinite(x) for x in fields.values()) and all(x>0 for x in counts.values()) and
              0<fields['fps']<120 and 0<=fields['lo']<=fields['y']<=fields['hi']<=255,'数据异常')
        metrics[key]={**fields,**counts}
    print('只测预览帧，亮度范围为 0 到 255。')
    for name,title in zip(metrics,['自动曝光','增加一档','降低一档','负片效果','恢复自动']):
        v=metrics[name]
        print('%s  %5.2f 帧/秒   平均亮度 %7.3f   标准差 %6.3f'%(title,v['fps'],v['y'],v['sd']))
    print('以上阶段共统计 %d 帧。'%sum(v['samples'] for v in metrics.values()))
    if metrics['auto']['dark_pct']>99 and metrics['restored']['dark_pct']>99:
        print('两次自动曝光都很暗。若镜头朝向明亮物体，仍需检查镜头遮挡、传感器或驱动。')
    else:
        print('请结合现场的明暗和物体轮廓复查。仅靠帧统计无法判断颜色、锐度或对焦质量。')
    return metrics
def live():
    adb=shutil.which('adb')
    apk=home/'Meter.apk'
    check(adb and apk.is_file() and hashlib.sha256(apk.read_bytes()).hexdigest()==known,'找不到 ADB 或测试应用摘要不匹配')
    def invoke(*v):
        p=sp.run([adb,*v],stdout=sp.PIPE,stderr=sp.PIPE,timeout=65,encoding='utf-8',errors='replace')
        check(p.returncode==0,'设备未响应或 USB 连接已断开')
        return p.stdout.strip()
    ids=[s.split()[0] for s in invoke('devices').splitlines()[1:] if re.fullmatch(r'[a-zA-Z0-9._-]+\s+device',s)]
    check(len(ids)==1,'请只连接一台已授权的 USB 手机')
    run=lambda *a:invoke('-s',ids[0],*a)
    sh=lambda s:run('shell',s)
    def platform():
        check(sh('getprop ro.product.model;getprop ro.product.device;getprop ro.build.version.release;getprop ro.ctc.revision;getprop sys.boot_completed').splitlines()==['SM-G5309W','fortunaltectc','11','11.4-Lite','1'],'设备或系统不匹配')
    def ready():
        check(sh("dumpsys power|grep 'mWakefulness='|head -1")=='mWakefulness=Awake','手机须亮屏')
        check(sh("dumpsys window policy|grep '^ *showing='|head -1")=='showing=false','请先解锁手机')
        check(sh("dumpsys telephony.registry|grep 'mCallState='|grep -cv 'mCallState=0' || true")=='0','当前有通话')
        check(sh("dumpsys media.camera|grep -E 'Device [01] is closed'|wc -l")=='2','摄像头正在使用')
    def installed():
        path=sh('pm path '+target+' || true').removeprefix('package:')
        if not path:return None
        check(re.fullmatch(r'/data/app/[~+=a-zA-Z0-9._/-]+/base\.apk',path) and '..' not in path,'应用路径异常')
        return sh('sha256sum '+path).split()[0]
    platform()
    ready()
    check(not installed() and not sh('pm list packages -u '+target),'已有同名程序，未做更改')
    print('请保持后镜头朝向明亮的非私人物体。约 20 秒，请勿切换应用。')
    rows=[]
    try:
        check('Success' in run('install','-g',str(apk)) and installed()==known,'临时安装失败')
        ready()
        check('Status: ok' in sh('am start -W -n '+target+'/.Meter'),'启动失败')
        pid=sh('pidof '+target)
        check(re.fullmatch('[0-9]+',pid),'没有取得测试进程')
        until=time.monotonic()+38
        while time.monotonic()<until:
            out=sh('logcat -d -b main --pid='+pid+' -s CTCOptics:I -v raw |tail -24')
            for t in out.splitlines():
                x=t.strip()
                if x.startswith(('begin','config ','applied=','phase=','end ')) and x not in rows:rows.append(x)
            if rows and rows[-1].startswith('end '):break
            time.sleep(.77)
    finally:
        try:
            platform()
            if installed()==known:check('Success' in run('uninstall',target),'未能移除本次测试应用')
            check(not installed(),'本次应用可能仍在手机中')
            print('临时程序已移除。')
        except Exception:
            print('无法确认清理结果。请恢复数据线连接并在应用列表检查“后摄接口自检”。')
            raise
    verify(rows)
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--live',action='store_true',help='对已解锁的指定手机做一次临时测试，结束后移除程序')
    a=ap.parse_args()
    if a.live:live()
    else:
        r=json.loads((home/'rear02.json').read_bytes())
        check(r['app']==known and all(r[k] for k in ['cameras_closed','removed','same_boot','sleeping']),'原检测记录不完整')
        print('以下为已保存的屏幕朝上测试记录，本次没有访问手机。')
        verify(r['metrics'])
if __name__=='__main__':
    try:main()
    except (KeyError,OSError,ValueError,sp.SubprocessError) as e:sys.exit('未能完成。'+str(e))
