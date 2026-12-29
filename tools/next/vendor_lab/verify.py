"""Read-only checks for the Android 12L / Rev11 userspace integration kit."""
import sys,os,struct,re,json,hashlib,zlib,xml.etree.ElementTree as ET
from pathlib import Path,PurePosixPath
home=Path(__file__).resolve().parent
sys.path.insert(0,str(home/'Source'))
from vendor_lab.proof import check,sha,read,verify_text
from memory_lab.stats import validate_run
BASE='a1b2104d356f8e092bb72a77a5ef6aea8bc8cb4f834b4df0278e71173e62d350'
MERGED='3da67b9e5f977b54b661a9aab3a8ce75b962574293825608a7137bab73102bda'
ORIG='c5104e5ca6e2cec9a8186483a0b377df04778d5978b2dd78370da3298e12b4dd'
TEST='855f34bf6e541ea14e94313285e5ba916d79a2b05d6e53669841f1de222e48a1'
def verify_files(h):
    files=set()
    for line in (h/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines():
        v,s=line.split('  ',1)
        check(s and s not in files and not s.startswith('/') and not set(s)&set('\\:\0') and
              not set(s.split('/')) & {'','.','..'} and PurePosixPath(s).as_posix()==s and re.fullmatch('[a-f0-9]{64}',v),s)
        f=h/s
        check(f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(h.resolve()) and sha(f)==v,s)
        files.add(s)
    check({'verify.py','replay.py','Window/integrated.delta','TestOnly/initramfs.gz'}<=files,'清单有遗漏')
    return len(files)
def delta(p,n):
    with p.open('rb') as r:
        check(r.read(8)==b'CTCVM001','差分头')
        last=-1
        for _ in range(n):
            k=struct.unpack('<I',r.read(4))[0]
            check(last<k<358400 and len(r.read(4096))==4096,'差分区块')
            last=k
        check(not r.read(1),'差分长度')
def source(h):
    p=h/'Evidence/Dependencies'
    b=read(p/'pair.json')
    check((b['board'],b['dual'])==(ORIG,BASE) and len(b['absent'])==66 and len(set(b['roots']))==135,'系统配对')
    previous=None
    for tag,count,n,expected in [('vendor',31,383,60),('dependencies',4,451,0),('adapted',0,455,0)]:
        d=read(p/(tag+'.json'))
        check(d['roots']==135 and sorted(d['rows'])==b['roots'] and len(d['sources'])==n,tag)
        bad=[];missing=set()
        for f,record in d['rows'].items():
            if any(record[s] for s in ['missing_files','missing_symbols','version_review']):bad.append(f)
            missing.update(record['missing_files'])
            check(f in record['closure'] and set(record['closure'])<=set(d['sources']) and record['sha256']==d['sources'][f]['sha256'],f)
        roots={f:d['rows'][f]['sha256'] for f in b['roots']}
        check(previous is None or previous==roots,'入口变化');previous=roots
        check(sorted(bad)==sorted(d['review']) and len(bad)==count and len(missing)==expected and sorted(missing)==d['missing_files'],tag)
        check((len(d['shims'])==7 and d['board_linker']) if tag=='adapted' else not d['shims'],tag)
    check(sum(d['sources'][p]['size'] for p in d['extra'])==13531464,'补库体积')
    return d
def integrated(h,d):
    e=h/'Evidence'
    w=h/'Window'
    a=read(e/'first.json')
    check(a==read(e/'repeat.json') and (a['source'],a['board'],a['system'])==(BASE,ORIG,MERGED),'重建')
    check(a['blocks']==5064 and sha(w/'integrated.delta')==a['patch']=='5a0337e302c8bcc9c33161f744d2ba84a181f5b8d5a8dc6298c5b0a52a52a23f','差分')
    delta(w/'integrated.delta',a['blocks'])
    check((a['baseline_free'],a['final_free'])==(3678,600) and a['unchanged']['files']==3151,'余量')
    check(a['before']['files']==3153 and a['after']['files']==3250 and len(a['unchanged']['selected'])>=14,'文件数量')
    check(not any(a['before']['selected_shared'].values()) and not any(a['after']['selected_shared'].values()),'共享数据块')
    roots=a['entries']
    check(len(set(roots))==27,'试验入口')
    needed={p for f in roots for p in d['rows'][f]['closure'] if d['sources'][p]['origin']=='board'}
    check(len(needed)==100 and sum(d['sources'][k]['size'] for k in needed)==19350696,'需要的厂商对象')
    check(len(needed & set(d['extra']))==18,'缺失库集合')
    need=needed-{'/system/vendor/lib/libril.so','/system/vendor/lib/librilutils.so'}|{d['linker']}
    origins=a['origins']
    check(need==set(origins) and len(set(origins.values()))==99 and not a['board_ril'],'来源')
    m={x['file']:x for x in a['edits']}
    apk='/system/product/priv-app/Eleven/Eleven.apk'
    check(len(m)==len(a['edits'])==100 and m[apk]['new'] is None and set(m)==set(origins.values())|{apk},'变动范围')
    for old,name in origins.items():
        rec=m[name]
        check(rec['new']==d['sources'][old]['sha256'] and rec['size']==d['sources'][old]['size'],'来源 '+name)
        check(rec['uid']=='0' and rec['mode']==('100755' if old==d['linker'] else '100644'),'文件模式')
        if old!=d['linker']:check(rec['old'] is None,'同名冲突 '+name)
        if old.startswith('/system/vendor/bin/'):
            check(name=='/system/vendor/lib/ctc32-'+old.split('/')[-1]+'.elf' and rec['context']=='u:object_r:vendor_file:s0','被动样本')
        else:check(name==old.replace('/system/system_ext/lib/','/system/lib/'),'文件位置')
    g=read(w/'guest.json')
    check(g['sdk']==32 and g['arch']=='arm64' and g['source']=='a53' and g['guest_system']==g['sha256']['system.ext4']==MERGED and
          g['source_system']==BASE and g['ime']['versionCode']==112,'系统描述')
def runtime(h):
    d=h/'Evidence/Runtime'
    profiles=['vendor','dependencies','adapted','path-control','single','single']
    for key,profile in zip(['02','03','04','07','06','08'],profiles):
        f=d/('vm'+key)
        b=read(f/'boot.json')
        check(b['profile']==profile and b['source']==sha(f/'init.c'),'测试内核用户态')
        sample=read(f/'case.json')
        check(re.fullmatch('[a-f0-9]{64}',sample['serial_sha256']),'串口摘要')
        status=verify_text(profile,(f/'excerpt.txt').read_text(encoding='utf8'))
        check(status==sample['observed'],'记录')
        if status['single_disk']:
            check(not b['board'] and b['dual']==MERGED and 'mounted("/brd/' not in (f/'init.c').read_text(encoding='utf8'),'仅一张盘')
        if profile=='single':check(b['cpio']==sha(h/'TestOnly/initramfs.gz'),'测试启动文件')
        print('%-14s 模块 %2d/12 · ELF 依赖 %d/8 · 图形库 %d/7'%(profile,status['modules'],status['programs'],status['adreno']))
    check(sha(d/'vm06/boot.json')==sha(d/'vm08/boot.json'),'独立编译')
def pixels(f):
    b=f.read_bytes()
    check(b[:8]==b'\x89PNG\r\n\x1a\n' and b[37:41]==b'IDAT' and struct.unpack_from('>II',b,16)==(544,960),'PNG 头')
    raw=zlib.decompress(b[41:-16])
    check(len(raw)==1633*960 and not any(raw[::1633]),'RGB')
    return raw
def desktop(h):
    e=h/'Evidence/Desktop';info=read(e/'desktop.json')
    for f in ['desktop.xml','identity.txt']:check(info['identity'][f]==sha(e/f),f)
    identity=(e/'identity.txt').read_text(encoding='utf8').splitlines()
    check({'ro.product.device=ctcvirt64','ro.build.version.sdk=32','sys.boot_completed=1','ro.zygote=zygote64_32',
          'selinux=Enforcing','persist.sys.timezone=Asia/Shanghai','kernel=6.18.71-ctc-display64',
          'init.svc.zygote=running','init.svc.zygote_secondary=running'}<=set(identity),'Android 环境')
    labels={n.get('text') for n in ET.parse(e/'desktop.xml').iter()}
    check({'原生 ARM64','18446744073709551615','FFFF FFFF FFFF FFFF'}<=labels,'64 位计算')
    check(info['ram'][0]==393212 and 'CTC_DESKTOP_TOUCH_OK' in info['markers'] and info['raw'] in (e/'states.txt').read_text(),'交互记录')
    b=pixels(e/'maximum.png')
    check(b!=pixels(e/'initial.png'),'触控显示')
    rgb=bytearray(b''.join(b[y*1633+1:(y+1)*1633] for y in range(960)))
    rgb[0::3],rgb[2::3]=rgb[2::3],rgb[0::3]
    check(hashlib.sha256(b'P6\n544 960\n255\n'+rgb).hexdigest()==info['raw'],'帧摘要')
    row=read(e/'typing.json')
    check(row['states'][-1]=='ready' and 'manual' not in row['states'] and 'keyboard' in row['states'] and
          len([k for k in row['states'] if k.startswith('ram-393212-')])==1,'键盘状态')
    committed=pixels(e/'committed.png')
    check(committed!=pixels(e/'candidate.png')!=pixels(e/'language.png') and
          committed[1633*316:1633*370].count(bytes.fromhex('7fe3c6'))>=60,'小企鹅')
def main():
    n=verify_files(home)
    integrated(home,source(home))
    runtime(home)
    desktop(home)
    media(home)
    print('已核验 %d 份文件。双架构试验、桌面操作和对照记录相符。本次未连接手机或实际运行虚拟机。'%n)
def media(h):
    test=h/'TestOnly/Media'
    s=read(test/'setup.json')
    g=read(test/'guest.json')
    check(g['guest_system']==g['sha256']['system.ext4']==TEST and g['source_system']==MERGED and
          s['guest']==sha(test/'guest.json') and s['delta']==sha(test/'test.delta') and s['blocks']==8,'媒体差分')
    delta(test/'test.delta',8)
    check(g['sha256']['run_android_lab.py']==sha(test/'run_android_lab.py'),'媒体控制')
    for case in read(h/'Evidence/Media/cases.json'):
        d=h/'Evidence/Media'/case
        check(sha(d/'guest.json')==s['guest'] and sha(test/'setup.json')==sha(d/'setup.json'),case)
        r=validate_run(d,True)
        check(r==read(d/'metrics.json') and read(d/'checked.json')['watermark']==int(case[2:].split('-')[0]),case)
        print(case,'音视频通过，末次可用 %.1f MiB，分配警告 %d 条'%(r['available_kib']/1024,r['page_warnings']))
if __name__=='__main__':main()

