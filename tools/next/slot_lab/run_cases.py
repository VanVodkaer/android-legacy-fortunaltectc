#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the board code against simulated DT/GPIO/proc interfaces in two ABIs."""
import hashlib,json,re,subprocess as sp,sys
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'abi_rev11'))
from board import parse,cells,strings,check,sha

def validate(dtb,live,config):
    raw=dtb.read_bytes()
    check(sha(raw)=='0990a71cf88727fcbb03cce94463252c84194bff8f494eb958922919e15b6c1a','Rev11 DTB')
    nodes=parse(raw)
    dt=nodes['/soc/samsung,simslot']
    chip=nodes['/soc/pinctrl@1000000/gp/msm_gpio']
    phandle,pin,flags=cells(dt['samsung,sim-slot'])
    check(flags==1 and 'low-is-dual' in dt and strings(dt['compatible'])==['simslot'] and strings(dt['status']) in (['ok'],['okay']),'polarity and node')
    check(cells(chip.get('phandle',chip.get('linux,phandle')))==[phandle] and cells(chip['#gpio-cells'])==[2],'controller')
    profile=json.loads(live.read_text())
    ctr=profile['controller']
    check(profile['identity'][:2]==['SM-G5309W','fortunaltectc'] and profile['identity'][-1]=='armv7l','phone')
    check(profile['property_hex']=={k:dt[k].hex() for k in ('samsung,sim-slot','low-is-dual','status','compatible')},'DT mismatch')
    check(ctr['phandle']==phandle and 0<=pin<ctr['pins'] and ctr['name']=='msm_tlmm_v4_gpio','pin')
    check(profile['offset']==pin and profile['flags']==flags and profile['global_pin']==ctr['base']+pin,'pin comparison')
    check(profile['pin_level_sampled'] is False and profile['static_slots']==2 and profile['static_mode']=='dsds','static mode')
    old=config.read_text().splitlines()
    check('CONFIG_CHECK_SIMSLOT_COUNT=y' in old and 'CONFIG_CHECK_SIMSLOT_COUNT_GPIO='+str(ctr['base']+pin) in old,'old config')
    return ctr['base'],pin,flags

def expected(base,pin):
    lines=[]
    for b in (base,0,32,256,512,640,736,800):
        for mask in range(4):
            for level in (0,1):
                count=1+(1-level if mask else level)
                lines.append(f'{b} {pin} {mask} {level} {count}\n')
        for n,code in enumerate((-19,-517,-2,-16,-5,-12)):
            lines.append(f'{b} failure {n} {code}\n')
    return ''.join(lines).encode('ascii')

def main(lab,src,config,dtb,live,out):
    base,pin,flag=validate(dtb,live,config)
    check(src.read_bytes()==(here/'ctc_slot.c').read_bytes(),'compiled board source')
    text=src.read_text()
    logic=text[text.index('static int ctc_slot_sample'):text.index('static const struct of_device_id')]
    out.mkdir()
    (out/'slot_logic.h').write_text(logic)
    ref=expected(base,pin)
    result=dict(dt=sha(dtb.read_bytes()),profile=sha(live.read_bytes()),driver=sha(src.read_bytes()),logic=sha(logic.encode()),base=base,pin=pin,flags=flag)
    for prefix,plat,arch,bits in [(lab.parent/'cross','arm-linux-gnueabi','arm',32),(lab/'sysroot','aarch64-linux-gnu','aarch64',64)]:
        cc=prefix/'usr/bin'/(plat+'-gcc')
        qemu=lab.parent/'cross/usr/bin'/('qemu-'+arch+'-static')
        exe=out/arch
        sp.run([cc,'-std=gnu11','-Werror','-Wall','-static','-O2','-I',out,here/'slot_cases.c','-o',exe],check=True)
        proc=sp.run([qemu,exe,str(base),str(pin),str(flag)],stdout=sp.PIPE,stderr=sp.PIPE,timeout=15)
        print(arch,proc.stderr.decode().strip(),flush=True)
        values={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',proc.stderr.decode())}
        check(proc.returncode==0 and proc.stdout==ref and values==dict(bits=bits,valid=64,repeated=2048,unavailable=48),arch)
        (out/(arch+'.txt')).write_bytes(proc.stdout)
        result[arch]=dict(**values,sha256=sha(proc.stdout),executable=sha(exe.read_bytes()))
    (out/'cases.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    print('PASS',len(ref),'identical output bytes',base,'+',pin,'=',base+pin)

if __name__=='__main__':main(*[Path(p).resolve() for p in sys.argv[1:]])
