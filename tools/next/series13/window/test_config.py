"""Test only the local renderer, parser and temporary disk creation, without starting Android."""
from pathlib import Path
import io,json,sys,tempfile,struct,zlib
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from guest import arguments,modes,check,mount_phase
from frame import png,pixels,compact_frame
def run():
    rgb=b'\x60\x6d\x00'
    payload=b'P6\n544 960\n255\n'+rgb*544*960
    encoded=png(payload)
    assert encoded[:8]==b'\x89PNG\r\n\x1a\n' and tuple(struct.unpack('>II',encoded[16:24]))==(544,960)
    start=encoded.find(b'IDAT')+4
    size=struct.unpack('>I',encoded[start-8:start-4])[0]
    decoded=zlib.decompress(encoded[start:start+size])
    assert decoded[1:4]==b'\x00\x6d\x60'
    tests=2
    for a,b in [(9,10),(4,5),(3,4),(2,3),(3,5),(1,2)]:
        frame=compact_frame(encoded,a,b)
        w,h,p=pixels(frame)
        assert ((544*a+b-1)//b,(960*a+b-1)//b)==(w,h)
        assert bytes(p[:3])==b'\x00\x6d\x60' and bytes(p[-3:])==b'\x00\x6d\x60'
        tests+=2
    for bad in [b'P6\n2 3\n255\n0',b'P7\n2 3\n255\n0',b'P6\n2444 3666\n255\n',b'']:
        try:pixels(bad)
        except ValueError:tests+=1
        else:raise AssertionError('invalid frame')
    if sys.platform=='linux':
        with tempfile.TemporaryDirectory(dir='/dev/shm') as s:
            src=Path(s)
            for name in ('Image','first.gz','vendor.ext4','system.ext4'):(src/name).touch()
            for mode,m in sorted(modes.items()):
                with tempfile.TemporaryDirectory(dir='/dev/shm') as wd:
                    work=Path(wd)
                    args=arguments(src,work,mode)
                    assert args[args.index('-m')+1]==str(m)+'M'
                    assert all(args[args.index(k)+1]=='none' for k in ['-nic','-display','-monitor'])
                    assert args[args.index('-qmp')+1]=='stdio' and '-no-reboot' in args and '-nodefaults' in args
                    assert all(k not in args for k in ('-net','-netdev','-usb','-virtfs','-fsdev','-chardev','-vnc','-spice','-incoming','-hda'))
                    drives=[args[i+1] for i,k in enumerate(args) if k=='-drive']
                    assert len(drives)==4 and sum('readonly=on' in d for d in drives)==2
                    for d,name in zip(drives,('vendor','cache','data','system')):
                        ro=name in ('vendor','system')
                        assert ('id='+name+',') in d and (',readonly=on' in d)==ro
                        assert d.startswith('file='+str((src if ro else work)/(name+'.ext4'))+',')
                    assert (work/'cache.ext4').stat().st_size==256*2**20 and (work/'data.ext4').stat().st_size==3072*2**20
                    assert args[args.index('-accel')+1]=='tcg,thread=multi,tb-size=768'
                    tests+=15
    fail=b'StorageManagerService: Failed to mount volume VolumeInfo{emulated;0}:'
    done=b'StorageManagerService: Mounted volume VolumeInfo{emulated;0}:'
    for blob,stage in ((b'', 'wait'),(fail,'retry'),(done,'ok'),(fail+b'\n'+done,'ok'),
                       (done+b'\n'+fail,'retry'),(done.replace(b';0',b';10'),'wait'),
                       (done.replace(b'emulated',b'public'),'wait'),(done[:-2],'wait')):
        assert mount_phase(blob)=='volume-'+stage
        tests+=1
    print('PASS',sys.platform,tests)
if __name__=='__main__':run()

