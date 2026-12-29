#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify only a fixed allowlist of hardware metadata. No device writes."""
from pathlib import Path
import os,subprocess as sp,shlex,sys,json,re
from board import parse,check,sha,cells,strings
want=set("""qcom,mdss-fb qcom,mdss_mdp qcom,mdss-dsi-ctrl qcom,kgsl-3d0 qcom,msm8x16-audio-codec
qcom,msm-cpufreq qcom,cpubw qcom,hsusb-otg qcom,msm-vidc qcom,msm-thermal qcom,pm qcom,msm-bus-device
qcom,camera qcom,cci qcom,sdhci-msm qcom,wcnss_wlan stm,k2hh gp2a-i2c zinitix,bt541_ts_device
qcom,camera-led-flash vibrator richtek,rt5033mfd richtek,rt5033-charger sec,thermistor
pn547 sec_gpio_sett sm5502,i2c samsung,sec-battery qcom,qpnp-rtc""".split())
def wanted(nodes):
    p={}
    def add(n,keys):
        for k in keys.split():
            if k in nodes[n]:p[n.rstrip('/')+'/'+k]=nodes[n][k]
    add('/','model compatible qcom,msm-id qcom,board-id')
    for n,v in nodes.items():
        if re.fullmatch('/cpus/cpu@[0123]',n):add(n,'compatible reg enable-method')
        if n.startswith('/memory/') and 'linux,reserve-contiguous-region' in v:add(n,'label reg linux,memory-limit')
        if 'compatible' in v and want.intersection(strings(v['compatible'])):
            add(n,'compatible reg status cell-index qcom,memblock-reserve')
    return dict(sorted(p.items()))
def collect(dev,fdt,output):
    check(sha(fdt)=='0990a71cf88727fcbb03cce94463252c84194bff8f494eb958922919e15b6c1a','board DT')
    check(dev and re.fullmatch('[A-Za-z0-9_-]+',dev),'physical ADB serial required')
    check(not output.exists(),'choose a new file')
    paths=wanted(parse(fdt));check(len(paths)>70,'board properties')
    body=['set -eu','[ "$(getprop ro.bootloader)" = G5309WKEU1AOI1 ]',
          '[ "$(getprop sys.boot_completed)" = 1 ]','[ "$(getprop ro.ctc.revision)" = 11.4-Lite ]',
          'cd /proc/device-tree','echo RAM:$(od -An -v -t x1 memory/reg)',
          'echo OS:$(uname -m):$(getprop ro.zygote):$(getprop ro.product.cpu.abilist)',
          'echo CPUS:$(cat /sys/devices/system/cpu/possible)']
    for i,k in enumerate(paths):
        q=shlex.quote(k[1:])
        body.append('if [ -r '+q+' ];then echo '+str(i)+':$(sha256sum '+q+' | cut -d" " -f1);else echo '+str(i)+':none;fi')
    r=sp.run(['adb','-s',dev,'shell','-T','sh','-s'],input=('\n'.join(body)+'\n').encode('ascii'),stdout=sp.PIPE,stderr=sp.PIPE,timeout=45)
    check(not r.returncode,('ADB failed',r.returncode,r.stderr[:120]))
    data=dict(x.split(':',1) for x in r.stdout.decode('ascii').splitlines())
    ram=cells(bytes.fromhex(data['RAM']))
    check(ram==[0,0x80000000,0,0x20000000,0,0xa0000000,0,0x20000000],'memory banks')
    records={}
    for i,(k,b) in enumerate(paths.items()):
        val=data[str(i)]
        check(re.fullmatch(r'[0-9a-f]{64}|none',val),k)
        records[k]=dict(image=sha(b),live=val)
    bad=[k for k,v in records.items() if v['live']!=v['image']]
    check(all(records[x]['image']==records[x]['live'] for x in ['/model','/qcom,board-id','/qcom,msm-id']),'board identification')
    result=dict(model='SM-G5309W',bootloader='G5309WKEU1AOI1',dtb=sha(fdt),os=data['OS'],cpu_possible=data['CPUS'],memory_cells=ram,compared=len(records),matches=len(records)-len(bad),different=bad,records=records)
    output.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n',encoding='utf-8')
    print('Read-only hardware DT check',len(records)-len(bad),'of',len(records),'match. CPU',data['CPUS'],data['OS'],'RAM',sum(ram[3::4])//(1<<20),'MiB')
    print('Differences',bad[:10])
if __name__=='__main__':collect(sys.argv[1],Path(sys.argv[2]).read_bytes(),Path(sys.argv[3]))

