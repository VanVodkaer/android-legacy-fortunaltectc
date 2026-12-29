"""Inspect the supplied memory experiment without starting Android, ADB or a browser."""
from pathlib import Path, PurePosixPath
import sys,hashlib,struct,re,zlib,gzip
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here/'Source'))
from memory_lab.stats import check,read,sha,validate_run
r3='c12bc15f6221855883a5cad1bbf2c7c243b85047bd52722e87ef8734fc28d991'
def verify_files(h):
    listed={}
    for r in (h/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        checksum,name=r.split('  ',1)
        check(re.fullmatch(r'[0-9a-f]{64}',checksum) and name not in listed,'清单重复或无效')
        check(name and not set('\\:\0') & set(name) and not name.startswith('/') and
            not set(name.split('/')) & {'','.','..'} and name==PurePosixPath(name).as_posix(),'清单包含无效路径')
        listed[name]=checksum
    check(any(n.endswith('/guest.json') for n in listed) and 'verify.py' in listed,'缺少归档')
    for name,checksum in listed.items():
        p=h/name
        check(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(h.resolve()) and sha(p)==checksum,name)
    return len(listed)
def delta(path,blocks):
    b=path.read_bytes()
    check(len(b)==4100*blocks+8 and b[:8]==b'CTCVM001','差分头')
    indices=[struct.unpack_from('<I',b,i)[0] for i in range(8,len(b),4100)]
    check(indices==sorted(set(indices)) and indices[-1]<1468006400//4096,'差分顺序或范围')
def kconfig(f):
    return dict(s.split('=',1) for s in f.read_text(encoding='utf8').splitlines() if s.startswith('CONFIG_'))
def kernels(h):
    clean=read(h/'Evidence/Kernel/rebuilt.json')
    check(clean['archive']=='d11c81147c62c5e79497a5b21c53e157cc76ffca768b677f52d8433664896536'
          and clean['checked_sources']>4,'干净源码')
    for n,k in clean['inputs'].items():
        check(Path(n).name==n and sha(h/'Source/recipe'/n)==k,n)
    for mode,place,expected in [
        ('view',h/'Window','fce3b364cf98c94663ba227ce162b63525adaa52345b3ddffe80b587b1541a24'),
        ('test',h/'TestOnly/shared','49228e13166f1d91526a9eb46b7691bbe3e89e43dffda34bee7d7d6d4804bd03')]:
        d=h/'Evidence/Kernel'/mode
        before=kconfig(h/'Source/baseline'/(mode+'.config'))
        after=kconfig(d/'final.config')
        diff={k:[before.get(k),after.get(k)] for k in (before.keys()|after.keys()) if before.get(k)!=after.get(k)}
        check(diff==read(d/'delta.json') and set(diff)==set(('CONFIG_ZRAM','CONFIG_ZRAM_BACKEND_LZ4',
            'CONFIG_ZRAM_DEF_COMP_LZ4','CONFIG_ZRAM_DEF_COMP','CONFIG_LZ4_COMPRESS','CONFIG_ZSMALLOC','CONFIG_ZSMALLOC_CHAIN_SIZE')),mode)
        check(after['CONFIG_ZRAM_DEF_COMP']=='"lz4"' and after['CONFIG_ZRAM']=='y' and not after.get('CONFIG_ZRAM_WRITEBACK')
              and after['CONFIG_COMPAT']=='y' and after['CONFIG_SECURITY_SELINUX']=='y','LZ4')
        rows=(d/'first.txt').read_bytes()
        check(rows==(d/'repeat.txt').read_bytes(),'复编不同')
        hashes={n:k for k,n in (s.split() for s in rows.decode().splitlines())}
        check(hashes==clean['profiles'][mode],'干净源码复编不同')
        packed=place/'Image.gz'
        check(hashes['.config']==sha(d/'final.config') and hashes['arch/arm64/boot/Image.gz']==sha(packed)==expected,mode)
        data=gzip.decompress(packed.read_bytes())
        check(hashlib.sha256(data).hexdigest()==hashes['arch/arm64/boot/Image'] and data[56:60]==b'ARM\x64','ARM64 image')
def validate_media(h):
    root=h/'TestOnly'
    for k,n in [('off',287),('on',293)]:
        d=root/k
        desc=read(d/'delta.json')
        g=read(d/'guest.json')
        check(desc['source']==r3 and desc['blocks']==n and desc['patch']==sha(d/'system.delta') and
              desc['system']==g['guest_system']==g['sha256']['system.ext4'],k)
        delta(d/'system.delta',n)
        check(sha(d/'guest.json')==read(d/'setup.json')['guest'],'测试状态')
        for name in ['Audio.apk','Image.gz','run_android_lab.py','monitor_init.py']:
            check(sha(root/'shared'/name)==g['sha256'][name],name)
        check(g['sha256']['first.gz']==read(h/'Window/guest.json')['sha256']['first.gz'],'初始盘')
    e=h/'Evidence/Trials'
    table=read(h/'Evidence/trials.json')
    check(set(p.name for p in e.iterdir() if p.is_dir())==set(table),'试验清单')
    check({'previous','disabled','legacy','untyped','stress','on1','off1'}<=set(table),'缺少试验')
    passed=0
    for key,t in table.items():
        d=e/key
        bad=key=='stress'
        check(t['expect_failure']==bad,'保留初次负载失败')
        a=validate_run(d,t['enabled'],key=='previous',bad)
        check(a==read(d/'metrics.json') and a['time_mode']==t['timing'],key)
        if t['enabled'] or key=='disabled' or key.startswith('off'):
            expected=root/('on' if t['enabled'] else 'off')
            for n in ['guest.json','setup.json']:check(sha(d/n)==sha(expected/n),key)
        if key=='legacy':check(not read(d/'boot.json')['capacity_created'],'旧接口对照')
        if key=='untyped':check(read(d/'boot.json')['mkswap_denied'] and read(d/'boot.json')['capacity_created'],'设备类型对照')
        passed+=int(a['passed_media'])
        print('%-10s %7s  可用 %5.1f MiB  交换 %5.1f MiB  分配警告 %d  %s'%(
            key,a['time_mode'],a['available_kib']/1024,a['points']['end']['occupied']/1024,a['page_warnings'],
            '双进程通过' if not bad else '留档 · 32 位 AAC 配置失败'))
    check(table['on1']['timing']==table['off1']['timing']=='icount' and table['on1']['enabled'] and not table['off1']['enabled'],'计时对照')
    return passed,len(table)
def frame(p):
    b=p.read_bytes()
    check(b.startswith(b'\x89PNG\r\n\x1a\n') and b[37:41]==b'IDAT' and struct.unpack_from('>II',b,16)==(544,960),p)
    q=8
    while q<len(b):
        sz=struct.unpack_from('>I',b,q)[0];k=b[q+4:q+8]
        check(zlib.crc32(b[q+4:q+8+sz])==struct.unpack_from('>I',b,q+8+sz)[0],'PNG CRC')
        q+=sz+12
    check(q==len(b) and k==b'IEND','PNG')
    raw=zlib.decompress(b[41:-16])
    check(len(raw)==1633*960 and not any(raw[::1633]),'RGB')
    return raw
def desktop(h):
    e=h/'Evidence/Desktop'
    w=h/'Window'
    up=read(e/'first.json')
    check(up==read(e/'repeat.json') and up['blocks']==288 and up['zram_mib']==384 and up['source']==r3,'桌面复建')
    check(sha(w/'guest.json')==up['metadata'] and sha(w/'memory.delta')==up['delta'],'桌面')
    delta(w/'memory.delta',288)
    g=read(w/'guest.json')
    check(g['guest_system']==g['sha256']['system.ext4']==up['system'] and g['source_system']==r3,'system')
    check(g['ime']['versionCode']==112 and g['ime']['primaryCpuAbi']=='arm64-v8a' and g['sdk']==32,'小企鹅')
    changes=read(h/'TestOnly/on/setup.json')['edits']
    check(up['edits'][:3]==changes[:3] and len(up['edits'])==4 and len(changes)==4 and
          [p['file'].split('/')[-1] for p in up['edits']]==['fstab.ctcvirt','init.ctcvirt.rc','vendor_file_contexts','ctc-postboot.sh'],'修改范围')
    for m in ('calculator','typing'):
        t=read(e/(m+'.json'));steps=t['states']
        check(steps[:3]==['verify','disk','start'] and steps[-1] in ('ready','interactive') and 'manual' not in steps and
              t['frames']>0 and 1<t['secs']<2800,'启动')
        tags=[s for s in steps if s.startswith('ram-')]
        check(len(tags)==1 and steps.index(tags[0])+1==next(i for i,k in enumerate(steps)
              if k in ('ready','interactive')),'单次快照')
        cap,used,avail=map(int,tags[0][4:].split('-'))
        check(cap==393212 and 0<used<=cap and 0<avail<1048576,'内存读数')
    check(frame(e/'language.png')!=frame(e/'candidate.png')!=frame(e/'committed.png'),'拼音切换')
    check(frame(e/'committed.png')[1633*316:1633*370].count(bytes.fromhex('7fe3c6'))>60,'中文输入')
    result=frame(e/'maximum.png')
    check(result!=frame(e/'initial.png'),'触控')
    pixels=b''.join(result[1633*y+169:1633*y+1453] for y in range(559,622))
    check(pixels.count(bytes.fromhex('a4f5b3'))>13500 and pixels.count(bytes.fromhex('3b6569'))<80,'最大值')
def main(h):
    n=verify_files(h)
    kernels(h)
    desktop(h)
    passed,total=validate_media(h)
    print('归档核验通过，共 %d 个文件。%d/%d 轮音视频通过，包含一轮独立标注的失败对照。'%(n,passed,total))
    print('本次仅检查既有记录和文件，没有启动虚拟机或连接手机。')
if __name__=='__main__':main(here)

