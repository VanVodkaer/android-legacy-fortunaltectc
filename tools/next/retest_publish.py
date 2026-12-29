"""Assemble the measured HW1 camera/radio retest without contacting any phone."""
from pathlib import Path
import sys,json,shutil,subprocess as sp,re,contextlib,io
here=Path(__file__).resolve().parent
base=here.parents[1]
lab=base/'SM-G5309W-Lab'
work=base/'work/r12'
old=lab/'HW1-Checks'
sys.path.insert(0,str(here.parent/'ctc115'))
from render import sha,check,manifest
import rear_test,radio_test
proof={
    'lit.json':'9ec1c03288540c7273c6642c391421a2ea37070c0594cd7a1e05041797a93beb',
    'scan.json':'dd0ff26dfd395622a1d49dd9437f4a19939b657d9ce74b96a9f9ce5af4ad973f',
    'rear02.json':'7c46d2f9a64c64f7860f8b9585ad7b8f7456690917d8bd0ceaac0495bdb38205',
    'radio_test.py':'932de3aca2c374b90f94c9b7f68e3749d04a79547238c4f70c78d10ff0ea427c',
    'rear_test.py':'875f1acf674a157421c7443b484f2f652fe7c04f6fb3e98f28d773532e7b877d',
    'Meter.apk':rear_test.known,'Radio.apk':radio_test.known}
def verify(t):
    for name,h in proof.items():check(sha(t/name)==h,name)
    sp.run([sys.executable,'-IB','-X','utf8',t/'check.py'],check=True)
    sp.run([sys.executable,'-IB','-X','utf8',t/'radio_test.py'],check=True,stdout=sp.DEVNULL)
    print('SHA256',sha(t/'SHA256SUMS.txt'))
def assemble(t):
    t.mkdir()
    def place(f,name):
        check(f.is_file() and not f.is_symlink(),f)
        d=t/name
        d.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(f,d)
        check(sha(f)==sha(d),name)
    for name in ('rear02.json','Meter.apk','rear_test.py'):place(old/name,name)
    for name in ('Meter.java','AndroidManifest.xml'):place(old/'Source'/name,'Source/optics/'+name)
    for name in ('Radio.java','AndroidManifest.xml'):place(here/'radio'/name,'Source/radio/'+name)
    place(here.parent/'ctc11b/probe/build.py','Source/build.py')
    place(here/'radio_test.py','radio_test.py')
    place(here/'retest_check.py','check.py')
    place(work/'rear-lit-1227T054219Z.json','lit.json')
    place(work/'radio/scan-20261227-134248.json','scan.json')
    place(work/'radio/probe.apk','Radio.apk')
    for name,h in proof.items():check(sha(t/name)==h,name)
    manual=dict(date='2026-12-27',timezone='Asia/Shanghai',model='SM-G5309W',version='Android 11 R11.4 Lite HW1',
        app='org.lineageos.snap',camera='back',focus_mode='continuous-picture',
        confirmation='用户在手机上确认系统相机有正常画面，移动和对焦也正常。',
        preview=True,moving=True,focus=True,cameras_released=True,both_probes_removed=True,
        bluetooth_service_crash_count=0,headset_pairing_tested=False,saved_camera_frames=False)
    (t/'现场确认.json').write_text(json.dumps(manual,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    with contextlib.redirect_stdout(io.StringIO()):
        before,now=[rear_test.verify(json.loads((t/p).read_bytes())['metrics']) for p in ('rear02.json','lit.json')]
    bars=''
    def line(k,p,short):
        v=p[k]['y']
        return ('<div class="line'+(' first' if p is before else '')+'"><span>'+short+'</span><i><b style="--val:'+
                f'{v/255*100:.3f}%"></b></i><em>{v:.2f}</em></div>')
    bars=line('auto',before,'平放')+''.join(line(k,now,s) for k,s in
        [('auto','自动'),('plus','增加一档'),('minus','降低一档'),('restored','恢复自动')])
    rows=''
    for k,txt in zip(now,('自动','增加一档','降低一档','负片','恢复自动')):
        s=now[k]
        rows+=f'<tr><td>{txt}</td><td>{s["frames"]}</td><td>{s["fps"]:.2f}</td><td>{s["y"]:.3f}</td><td>{s["sd"]:.3f}</td></tr>'
    data=(here/'retest.html').read_text('utf8').replace('@BARS@',bars).replace('@ROWS@',rows)
    check('@@' not in data and not re.search('@[A-Z]+@',data) and 'http:' not in data,'template')
    (t/'实机复测.html').write_text(data,encoding='utf8')
    manifest(t)
    verify(t)
if __name__=='__main__':
    action,n=sys.argv[1:]
    check(re.fullmatch('[0-9]{2}',n) and action in ('build','publish'),'options')
    stage=lab/('.hw1-retest-'+n)
    out=lab/'HW1-Retest'
    if action=='build':assemble(stage)
    else:
        check(not out.exists() and stage.is_dir() and not stage.is_symlink(),'target')
        verify(stage);stage.rename(out);verify(out)
