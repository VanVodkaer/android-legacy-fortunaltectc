#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read-only comparison of Samsung Rev11 FDT bindings and compiled OF tables."""
import argparse,collections,hashlib,json,os,struct,re
from pathlib import Path
def check(ok,what):
    if not ok:raise ValueError(what)
def sha(data):return hashlib.sha256(data).hexdigest()
def cstring(b,i=0):return b[i:b.index(b'\0',i)].decode('ascii')
def strings(b):return [q.decode('ascii') for q in b.strip(b'\0').split(b'\0') if q]
def cells(b):return list(struct.unpack('>'+'I'*(len(b)//4),b))
def join(parent,name):return parent.rstrip('/')+'/'+name
def parse(b):
    magic,total,table,names,rsv,version,compat,cpu,nsize,tsize=struct.unpack_from('>10I',b)
    check(magic==0xd00dfeed and total==len(b) and version>=17 and table+tsize<=total and names+nsize<=total,'FDT header')
    pos=table
    stack=[];nodes={}
    while pos<table+tsize:
        op,=struct.unpack_from('>I',b,pos);pos+=4
        if op==1:
            n=cstring(b,pos);pos+=len(n)+1
            name=join(stack[-1] if stack else '/',n)
            check(name not in nodes and not '/' in n,name)
            stack.append(name);nodes[name]={}
        elif op==2:stack.pop()
        elif op==3:
            size,key=struct.unpack_from('>2I',b,pos);pos+=8
            k=cstring(b,names+key)
            check(k not in nodes[stack[-1]],k)
            nodes[stack[-1]][k]=b[pos:pos+size];pos+=size
        elif op==4:pass
        elif op==9:
            check(not stack,'FDT nesting');return nodes
        else:raise ValueError(op)
        pos=(pos+3)&~3
    raise ValueError('FDT end')
def of_matches(elf):
    b=elf.read_bytes();e64=b[4]==2
    check(b[:4]==b'\x7fELF' and b[5]==1 and struct.unpack_from('<H',b,18)[0]==(183 if e64 else 40),'ARM ELF')
    unit=200 if e64 else 196
    if e64:
        start,=struct.unpack_from('<Q',b,40);fields='<IIQQQQIIQQ'
    else:
        start,=struct.unpack_from('<I',b,32);fields='<IIIIIIIIII'
    slen,num,si=struct.unpack_from('<HHH',b,58 if e64 else 46)
    sections=[struct.unpack_from(fields,b,start+i*slen) for i in range(num)]
    s=next(s for s in sections if s[1]==2)
    st=sections[s[6]][4]
    found=collections.defaultdict(set)
    for pos in range(s[4],s[4]+s[5],s[9]):
        if e64:n,info,_,section,addr,size=struct.unpack_from('<IBBHQQ',b,pos)
        else:n,addr,size,info,_,section=struct.unpack_from('<IIIBBH',b,pos)
        if info&15!=1 or size<unit or size%unit or not 0<section<num:continue
        _,typ,_,base,off,secbytes,*_=sections[section]
        if typ!=1 or not base<=addr<=base+secbytes-size:continue
        p=addr-base+off
        for i in range(p,p+size,unit):
            # An OF entry is char[32] name, char[32] type, char[128]
            # compatible, const void *data. Require zero-filled string tails.
            a=b[i+64:i+192]
            if not re.fullmatch(rb'[A-Za-z0-9._+/@#-]+(?:,[A-Za-z0-9._+/@#,-]+)?\x00+',a):continue
            if not re.fullmatch(rb'[A-Za-z0-9._+/@#,-]*\x00+',b[i:i+32]) or not re.fullmatch(rb'[A-Za-z0-9._+/@#,-]*\x00+',b[i+32:i+64]):continue
            found[cstring(a)].add(cstring(b,st+n))
    return {k:sorted(v) for k,v in found.items()}
def enabled(n,nodes):
    while n:
        status=nodes[n].get('status',b'okay\0')
        if cstring(status) not in ('ok','okay'):return False
        n=n.rpartition('/')[0]
    return True
def report(dt,old,new):
    nodes=parse(dt)
    maps=[of_matches(f) for f in (old,new)]
    rows=[]
    for path,p in nodes.items():
        if 'compatible' not in p or not enabled(path,nodes):continue
        types=strings(p['compatible'])
        tables=[{k:x[k] for k in types if k in x} for x in maps]
        rows.append(dict(path=path,compatible=types,arm=tables[0],arm64=tables[1]))
    lost=[r for r in rows if r['arm'] and not r['arm64']]
    added=[r for r in rows if r['arm64'] and not r['arm']]
    hw={k:cells(nodes['/'][k]) for k in ['qcom,msm-id','qcom,board-id']}
    hw['model']=cstring(nodes['/']['model'])
    hw['cpu_methods']=[cstring(nodes['/cpus/cpu@'+str(i)]['enable-method']) for i in range(4)]
    hw['template_ram']=cells(nodes['/memory']['reg'])
    hw['carveouts']=[(n,cells(p['reg'])) for n,p in nodes.items() if 'linux,reserve-contiguous-region' in p]
    hw['framebuffer']=[(n,cells(p['qcom,memblock-reserve'])) for n,p in nodes.items() if 'qcom,memblock-reserve' in p]
    check(hw['qcom,msm-id']==[206,0] and hw['qcom,board-id']==[0xce08ff01,11] and hw['model']=='Samsung FORTUNA PROJECT Rev11','Rev11 hardware')
    check(hw['cpu_methods']==['qcom,arm-cortex-acc']*4 and len(hw['carveouts'])==7 and len(hw['framebuffer'])==1 and hw['framebuffer'][0][1]==[0x83200000,0xfa0000],'Rev11 memory')
    return dict(dtb_sha256=sha(dt),hardware=hw,elf_sha256=[sha(p.read_bytes()) for p in (old,new)],nodes=len(nodes),active_compatible=len(rows),compiled_arm=sum(bool(r['arm']) for r in rows),compiled_arm64=sum(bool(r['arm64']) for r in rows),lost=lost,added=added,rows=rows)
def main():
    a=argparse.ArgumentParser();a.add_argument('dtb',type=Path);a.add_argument('arm',type=Path);a.add_argument('arm64',type=Path);a.add_argument('output',type=Path);a.add_argument('--hw1-boot',type=Path)
    args=a.parse_args()
    dt=args.dtb.read_bytes()
    check(sha(dt)=='0990a71cf88727fcbb03cce94463252c84194bff8f494eb958922919e15b6c1a','DTB hash')
    r=report(dt,args.arm,args.arm64)
    if args.hw1_boot:
        b=args.hw1_boot.read_bytes()
        check(sha(b)=='1e5f0b3ab787936d43b7d952a78f6c714a91693edf069e8964850429dc7291d6' and b.count(dt)==1,'HW1 match')
        r['hw1']=dict(sha256=sha(b),dtb_offset=b.index(dt))
    args.output.write_text(json.dumps(r,indent=2,sort_keys=True)+'\n')
    print('Nodes',r['nodes'],'active with compatible',r['active_compatible'],'compiled matches',r['compiled_arm'],r['compiled_arm64'],'lost',len(r['lost']),'added',len(r['added']))
    print('Diff:',[x['compatible'][0] for x in r['lost']][:24])
if __name__=='__main__':main()

