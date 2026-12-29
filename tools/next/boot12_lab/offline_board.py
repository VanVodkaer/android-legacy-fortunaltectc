"""Build and check a lab-only paired draft. Never connects to or modifies any device."""
from disks import *
from initrd import parse,pad as align
from first import hash_init
from bootimage import read_image,BOOT,HDR,FOOT,pad,android_id
from tree import configure
from preview import source
import re
base_boot='7c5761f3aa9b04631badbb179edb7995f5a77822c9a2a329dc46fcba4888f0c4'
qcdt='76f92de7d50d0b707777a232f7f1a4eb0df7eaaee2261b27faf8b21f0fa93baa'
profiles={
    '01':('02','11','board_preview','9b8ac6f74f3e88e651087a480481587e477df0c136ee6efeaf86f15284d17e80',
        '2a4c8a4ae94d8cf3adca028d3ecbe9eed937abc053d30db5520be926d51416ab'),
    '02':('03','14','fixed_board','7ab9e4bfab1d01247947a9183505cd84809b258a6f0e5894c96f2eeb538a9e84',
        'fea6fe968bfb7dcc7386d5240457b96358e315a43933362856f8d92890140064'),
    '03':('04','16','clean_board','3482b6503b254bf501da75fc02ad90f960a6dd5add0183a7b9386a254d656b93',
        '6afb25868eafe5f9934d15008a52bbdaccc1b3895673b845268c72ad42a8e037'),
    '04':('04','18','media_board','b541b5180b68ede8eee597cacc67a9ab4d5253bd2eab3aa4fcdb13b0bb8222ec',
        '6afb25868eafe5f9934d15008a52bbdaccc1b3895673b845268c72ad42a8e037')}
def hx(b):return hashlib.sha256(b).hexdigest()
def build(n):
    check(os.getuid()!=0 and re.fullmatch('[0-9]{2}',n),'offline')
    mount,stage,profile,board_init,disk_digest=profiles[n]
    out=W/('pair'+n)
    out.mkdir()
    base=r3/'image03/lab-only.boot.bin'
    check(sha(base)==base_boot,'R3 board image')
    disk=D/('board-preview'+mount)/'offline.ext4'
    check(sha(disk)==disk_digest,'offline system')
    raw=base.read_bytes()
    h,p,cmd,tail=read_image(raw)
    check(tail==FOOT and h[13][:20]==android_id(p) and hx(p[3])==qcdt and h[8]==2048,'source header')
    check(not p[2] and b'androidboot.selinux=permissive' not in raw[:2048] and
          b'androidboot.hardware=qcom' in raw[:2048] and b'androidboot.bootdevice=7824900.sdhci' in raw[:2048],'cmdline')
    check(hx(p[0])=='10a5cdc2d96e20990ffc95570b6cb06172d3ec634da3cf28b29cd17cbd384212','R3 board kernel')
    image=W/('init'+stage)/'init'
    check(sha(image)==board_init and json.loads((image.parent/'build.json').read_bytes())['profile']==profile,'stage1')
    init=image.read_bytes()
    check(all(s in init for s in (b'/dev/block/mmcblk0p27',b'CTC12-ARM32-CTC-G5309W-HW1-SESSION-1',
          b'G5309WKEU1AOI1',b'ctc12g5309w',disk_digest.encode())) and b'CTC12-ARM32-VM-1' not in init,'board identity')
    from raw_ext4 import Ext4
    mounted=Ext4(disk)
    fs=mounted.read('/system/vendor/etc/fstab.qcom')
    check(fs==(W/('preview'+mount)/'fstab.qcom').read_bytes(),'mount list')
    if profile in ('fixed_board','clean_board','media_board'):
        from limited import bounded
        check(hx(mounted.read('/system/bin/init'))==bounded,'bounded second stage')
        check(b'CTC_TRIAL refuse unexpected logical partition' in init,'static partition policy')
    new=bytearray();stored={}
    for k,header,d in parse(gzip.decompress(p[1])):
        if k=='init':
            check(hx(d)==hash_init,'init source')
            d=init
        if k=='fstab.qcom':
            check(hx(d)==source['/system/vendor/etc/fstab.qcom'],'fstab source')
            d=fs
        stored[k]=d
        new+=header[:54]+b'%08x'%len(d)+header[62:]+d
        new+=b'\0'*(align(len(new))-len(new))
    new+=b'\0'*(-len(new)%256)
    ram=gzip.compress(bytes(new),compresslevel=9,mtime=0)
    check(len(stored)==14 and {k:d for k,_,d in parse(gzip.decompress(ram))}==stored,'ramdisk')
    check(stored['fstab.qcom']==fs and stored['init']==init and b'by-name/userdata' not in fs,'mount agreement')
    dt=out/'layout.dtb'
    with dt.open('xb') as f:f.write(p[3][2048:])
    tree=configure(dt,'offline')
    check(tree['sha256']=='d695166984ec4982d939da3893069e34c167c02c90d05767437dbce64eaa6e45','disk-only DT')
    size=len(p[3])-2048
    check(dt.stat().st_size<=size and int.from_bytes(p[3][32:36],'little')==size,'table size')
    physical_table=p[3][:2048]+dt.read_bytes().ljust(size,b'\0')
    kernel=p[0]
    if profile in ('clean_board','media_board'):
        if profile=='media_board':
            check(b'/dev/ctc12-host/media' in init and b'/dev/ctc12-host/nativetest' not in init,'media root')
            check((W/'init18/init.patch').read_bytes()==(W/'init17/init.patch').read_bytes(),'same stage logic')
        verify=json.loads((W/'run25/result.json').read_text())
        check(verify['passed'] and verify['restart_target']=='recovery' and
              len(verify['clean_without_repair'])==4 and all(verify['clean_without_repair'].values()),'virtual shutdown')
        check(b'ro.build.shutdown_timeout=15\n' in mounted.read('/system/build.prop'),'timeout')
        check(sha(W/'bkernel01/config')==sha(r3/'board03/config')=='32624315ed1f23e854b90a8e635fbd8b59241f639b5d03fa7964e614cc66ba94','config')
        kernel=(W/'bkernel01/zImage').read_bytes()
        check(hx(kernel)=='586813a5cc60f62c7f5137beb5ef8b2b9b4664a7b93555f784bb569f26a36aa5' and
              kernel[36:40]==p[0][36:40] and b'CTC_TRIAL outer read-only result=' in (W/'bkernel01/Image').read_bytes(),'R3 clean kernel')
        check((W/'brecipe01/close-outer.diff').read_text().replace('"mmcblk0"','"vda"')==
              (W/'vrecipe02/close-outer.diff').read_text(),'shutdown parity')
    components=[kernel,ram,p[2],physical_table]
    layout=list(h)
    layout[1]=len(kernel)
    layout[3]=len(ram)
    layout[13]=android_id(components)+h[13][20:]
    result=HDR.pack(*layout)+raw[HDR.size:2048]+b''.join(pad(v) for v in components)+tail
    h2,p2,c2,t2=read_image(result)
    check(len(result)<BOOT and list(h2)==layout and p2==components and c2==cmd and t2==FOOT,'parse')
    fields=[1,3,13] if profile in ('clean_board','media_board') else [3,13]
    check([i for i in range(len(h)) if h[i]!=h2[i]]==fields and h2[13][:20]==android_id(p2),'header changes')
    check(p[3][:2048]==p2[3][:2048] and h[9]==h2[9] and raw[HDR.size:2048]==result[HDR.size:2048],'unchanged header/table')
    dest=out/'offline-only.bin'
    with dest.open('xb') as f:f.write(result)
    check(sha(dest)==hx(result),'local readback')
    report=dict(kind='offline-preview',phone_tested=False,installer=False,cpu_bits=32,os=32,base=base_boot,system=disk_digest,
           boot=sha(dest),header_id=h2[13][:20].hex(),size=len(result),free=BOOT-len(result),kernel=hx(p2[0]),
           ramdisk=hx(ram),init=hx(init),fstab=hx(fs),tree=tree,qcdt=hx(physical_table),qcdt_header_unchanged=True,
           key_confirmation=True,window_seconds=480,physical_mutable_mounts=[],readonly=['/firmware'])
    if profile in ('fixed_board','clean_board','media_board'):
        hw=(env('B')/'slots01/HW1-Install/boot.img').read_bytes()
        check(len(hw)==6512656 and hx(hw)=='1e5f0b3ab787936d43b7d952a78f6c714a91693edf069e8964850429dc7291d6','HW1')
        check(len(result)<=len(hw),'trial image must fit completely inside HW1')
        report.update(stage2=bounded,first_ramdisk_bytes=len(ram),hw1=hx(hw),hw1_length=len(hw),
                      preserves_hw1_tail=len(hw)-len(result),trial_extent=hx(result+hw[len(result):]))
    with (out/'board.json').open('x') as f:json.dump(report,f,indent=2,sort_keys=True)
    print('PASS',report['boot'],report['size'],report['free'])
if __name__=='__main__':build(sys.argv[1])

