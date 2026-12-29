"""Repackage only the tested USB-free desktop frontend with the new guest and display kernel."""
import json,hashlib,shutil,sys
from pathlib import Path
def sha(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def check(ok,what):
    if not ok:raise ValueError(what)
oldmeta='f5f9bec9090581b21ad49ed415d5ea3f0f8755db46ba4fd6e1ae0c74b627c430'
oldkernel='9bb64a9421ccfa4a6b6ee1a4c2031a08393bece1bbbc4caf51b4b59e50903bc1'
oldpatch='98fc64a3667ccfb2f3663e58fdf6fd8c92904a4d0aa870200e1dd4cc6d34da7f'
def copy(f,d):
    check(not d.exists() and not f.is_symlink(),d)
    shutil.copyfile(f,d)
    check(sha(f)==sha(d),d)
def build(prev,source,builddir,d):
    files=prev/'SHA256SUMS.txt'
    check(sha(files)=='cd7f785b1f051857cacaecf897390319d0f9f14e8e73df9e366b7ee92c312d85','Media-Compat')
    proof=json.loads((source/'upgrade.json').read_bytes())
    size=proof['zram_mib']
    check(size in [256,384,512] and proof['metadata']==sha(source/'demo/guest.json') and proof['delta']==sha(source/'memory.delta'),'desktop')
    kernel=builddir/'arch/arm64/boot/Image.gz'
    check(sha(kernel)=='fce3b364cf98c94663ba227ce162b63525adaa52345b3ddffe80b587b1541a24','display kernel')
    d.mkdir()
    w=d/'Window'
    w.mkdir()
    for line in files.read_text(encoding='utf8').splitlines():
        digest,name=line.split('  ',1)
        if name=='launch.cmd' or (name.startswith('Window/') and name.endswith('.py')):
            check(sha(prev/name)==digest,name)
            copy(prev/name,d/name)
    for a,b in [(source/'demo/guest.json','guest.json'),(source/'memory.delta','memory.delta'),(kernel,'Image.gz')]:
        copy(a,w/b)
    def sub(f,changes):
        p=w/f
        text=p.read_text(encoding='utf8')
        for a,b,n in changes:
            check(text.count(a)==n,(f,a,text.count(a)))
            text=text.replace(a,b)
        compile(text,f,'exec')
        with p.open('w',encoding='utf8',newline='\n') as wr:wr.write(text)
    both=[(oldkernel,sha(kernel),1),(oldmeta,proof['metadata'],1)]
    sub('guest.py',both)
    sub('install.py',both+[(oldpatch,proof['delta'],1),('4100*280+8','4100*'+str(proof['blocks'])+'+8',1),
                       ("earlier/'Image.gz'","root/'Image.gz'",1),('yuv.delta','memory.delta',2),
                       ('arm64-yuv-cache','arm64-memory-cache',1),('YUV','zRAM',3)])
    marker='                    if s!=phase:'
    status=r'''                    if s in ('ready','interactive','manual') and not interactive:
                        trace=vm.trace.read_bytes()
                        mem=re.search(rb'CTC_RAM_KIB (\d+) (\d+) (\d+)',trace)
                        check(mem and b'Adding ZSIZEk swap on /dev/block/zram0' in trace,'未确认虚拟压缩内存，结束本次实验。')
                        total,stored,available=map(int,mem.groups())
                        check(total==ZSIZE and 0<=stored<=total and 0<available<=1048576,'虚拟内存读数超出范围')
                        send('S','ram-%d-%d-%d'%(total,stored,available))
'''.replace('ZSIZE',str(size*1024-4))
    sub('backend.py',[("import json,struct","import re,json,struct",1),("earlier/'Image.gz'","here/'Image.gz'",1),
                    (marker,status+marker,1)])
    caption="label(24,92,'电脑离线实验   ·   4 核   /   1 GiB',14,sub)"
    orig='                    elif kind==\'S\' and s in stages and not r.closing:'
    ram="""                    elif kind=='S' and s.startswith('ram-') and not r.closing:
                        _,total,stored,available=s.split('-')
                        self.memory.configure(text='就绪时可用 %d MiB  ·  交换已用 %d MiB'%(int(available)//1024,round(int(stored)/1024)))
"""
    sub('viewer.py',[('ARM64 媒体实验','ARM64 低内存实验',1),('ARM64   /   YUV 420','ARM64   /   LZ4',1),
                     (caption,"self.mem_default='4 核   /   1 GiB   ·   "+str(size)+" MiB zRAM'\n        self.memory=label(24,92,self.mem_default,13,sub)",1),
                     (orig,ram+orig,1),("    def clear(self):","    def clear(self):\n        self.memory.configure(text=self.mem_default)",1)])
    print('PASS packed virtual desktop',size,proof['metadata'])
if __name__=='__main__':build(*map(Path,sys.argv[1:]))
