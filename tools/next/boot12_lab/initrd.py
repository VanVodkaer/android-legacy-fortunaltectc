"""Repack just the two changed entries in the known ARMv7 QEMU initramfs."""
from disks import *
from first import hash_init
import re
def pad(v):return (v+3)&~3
def parse(raw):
    offset=0
    names=set()
    while True:
        check(raw[offset:offset+6]==b'070701','newc')
        size=int(raw[offset+54:offset+62],16)
        length=int(raw[offset+94:offset+102],16)
        start=offset+110
        fn=raw[start:start+length-1].decode('ascii')
        check(length>1 and raw[start+length-1]==0 and fn not in names and '..' not in fn and not fn.startswith('/'),'name')
        names.add(fn)
        data=pad(start+length)
        check(len(raw)>=data+size,'bounds')
        yield fn,raw[offset:data],raw[data:data+size]
        offset=pad(data+size)
        if fn=='TRAILER!!!':
            check(not any(raw[offset:]),'tail')
            return
def write(n):
    t=W/('init'+n)
    rec=json.loads((t/'build.json').read_text())
    check(rec.get('profile') in (None,'limited','managed','fixed_vm','clean_vm','media_vm'),'virtual first stage only')
    check(re.fullmatch('[0-9]{2}',n) and rec['mode'] in ('guest','labeled','recovery','dtlab','partition') and rec['sha256']==sha(t/'init'),'init')
    original=demo/'first.gz'
    check(sha(original)=='6d0c4db6fca35ba0f4bc58163b89d8281ddb3e8cd999702c9f3a2ed0f796287c','R2 QEMU ramdisk')
    a=gzip.decompress(original.read_bytes())
    result=bytearray()
    old={}
    changes={}
    for fn,header,body in parse(a):
        old[fn]=body
        if fn=='init':
            check(hashlib.sha256(body).hexdigest()==hash_init,'old init')
            body=(t/'init').read_bytes()
        if fn=='fstab.ctcvirt':
            for s,d in [(b'vdb',b'loop6'),(b'vdc',b'loop7')]:
                check(body.count(b'/dev/block/'+s)==1,'entry')
                body=body.replace(b'/dev/block/'+s,b'/dev/block/'+d)
            check(body.count(b'first_stage_mount')==3 and body.count(b'/dev/block/vda')==1,'first stage')
            if rec['mode'] in ('dtlab','partition'):
                body=body.replace(b'/dev/block/vda',b'/dev/block/loop5')
            if rec.get('profile') in ('limited','managed','fixed_vm','clean_vm','media_vm'):
                from limited import fstab
                body=fstab()
        if body!=old[fn]:changes[fn]=body
        result+=header[:54]+b'%08x'%len(body)+header[62:]+body
        result+=b'\0'*(pad(len(result))-len(result))
    check(set(changes)=={'init','fstab.ctcvirt'},'changes')
    result+=b'\0'*(-len(result)%256)
    output=t/'trial.gz'
    with output.open('xb') as out:out.write(gzip.compress(result,compresslevel=9,mtime=0))
    check({k:v for k,_,v in parse(gzip.decompress(output.read_bytes()))}=={**old,**changes},'roundtrip')
    print(output.name,sha(output))
if __name__=='__main__':write(sys.argv[1])
