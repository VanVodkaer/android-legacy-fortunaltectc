"""Generate a QEMU-only hardware description, with a boot-time entropy refresh by QEMU."""
from tree import *
from boot import Q,K
def make(n):
    check(re.fullmatch('[0-9]{2}',n),'index')
    t=W/('virt_tree'+n)
    t.mkdir()
    q=env("LHOST")/'usr/bin/qemu-system-arm'
    k=r3/'virt03/zImage'
    check(sha(q)==Q and sha(k)==K,'guest runtime')
    dt=t/'layout.dtb'
    args=[q,'-L',env('LHOST')/'usr/share/qemu','-nodefaults','-no-user-config','-nic','none','-display','none',
          '-serial','stdio','-monitor','none','-no-reboot','-machine','virt,gic-version=2,highmem=off,dumpdtb='+str(dt),'-cpu','max',
          '-smp','4','-m','1024M','-kernel',k,'-global','virtio-mmio.force-legacy=true','-accel','tcg,thread=multi']
    # Only dump the device tree. No drives attached.
    sp.run(args,stdin=sp.DEVNULL,check=True,timeout=18)
    rec=configure(dt,'vm')
    (t/'tree.json').write_text(json.dumps(rec,indent=2)+'\n')
    print(rec['size'],rec['sha256'])
if __name__=='__main__':make(sys.argv[1])
