# SPDX-License-Identifier: GPL-2.0-only
"""Cross-check the HW1 driver sample against both unwrapped Linux payloads. No USB."""
from pathlib import Path
import collections,gzip,hashlib,importlib.util,json,lzma,os,struct,sys,zipfile
def need(v,label):
    if not v:raise ValueError(label)
def read(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def parser(lab):
    src=lab/'Native64-IO2/Source/abi_rev11/board.py'
    need(sha(src)=='0213c32c9c3d2ed644452dd27310811bab35b5ce1d800d8a1e7f6d4d8c210e40','DT parser')
    meta=importlib.util.spec_from_file_location('ctc_board_table',src)
    m=importlib.util.module_from_spec(meta)
    meta.loader.exec_module(m)
    return m
def payloads(root,arm64):
    c3=root/'SM-G5309W-12L-C3-Lab'
    info=read(c3/'Verification/full.json')
    zip_path=c3/'Packages'/info['zip']
    need(zip_path.parent==c3/'Packages' and not zip_path.is_symlink() and sha(zip_path)==info['sha256'],'package')
    with zipfile.ZipFile(zip_path) as z:
        need(z.getinfo('boot.img').file_size==6903824,'legacy boot')
        b=z.read('boot.img')
    need(digest(b)=='b8a6c993d0b52aa111c28e3d9046e170a8885d3e28900cc0e1f092b893c4aa64','32-bit boot')
    f=struct.unpack_from('<10I',b,8)
    k=b[2048:2048+f[0]]
    need(digest(k)=='5b1215d3dedd46f994d40f74471d9e2a2a7285fba4a95083600abd445dff01bb','ARM32 kernel')
    x=lzma.LZMADecompressor(memlimit=67108864)
    im=x.decompress(k[13980:],max_length=24*1024**2)
    need(x.eof and digest(im)=='fe5049b8a23705e52c87ecf649782677ea22fda3b644c7f66b84818a61234d72','ARM32 kernel bytes')
    q=2048+sum((f[n]+2047)//2048*2048 for n in [0,2,4])
    dt=b[q+2048:q+f[8]]
    need(digest(dt)=='73bd0f427dc8c937460ddbc4495eb1762d5a5c56c5b0b2d4466e53b6d87fb34b','C3 DT')
    need(sha(arm64)=='467dd280d3fde1fedef5ff41fbcadd83ac0b5329b18d61fc3e27db2e0edf5aab','patched board payload')
    im64=gzip.decompress(arm64.read_bytes())
    need(digest(im64)=='81a77408661ae7840549b726e812b1b914740304dcbbe0a116ca6c6840a87919' and im64[56:60]==b'ARM\x64','AArch64 kernel bytes')
    return {32:im,64:im64},dt[:int.from_bytes(dt[4:8],'big')]
def entry(data,offset,tag,mode,width):
    # struct of_device_id { char name[32], type[32], compatible[128]; const void *data; };
    check=tag.encode('ascii')
    size=192+width
    if offset<0 or offset%width or offset+size>len(data):return False
    if mode=='name':
        return len(check)<32 and data[offset:offset+size*2]==check.ljust(2*size,b'\0')
    if mode!='compatible' or not 0<len(check)<128:return False
    return data[offset:offset+192]==bytes(64)+check.ljust(128,b'\0')
def find(data,tag,mode,width):
    result=[]
    term=tag.encode('ascii')+b'\0'
    p=data.find(term)
    while p>=0:
        off=p-(64 if mode=='compatible' else 0)
        if entry(data,off,tag,mode,width):result.append(off)
        p=data.find(term,p+1)
    return result
def review(root,live,board64):
    lab=root/'SM-G5309W-Lab'
    dtm=parser(lab)
    images,dt=payloads(root,board64)
    ref=(lab/'Native64-Rev11/Evidence/ctc-rev11.dtb').read_bytes()
    need(digest(ref)=='0990a71cf88727fcbb03cce94463252c84194bff8f494eb958922919e15b6c1a','Rev11 reference')
    trees=[dtm.parse(b) for b in (ref,dt)]
    need(sha(live)=='db3afd213862653fb92d469903d4c11f203d87c9d0666ae0610c617d0c7e00fb','archived observations')
    src=read(live)['rows']
    previous={r['path']:r for r in read(lab/'Native64-12L-Core/Evidence/Board/board.json')['rows']}
    need(len(src)==len(set(i['node'] for i in src))==267,'device nodes')
    tables={};results=[];modes=collections.Counter()
    for item in src:
        path,ids=item['node'],item['ids']
        for tree in trees:
            need(path in tree and dtm.enabled(path,tree) and dtm.strings(tree[path]['compatible'])==ids,path)
        prev=previous[path]
        need(ids==prev['compatible'],'baseline DT')
        if path=='/soc/qcom,iommu-domains':
            need(item['bound']=='iommu_domains' and not prev['arm'] and not prev['arm64'],'IOMMU rule')
            mode='name'
            usable=[path.split('/')[-1]]
        else:
            mode='compatible'
            usable=[s for s in ids if prev['arm'].get(s) and prev['arm64'].get(s)]
        need(usable,path+' missing legacy driver match')
        for tag in usable:
            token=mode+' '+tag
            if token not in tables:
                tables[token]={str(bits):find(data,tag,mode,bits//8) for bits,data in images.items()}
            if all(tables[token].values()):break
        need(all(tables[token].values()),'missing raw entry '+path)
        modes[mode]+=1
        results.append(dict(node=path,driver=item['bound'],source=item['bus'],matched=token))
    need(modes=={'name':1,'compatible':266},'match modes')
    for bits,offset in ((32,19427348),(64,16324144)):
        need(tables['name qcom,iommu-domains'][str(bits)]==[offset],'driver match by name')
    bad=0
    for token,arms in tables.items():
        mode,tag=token.split(' ',1)
        for arch,offsets in arms.items():
            width=int(arch)//8
            for pos in offsets:
                record=bytearray(images[int(arch)][pos:pos+2*(192+width)])
                need(entry(record,0,tag,mode,width),tag)
                record[0 if mode=='name' else 64]^=1
                need(not entry(record,0,tag,mode,width),'negative control')
                bad+=1
    return dict(confirmed_binding_source='Android 11 HW1 only',native_boot=False,driver_functionality_inferred=False,
        bindings=len(results),driver_names=len({i['bound'] for i in src}),matched_via=dict(modes),
        buses=dict(collections.Counter(i['bus'] for i in src)),records=tables,components=results,
        invalid_fixture_cases=bad,arm32_dtb=digest(dt),hw1_dtb=digest(ref),images={str(n):digest(b) for n,b in images.items()})
if __name__=='__main__':
    p=Path(sys.argv[3])
    v=review(Path(sys.argv[1]),Path(sys.argv[2]),p/'BoardOnly/kernel-aarch64.gz')
    with (p/'Evidence/matches.json').open('x',encoding='utf8') as f:json.dump(v,f,indent=2,sort_keys=True);f.write('\n')
    print('PASS',v['bindings'],v['driver_names'],v['matched_via'],v['invalid_fixture_cases'])
