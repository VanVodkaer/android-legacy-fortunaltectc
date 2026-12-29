"""Scenario names and consistency checks. No inference about actual hardware."""
from pathlib import Path
from vendor_lab.proof import read,check,sha
from bridge_lab.check import validate,levels
from bridge_lab.start import modes
from legacy_lab import score
from bridge_lab.abi import stats
from legacy_lab import abi_probe
import re

# Label, workload, overload-notification support, early image.
preliminary={'apps01':('apps',False,True),'apps02':('apps',True,True),
             'middle01':('middle',False,True),'before01':('before',True,False),'route01':('route',True,False)}
preliminary.update({'normal01':('normal',True,False),'middle02':('middle',True,False),'light01':('light',True,False),
    'select02':('select',True,False),'alias01':('alias',True,False),'plain02':('plain',True,False,True),'alias02':('alias',True,False,True)})
current={'apps03':('apps',True,False,True),'sessions01':('sessions',True,False,True),
     'route02':('route',True,False,True),**{
     f'{kind}{i:02}':(kind,True,False,True) for kind,series in [('normal',(2,3)),('middle',(3,4)),('light',(2,3))] for i in series}}
runs={**preliminary,**current}
def report(root,kind,ipc=True,early=False,repaired=False):
    a,p,r=validate(root,kind,ipc,early,repaired)
    check(a['count']['boot_anr']==0,'ANR')
    if kind in ('normal','middle','light'):
        # The legacy driver only prints a threshold when reclaiming a process.
        # Check every reported threshold, including the highest cache tier.
        if a['count']['lmk']:
            check(levels[kind][-1]*1024 in a['thresholds_kib'],'observed top LMK threshold')
    return a,p,r
def summary(parent,names):
    res={}
    for name in names:
        f=parent/'Boot'/name
        kind,ipc,early=runs[name][:3]
        a,p,r=report(f,*runs[name])
        obs=a['count']
        is_switch=kind in ('normal','middle','light')
        row=score.summarize(f,'switch' if is_switch else kind)
        row['profile']=kind
        row['early']=early
        row['repaired']=len(runs[name])==4 and runs[name][3]
        row['events']={k:obs[k] for k in ('binder_16','font_statx','inert_health','conflicting_package','audio_includes',
            'volume_tables','curve_category','audio_engine','audio_mute','avc','fatal','ethernet_missing','boot_anr')}
        if r is not None:
            check(r==read(f/('visits.json' if is_switch else 'routes.json')),name+' results')
        res[name]=row
    return res

def module_lines(text):
    return [line.rstrip() for line in text.splitlines() if line.startswith(('DRIVER_META ','DRIVER_LIST ','SENSOR_META ','CAMERA_META '))]
def inspect(text):
    lines=module_lines(text)
    exact=[('camera.msm8916.so','camera',1,0),('camera.vendor.msm8916.so','camera',256,256),
         ('sensors.msm8916.so','sensors',1,0),('sensors.vendor.msm8916.so','sensors',1,0),
         ('nfc_nci.msm8916.so','nfc_nci',256,0),('gralloc.msm8916.so','gralloc',1,0),
         ('hwcomposer.msm8916.so','hwcomposer',2,0),('audio.primary.msm8916.so','audio',1,256)]
    out=[]
    for file,cls,ver,hal in exact:
        out.append(f'DRIVER_META file={file} tag=1 class={cls} api={ver} hal={hal} methods=1 bits=32')
        if cls=='camera':out.append(f'CAMERA_META file={file} count_method=1 info_method=1')
        if cls=='sensors':
            vend='vendor' in file
            out.append(f'DRIVER_LIST file={file} count={2 if vend else 0} descriptor_bytes=68')
            if vend:
                out.extend(['SENSOR_META index=0 type=1 handle=0 delay=10000 name=K2HH Acceleration',
                            'SENSOR_META index=1 type=8 handle=3 delay=0 name=GP2A002 Proximity Sensor'])
    check(lines==out,'module information')
    return '\n'.join(lines)+'\n'
def verify_probe(excerpt,ipc):
    abi_probe.verify(excerpt,True)
    stats(excerpt,ipc)
    if not ipc:check('CTC_IPC bits=' not in excerpt,'older control')
    return [line for line in excerpt.splitlines() if line.startswith(('CTC_IPC ','STAT_TEST '))]

