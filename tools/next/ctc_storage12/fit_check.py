"""Verify the new Linux kernel fits the tested boot format in memory only. No installer or image output."""
from kernel import *
sys.path.insert(0,str(HERE.parents[1]))
from bootimage import read_image,android_id,pad,HDR,FOOT,BOOT

def check_one(source,kernel,original):
    h,parts,cmd,tail=read_image(source)
    need=lambda a:hashlib.sha256(a).hexdigest()
    check(tail==FOOT and not parts[2] and h[8]==2048 and len(pad(parts[0]))==len(pad(kernel)),'boot page extent')
    check(parts[0]==original and kernel!=original and len(kernel)-len(original)==176,'kernel length')
    slots=[kernel,*parts[1:]]
    new=list(h);new[1]=len(kernel);new[13]=android_id(slots)+h[13][20:]
    candidate=HDR.pack(*new)+source[HDR.size:2048]+b''.join(pad(b) for b in slots)+tail
    hs,now,args,foot=read_image(candidate)
    edge=2048+len(pad(kernel))
    check(len(candidate)==len(source)==6481936 and len(candidate)<BOOT and
          now==slots and tuple(new)==hs and args==cmd and foot==tail and source[edge:]==candidate[edge:],'rest unchanged')
    check([i for i in range(len(h)) if h[i]!=hs[i]]==[1,13],'header')
    check(need(now[3])=='1842f291a4e6f9a7a3934041b851db7c054eeff67469a572896852c4d1671395','DT')
    return dict(old=need(source),new=need(candidate),new_kernel=need(kernel),kernel_delta=len(kernel)-len(original),
                size=len(candidate),unchanged_ramdisk=need(now[1]),unchanged_dt=need(now[3]),unchanged_cmdline=True,
                unchanged_from_offset=edge,profile='ACL kernel only; original session 2 ramdisk and system',
                phone_tested=False,stored_image=False,installer=False)
def go():
    work=Path(os.environ['TST'])
    source=work.parent/'pair05.bin'
    before=Path(os.environ['M12'])/'bkernel01/zImage'
    check(sha(source)=='69261c9b9398b36e53f2f3f4d642ecc43c6b3eb3f8ddeb7136730788188504fd','baseline')
    check(sha(before)=='586813a5cc60f62c7f5137beb5ef8b2b9b4664a7b93555f784bb569f26a36aa5','original')
    rows=[]
    for n in ('board01','board02'):
        build=work/n
        check(sha(build/'zImage')=='6933566619708a9e866438aeb0e1f389c0ee1af2ad4cd128be25eebead579295','kernel identity')
        for name in ('report.json','build.json','config.patch','config','Image','System.map'):
            check(sha(build/name)==sha(work/'board01'/name),'reproduction '+name)
        rows.append(check_one(source.read_bytes(),(build/'zImage').read_bytes(),before.read_bytes()))
    check(rows[0]==rows[1],'reproduction')
    with (work/'fit.json').open('x') as f:json.dump(dict(identical_builds=len(rows),**rows[0]),f,indent=2,sort_keys=True);f.write('\n')
    print('Both full kernel builds match. Same page count and exact device tree, no boot files generated.')
if __name__=='__main__':go()
