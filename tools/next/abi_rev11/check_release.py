#!/usr/bin/env python3
"""Offline verification of the build products and archived test data. Does not start a virtual machine."""
from pathlib import Path
import hashlib, gzip, json, struct
root=Path(__file__).resolve().parent
def require(x,msg):
    if not x:raise ValueError(msg)
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def obj(n):return json.loads((root/'Evidence'/n).read_bytes())
def validate():
    files=set()
    for l in (root/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        h,n=l.split('  ',1)
        f=root/n
        require(n not in files and not f.is_symlink() and f.resolve().is_relative_to(root) and f.is_file(),n)
        require(sha(f)==h,n)
        files.add(n)
    require(files=={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and p.name!='SHA256SUMS.txt'},'inventory mismatch')
    gz=root/'BoardOnly/Rev11-IO1-kernel.gz'
    require(sha(gz)=='b3e40729182c262de7246044a3c03a315a372a014824f670670e4de7d63bf913','kernel')
    with gzip.open(gz,'rb') as f: image=f.read(32*1024**2)
    require(image[56:60]==b'ARM\x64' and hashlib.sha256(image).hexdigest()=='9cad76788e1f0375751ab69935813e23bd2c43c8319b0e3d2ecbfafbc8114cc8','Image')
    require(b'-ctc64-rev11-io1' in image,'local version')
    fp=obj('build.json')
    require(fp['first']==fp['second'] and fp['first']['Image.gz']==sha(gz) and fp['first']['vmlinux']=='098afb63d9c0a9d7decc55159e47b641396baecf5897c39e988b2bf0eaa4ea9f','rebuild')
    a=obj('original.json');b=obj('io1.json')
    require(len(a)==len(b)==16 and a.keys()==b.keys(),'groups')
    for rev,n,bad in [(a,1041,6),(b,1055,0)]:
        total=0;issues=0
        for part,row in rev.items():
            A=row['profiles']['32']['values'];B=row['profiles']['64']['values']
            require(A.keys()==B.keys() and len(A)==row['count'],part)
            delta={k:[A[k],B[k]] for k in A if A[k]!=B[k]}
            require(row['differences']==delta and len(A)-len(delta)==row['matching'],part)
            total+=len(A);issues+=len(delta)
        require((total,issues)==(n,bad),(total,issues))
    for part,row in a.items():
        A=row['profiles']['32']['values'];B=b[part]['profiles']['32']['values']
        require(all(B[k]==v for k,v in A.items()),'baseline drift')
    require(b['vidc']['profiles']['64']['values']['V4L2_CID_MPEG_VIDC_VIDEO_PRIORITY']==0x992049,'VIDC')
    for stage in ['original','io1']:
        report=obj(stage+'-vectors.json')
        count=0
        for k,z in report.items():
            v=[]
            for bits in ['32','64']:
                e=root/('Evidence/'+stage+'/'+k+bits+'.vector')
                desc=z['arms'][bits]
                require(sha(e)==desc['sha256'] and e.stat().st_size==desc['bytes']==256*desc['record_bytes'],k)
                v.append(e.read_bytes())
            width=len(v[0])//256
            diff=[i for i,(x,y) in enumerate(zip(*v)) if x!=y]
            fields=sorted({i%width for i in diff})
            require(z['records']==256 and z['matching_records']==256-len({i//width for i in diff}) and fields==z['differing_byte_positions'],k)
            require(fields==(list(range(60,66)) if (stage=='original' and k=='fb') else []),k)
            if stage=='io1':
                require(v[0]==(root/('Evidence/original/'+k+'32.vector')).read_bytes(),k)
            count+=z['matching_records']
        require(count==(1024 if stage=='original' else 1280),stage)
    board=obj('board.json')
    require(board['active_compatible']==352 and board['compiled_arm']==274 and board['compiled_arm64']==275 and not board['lost'],'OF')
    abi=obj('abi.json')
    require(abi['compared']==abi['equal']==126 and not abi['different'],'regression')
    for k,v in abi['vectors'].items():
        for bits in ['32','64']:require(sha(root/f'Evidence/{k}{bits}.vector')==v['sha256'],k)
    print('PASS',len(files),'files | ARM64 Image | 1055 ABI entries | 1280 records | ISP/MDP regression 126 | no device access')
if __name__=='__main__':validate()
