#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise ordinary wire conversions only. No device nodes, ioctls or applications."""
from pathlib import Path
import sys,os,re,hashlib,json,argparse
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from abi import Kit,check,sha
from peripheral import matrix
parts={
    'fb':('fb_fix_screeninfo',['do_fscreeninfo_to_user']),
    'ion':('ion_allocation_data',['compat_get_ion_allocation_data','compat_put_ion_allocation_data']),
    'codec':('v4l2_plane',['get_v4l2_plane32','put_v4l2_plane32']),
    'event':('input_event',['input_event_to_user','input_event_from_user']),
    'mixer':('snd_ctl_elem_value',['copy_ctl_value_to_user'])
}
adapters=r'''
/* These copies operate between local C objects only. No user address spaces. */
#undef copy_to_user
#undef copy_from_user
#undef copy_in_user
#undef put_user
#undef get_user
#define copy_to_user(dst,src,n) (memcpy((dst),(src),(n)),0)
#define copy_from_user(dst,src,n) (memcpy((dst),(src),(n)),0)
#define copy_in_user(dst,src,n) (memcpy((dst),(src),(n)),0)
#define put_user(v,p) ((*(p)=(v)),0)
#define get_user(v,p) (((v)=*(p)),0)
#undef INPUT_COMPAT_TEST
#define INPUT_COMPAT_TEST 1
#undef COMPAT_USE_64BIT_TIME
#define COMPAT_USE_64BIT_TIME 0
'''
def exactly(code,name):
    pattern=r'^(?:static\s+)?int '+name+r'[(][^;{]+?\n\{.*?\n\}'
    match=re.findall(pattern,code,re.S|re.M)
    check(len(match)==1,'function '+name)
    return match[0]
def run(d,arm,a64,tc,baseline):
    top=Path(os.environ['TOP'])
    d=d.absolute();d.mkdir()
    generated={}
    for bits,output,cc,pref in [(32,arm,top/'toolchain/bin/arm-linux-androideabi-gcc-4.9.x',top/'toolchain/bin/arm-linux-androideabi-'),
       (64,a64,tc/'real-aarch64-linux-android-gcc',tc/'aarch64-linux-androidkernel-')]:
        kit=Kit(bits,output,cc,pref,d)
        for label,(struct,functions) in parts.items():
            unit,fields=matrix(label,bits,not baseline)
            source=(output/'../tree'/(unit+'.c')).resolve()
            text=source.read_text()
            if label=='mixer':text=(source.parent/'control_compat.c').read_text()
            if label=='event' and bits==64:text=text.split('#ifdef CONFIG_COMPAT\n',1)[1].split('\n#else',1)[0]
            measure={struct+'.size':fields[struct+'.size']}
            item=generated.setdefault(label,{'functions':{},'records':256,'arms':{}})
            extra='#define CTC_TEST_'+label.upper()+' 1\n'
            if bits==64:
                extra+=adapters
                for n in functions:
                    f=exactly(text,n)
                    item['functions'][n]=hashlib.sha256(f.encode()).hexdigest()
                    extra+='\n'+f.replace('int '+n+'(', 'int ctc_'+n+'(',1)+'\n'
            extra+='\n'+(here/'transport.c').read_text()
            vals=kit.measure(unit,label,measure,extra)
            data=kit.execute(label)
            record_size=vals[struct+'.size']
            check(len(data)==256*record_size,(label,record_size,len(data)))
            item['arms'][str(bits)]=dict(sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),
                   record_bytes=record_size,source=unit,config=sha(output/'.config'))
    for label,row in generated.items():
        vectors=[(d/(label+str(b)+'.vector')).read_bytes() for b in (32,64)]
        stride=row['arms']['32']['record_bytes']
        check(len(vectors[0])==len(vectors[1]),label)
        fields={i%stride for i,(a,b) in enumerate(zip(*vectors)) if a!=b}
        bad={i//stride for i,(a,b) in enumerate(zip(*vectors)) if a!=b}
        row['differing_byte_positions']=sorted(fields)
        row['matching_records']=256-len(bad)
        print(label,row['matching_records'],'/256',len(vectors[0]),sorted(fields)[:8],flush=True)
    (d/'vectors.json').write_text(json.dumps(generated,indent=2,sort_keys=True)+'\n')
    diff={k:v['differing_byte_positions'] for k,v in generated.items() if v['matching_records']!=256}
    if baseline:check(set(diff)=={'fb'} and all(60<=x<66 for x in diff['fb']),diff)
    else:check(not diff,diff)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    lab=Path(os.environ['LAB'])/'native64'
    p.add_argument('dest',type=Path)
    p.add_argument('--arm',type=Path,default=Path(os.environ['TOP'])/'build/r115/primary05/out')
    p.add_argument('--a64',type=Path,default=lab/'io01/build/out')
    p.add_argument('--tc',type=Path,default=lab/'cc03/bin')
    p.add_argument('--baseline',action='store_true')
    a=p.parse_args()
    run(a.dest,a.arm.resolve(),a.a64.resolve(),a.tc.resolve(),a.baseline)
