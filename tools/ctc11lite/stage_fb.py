"""Offline recovery release. Don't include a flashing script, adb identifiers, personal data or raw logs."""
from pathlib import Path
import sys, shutil, json, hashlib, re
import stage_release as page
from stage_release import sha,save,require,read,root,here,old,src
import pack_recovery_fb as pack
F=src/'fb'
label='SM-G5309W-TWRP-FB1'
base=src/'release'/label
dest=root/label
def add(src,rel):
    p=base/rel
    require(src.is_file() and not src.is_symlink(),src)
    p.parent.mkdir(exist_ok=True,parents=True)
    require(not p.exists() or sha(p)==sha(src),rel)
    if not p.exists():shutil.copyfile(src,p)
    require(sha(p)==sha(src),rel)
def inputs():
    require(not dest.exists(),dest)
    require(sha(F/pack.file)=='2e3e8c9899b806ca0377f54905c5001f42b023ac62800b706369265fd592b566','package')
    require(sha(root/'work/recovery.img')==pack.approved,'prior recovery')
    add(F/pack.file,'Packages/'+pack.file)
    for n in ('SM-G5309W-R11.2-source.tar.gz','GPL-2.0.txt','Apache-2.0.txt'):
        add(old/'Source'/n,'Source/'+n)
    add(root/'work/recovery.img','Source/inputs/R11.2-recovery.bin')
    add(root/'tools/bootimage.py','Source/tools/bootimage.py')
    add(here/'replay_fb.py','Source/replay_fb.py')
    for n in ('check_recovery_fb.py','recovery_fb.py','pack_recovery_fb.py','build_recovery_fb.sh','panel_state.c'):
        add(here/n,'Source/tools/ctc11lite/'+n)
    for n in ('config','rev11-mdss-fbdev.patch','display-tests.c'):
        add(F/n,'Source/'+n)
    for n in ('display-tests.json','packed.json'):
        add(F/n,'Verification/'+n)
    for n in ('fb1-boot','fb1-awake'):
        add(root/'logs'/(n+'.png'),'Verification/'+n+'.png')
    print('FB1 build inputs assembled',flush=True)
def report():
    inputs()
    require(sha(F/'recovery.img')=='5dae41ee7ecd3838fab280219dc22c2832a924552285de26bb081a6f8d920779','new recovery')
    verify=read(F/'verified.json')
    reference=read(src/'installed.json')
    require(verify['boot']==reference['boot'] and verify['recovery']==sha(F/'recovery.img') and reference['recovery']==pack.approved,'on-device readback')
    panel={}
    changed_boot=None
    for n in ('prior','updated','awake','blank01','reawake','blank02','powerkey','final'):
        d=read(src/('panel-'+n+'.json'))
        irq=re.search(r'(?m)^\s*104:\s+([\d ]+)\s+GIC\s+MDSS',d['interrupt'])
        require(irq,n+' IRQ')
        panel[n]={'kernel':d['kernel'],'panel':d['panel'],'on':d['on'].endswith('= 1'),'backlight':int(d['panel_bl']),
           'iommu':int(d['total_faults']),'dsi':int(d['dsi_tx_failed']),'interrupts':sum(int(x) for x in irq[1].split())}
        if n=='prior':
            require(d['id']==verify['id'] and d['kernel']=='3.10.28-g5309w-r-twrp','reference')
        else:
            if not changed_boot:changed_boot=d['id']
            require(changed_boot!=verify['id'] and changed_boot==d['id']==read(F/'power.json')['id'],'one boot')
    for n in ('awake','reawake'):
        check=read(F/('test-'+n+'.json'))
        require(check['check'] and check['submitted'] and check['id']==changed_boot,'post-install tests')
    live=read(src/'checks-afterfb.json')
    diagnostic=read(root/'logs/android-lite-afterfb.json')
    complete=read(src/'observed-afterfb.json')
    require(not live['review'] and not diagnostic['review'] and complete['previous']==changed_boot and
        complete['complete']['id']==live['id']!=changed_boot,'return to OS')
    network={k:diagnostic[k] for k in ('wifi_validated','http','ntp_server','captive_portal_http_url','captive_portal_https_url',
       'captive_portal_fallback_url','captive_portal_other_fallback_urls','local_time','clock_delta','magisk','ro.ctc.revision','ro.build.version.sdk')}
    network.update(ntp_received='NTP cache result: TimeResult{' in diagnostic['time_cache'],android_boot_verified=True)
    checks={'display':panel,'same_boot_during_two_wakes':True,'post_write_readback':verify['recovery'],'unchanged_boot':verify['boot'],
            'twrp_check_passes':2,'android':network}
    save(base/'Verification/observed.json',json.dumps(checks,indent=2,sort_keys=True)+'\n')
    print([(k,v['interrupts']) for k,v in panel.items()])
def seal():
    from verify_fb import verify
    report()
    add(F/'replayed.json','Verification/replayed.json')
    add(here/'guide_fb_src.md','Source/制作说明.md')
    add(here/'verify_fb.py','verify.py')
    notes=(here/'guide_fb.md').read_text(encoding='utf8')
    save(base/'请先阅读.md',notes)
    page.base=base
    html=page.html_page(notes).replace('轻量中文版','中文 Recovery').replace('Android 11 中文 Recovery','TWRP 3.7.0 显示修复版')
    html=html.replace('R11.4 Lite　 ·　LineageOS 18.1　 ·　小企鹅输入法　 ·　Magisk 31.1','FB1　 ·　双缓冲显示　 ·　独立 Recovery 包')
    html=html.replace('th:first-child{width:20%','th:first-child{width:29%').replace('</style>','@media(max-width:610px){table{font-size:13px}td,th{padding:7px 4px}}figure{margin:8px 0 22px}figcaption{font-size:.92rem}img{max-width:100%;border-radius:6px}.screens{display:grid;grid-template-columns:1fr 1fr;gap:20px;max-width:620px;margin:auto;text-align:center}</style>')
    body='<div class="screens">'+''.join('<figure><a href="Verification/fb1-'+n+'.png"><img src="Verification/fb1-'+n+'.png" alt="'+t+'" width="540"></a><figcaption>'+t+'</figcaption></figure>' for n,t in [('boot','TWRP 中文主界面'),('awake','短按事件唤醒后的锁屏')])+'</div>'
    html=html.replace('</table>','</table>'+body)
    require('TWRP 3.7.0 显示修复版' in html and 'R11.4 Lite　 ·' not in html and html.count('img src=')==2,'title')
    save(base/'请先阅读.html',html)
    sums=base/'SHA256SUMS.txt'
    save(sums,''.join(sha(f)+'  '+f.relative_to(base).as_posix()+'\n' for f in sorted(base.rglob('*')) if f.is_file() and f!=sums))
    verify(base)
def publish():
    from verify_fb import verify
    require(base.resolve().parent==(src/'release').resolve() and not dest.exists() and dest.parent==root,'new folder')
    verify(base)
    base.rename(dest)
    verify(dest)
if __name__=='__main__':{'inputs':inputs,'report':report,'seal':seal,'publish':publish}[sys.argv[1]]()

