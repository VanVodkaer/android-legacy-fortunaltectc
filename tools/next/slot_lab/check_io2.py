#!/usr/bin/env python3
"""Validate the standalone offline IO2 evidence. Never connects to ADB or boots software."""
from pathlib import Path
import sys,gzip,json,hashlib
sys.dont_write_bytecode=True
base=Path(__file__).resolve().parent
e=base/'Evidence'
s=base/'Source'
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def read(n):return json.loads((e/n).read_bytes())
def main():
    files=set()
    for row in (base/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        h,n=row.split('  ',1);p=base/n
        require(n not in files and p.resolve().is_relative_to(base) and not p.is_symlink() and p.is_file(),n)
        require(sha(p)==h,n)
        files.add(n)
    require(files=={p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file() and p.name!='SHA256SUMS.txt'},'inventory')
    sys.path.insert(0,str(s/'slot_lab'))
    from run_cases import validate,expected
    build=read('first.json')
    require(build==read('second.json')==json.loads((s/'slot_lab/reference.json').read_bytes()),'build identity')
    for k,h in build['base'].items():require(sha(s/'IO1'/k)==h,k)
    sums=build['build']
    gz=base/'BoardOnly/Rev11-IO2-kernel.gz'
    require(sha(gz)==sums['arch/arm64/boot/Image.gz']=='9a846101c04a501eb98dcf264ae5367b3429fd4523f0ab4be4bd0f3b8cd2b469','arm64 kernel')
    with gzip.open(gz,'rb') as f:raw=f.read(32*1024**2)
    require(hashlib.sha256(raw).hexdigest()==sums['arch/arm64/boot/Image'] and raw[56:60]==b'ARM\x64','Image')
    require(all(n in raw for n in (b'-ctc64-rev11-io2',b'ctc-slot-config',b'samsung,sim-slot',b'low-is-dual')),'compiled slot logic')
    require(sha(e/'io2.config')==sums['.config'] and 'CONFIG_CTC_DT_SIMSLOT=y' in (e/'io2.config').read_text().splitlines(),'config')
    old=e/'arm.config';live=e/'profile.json';dt=e/'ctc-rev11.dtb'
    basepin,pin,flag=validate(dt,live,old)
    require((basepin,pin,flag)==(902,106,1),'hardware metadata')
    board=read('board.json');rows=board['rows']
    require((board['nodes'],len(rows),board['active_compatible'])==(893,352,352),'nodes')
    require(board['elf_sha256'][1]==sums['vmlinux'] and board['dtb_sha256']==sha(dt),'compiled ELF')
    require(board['hw1']['sha256']=='1e5f0b3ab787936d43b7d952a78f6c714a91693edf069e8964850429dc7291d6','HW1')
    require(sum(bool(r['arm']) for r in rows)==274 and sum(bool(r['arm64']) for r in rows)==276 and not any(r['arm'] and not r['arm64'] for r in rows),'bindings')
    slot,=[r for r in rows if r['path']=='/soc/samsung,simslot']
    require(slot['arm64']=={'simslot':['ctc_slot_match']} and not slot['arm'],'slot')
    t=read('cases.json')
    code=s/'slot_lab/ctc_slot.c'
    require(t['driver']==build['files']['ctc_slot.c']==sha(code) and t['profile']==sha(live) and t['dt']==sha(dt),'test inputs')
    txt=code.read_text()
    require(hashlib.sha256(txt[txt.index('static int ctc_slot_sample'):txt.index('static const struct of_device_id')].encode()).hexdigest()==t['logic'],'extracted logic')
    for arch,bits in [('arm',32),('aarch64',64)]:
        q=t[arch]
        require((q['bits'],q['valid'],q['repeated'],q['unavailable'])==(bits,64,2048,48),arch)
        v=e/(arch+'.txt')
        require(v.read_bytes()==expected(basepin,pin) and sha(v)==q['sha256'],arch)
    config={'32':sha(old),'64':sums['.config']}
    a=read('abi.json')
    left,right=a['values']['32'],a['values']['64']
    native={k:(left[k],right[k]) for k in left if k.startswith('native_')}
    require(native==dict(native_buf=(68,88),native_cfg=(16,24),native_event=(48,64),native_list=(24,40),
                         native_overlay=(720,776),native_plane=(60,64),native_ptr=(4,8),native_queue=(80,104)),'native width control')
    require(a['configs']==config and a['compared']==a['equal']==len(left.keys()-native.keys())==126 and not a['different'],'ISP')
    require(left.keys()==right.keys() and all(left[k]==right[k] for k in left if k not in native),'ISP values')
    for k,v in a['vectors'].items():
        for bits in config:require(sha(e/'Vectors'/(k+bits+'.vector'))==v['sha256'],k)
    groups=read('layout.json')
    require(len(groups)==16 and sum(g['matching'] for g in groups.values())==1055,'interfaces')
    for k,g in groups.items():
        p=g['profiles']
        require(not g['differences'] and len(p['32']['values'])==g['matching']==g['count'] and p['32']['values']==p['64']['values'],k)
        for bits in config:require(p[bits]['config_sha256']==config[bits],k)
    transport=read('wire.json')
    require(set(transport)=={'ion','mixer','codec','fb','event'},'wire profiles')
    for k,w in transport.items():
        require(w['records']==w['matching_records']==256 and not w['differing_byte_positions'],k)
        require(w['arms']['32']['sha256']==w['arms']['64']['sha256'],k)
        for bits in config:
            desc=w['arms'][bits];v=e/'Vectors'/(k+bits+'.vector')
            require(desc['config']==config[bits] and sha(v)==desc['sha256'] and v.stat().st_size==desc['bytes']==256*desc['record_bytes'],k)
    print('PASS',len(files),'files | two builds | GPIO metadata | slot logic 64+48 per ABI | 1055 layouts | 1280 records | 126 ISP/MDP checks')
if __name__=='__main__':main()
