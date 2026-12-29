"""在无网络的 QEMU 中对照 Python 整数结果测试 APK 的 ARM64 引擎。"""
import json,os,sys,re,time,random,subprocess as sp,hashlib,threading
from pathlib import Path
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(location,tag,mem,limit,embedded=None,count=128):
    d=Path(location).resolve()
    assert re.fullmatch('[a-z0-9-]+',tag) and 72<=mem<=192 and 15<=limit<=700 and 1<=count<=1536
    meta=json.loads((d/'index.json').read_bytes())
    expected=meta["inputs"]
    report=d/(tag+'.json')
    log=d/(tag+'.log')
    assert not report.exists() and not log.exists()
    assert meta['app'] and meta['art'] and all(sha(d/n)==expected[n] for n in ('guest.erofs','Image'))
    qemu=os.environ.get('QEMU_AARCH64','qemu-system-aarch64')
    share=os.environ.get('QEMU_SHARE_DIR','')
    args=[qemu]+(['-L',share] if share else [])
    args+=['-nodefaults','-no-user-config','-display','none','-monitor','none','-serial','stdio','-nic','none','-no-reboot',
           '-machine','virt,gic-version=2,highmem=off','-cpu','cortex-a53','-accel','tcg,thread=single,tb-size=12',
           '-smp','1','-m',str(mem)+'M','-kernel','Image']
    drive=d/'guest.erofs'
    pos=0
    if embedded:
        import zipfile,struct
        drive=Path(embedded).resolve()
        with zipfile.ZipFile(drive) as z,drive.open('rb') as f:
            info=z.getinfo('assets/guest.erofs')
            assert info.compress_type==0 and hashlib.sha256(z.read(info)).hexdigest()==expected['guest.erofs']
            assert hashlib.sha256(z.read('assets/Image')).hexdigest()==expected['Image']
            f.seek(info.header_offset+26)
            one,two=struct.unpack('<HH',f.read(4))
            pos=info.header_offset+30+one+two
    size=meta['bytes']
    assert size==(d/'guest.erofs').stat().st_size and ',' not in str(drive)
    args+=['-blockdev','driver=file,filename='+str(drive)+',node-name=asset,read-only=on',
           '-blockdev','driver=raw,file=asset,node-name=osdisk,read-only=on,offset='+str(pos)+',size='+str(size),
           '-device','virtio-blk-device,drive=osdisk','-append',
           'console=ttyAMA0,115200 root=/dev/vda rootfstype=erofs ro rootwait=12 init=/init loglevel=5 panic=1']
    start=time.monotonic()
    checks=[]
    def command(n,base,v):
        s=str(v) if base=='D' else f'{v:016X}'
        bits=f'{v:064b}'
        reverse=int(bits[::-1],2)
        checks.append((f'{n} {base} {s}',f'OK {n} {v:016X} {v} {v.bit_count()} {v.bit_length()} {reverse:016X}'))
    rng=random.Random(0x5412)
    for v in [0,1,2,255,256,2**31-1,2**31,2**32-1,2**32,2**32+1,2**63-1,2**63,2**64-2,2**64-1]+[rng.getrandbits(64) for _ in range(count)]:
        for b in ('D','H'):command(len(checks)+1,b,v)
    for s in ('D 18446744073709551616','H 10000000000000000','D -1','D 1a','H G','D 0x10','A 5','D +2','H 1 1'):
        n=str(len(checks)+1);checks.append((n+' '+s,'ERR '+n))
    summary=dict(arm64_apk=expected["root/system/app/Weichi/Weichi.apk"],kernel=expected['Image'],
        guest=expected['guest.erofs'],embedded=sha(drive) if embedded else None,offset=pos,ram_mib=mem,
        seed=0x5412,positive=len(checks)-9,invalid=9,limit=limit)
    t0=None;passed=0;shutdown=False;done=False
    with log.open('x') as out,sp.Popen(args,cwd=d,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.STDOUT,bufsize=0) as child:
        timer=threading.Timer(limit,child.terminate)
        timer.daemon=True;timer.start()
        def put(s):child.stdin.write((s+'\n').encode('ascii'))
        try:
            for raw in child.stdout:
                text=raw.decode(errors='replace').strip()
                age=round(time.monotonic()-start,3)
                out.write(str(age)+' '+text+'\n');out.flush()
                if text.startswith('CTC_KERNEL '):
                    assert 'arch=aarch64' in text and 'word=64' in text and 'binder=8 ashmem=1' in text
                    summary['kernel_s']=age
                if text=='WEICHI START_ART':summary['art_s']=age
                if text=='WEICHI READY os=aarch64 vm=Dalvik jni=64':
                    assert t0 is None
                    t0=age;summary['ready_s']=age
                    put(checks[0][0])
                elif text.startswith(('WEICHI OK ','WEICHI ERR ')):
                    assert t0 is not None and passed<len(checks) and text=='WEICHI '+checks[passed][1],(passed,checks[passed],text)
                    passed+=1
                    if passed==len(checks):put('QUIT')
                    else:put(checks[passed][0])
                elif text=='WEICHI BYE':done=True
                elif text=='CTC_GUEST_PASSED':shutdown=True
            status=child.wait(timeout=5)
        finally:
            timer.cancel()
            if child.poll() is None:child.kill()
    assert status==0 and shutdown and done and passed==len(checks) and summary['kernel_s']<=summary['art_s']<=t0,(status,passed,done,shutdown)
    summary.update({'completed_s':round(time.monotonic()-start,3),'passed':passed,'trace':sha(log)})
    report.write_text(json.dumps(summary,indent=2,sort_keys=True)+'\n')
    print('PASS',tag,mem,'MiB',passed,'tests',t0,'s to ready',summary['completed_s'],'s total')
if __name__=='__main__':
    run(sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]),sys.argv[5] if len(sys.argv)>5 else None)
