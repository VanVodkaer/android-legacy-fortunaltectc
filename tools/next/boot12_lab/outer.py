"""Create only a disposable host filesystem image. It contains three new filesystems."""
from disks import *
import re
from layout import create
def make(n):
    check(re.fullmatch('[0-9]{2}',n),'id')
    check(n in ('01','02','03','04','05'),'layout version')
    t=D/('layout'+n)
    end=t/('host'+n+'.ext4')
    check(g==sha(D/'r3-guest.ext4') and not end.exists(),'system')
    items=json.loads((t/'layout.json').read_text())
    paths=[('outside',t/'outside'),('ctc12/armed',t/'armed'),('ctc12/system.ext4',D/'r3-guest.ext4'),
           ('ctc12/data.ext4',t/'data.ext4'),('ctc12/cache.ext4',t/'cache.ext4')]
    if n in ('03','04','05'):
        paths[2:]=[('ctc12/system.ext4',t/'window.ext4'),('ctc12/data.ext4',D/'layout02/data.ext4'),
                  ('ctc12/cache.ext4',D/'layout02/cache.ext4')]
    check(t.is_dir() and not t.is_symlink() and all(re.fullmatch(r'/mnt/d/[-a-zA-Z_0-9./]+',str(p)) for _,p in paths),'files')
    for (k,p),key in zip(paths[2:],['system','data','cache']):
        check(p.stat().st_size==items[key]['bytes'] and sha(p)==items[key]['sha256'],key)
    create(end,4096,'ctc12host')
    commands=['mkdir /ctc12','set_inode_field /ctc12 mode 040700']
    for name,p in paths:commands+=['write '+str(p)+' /'+name,'set_inode_field /'+name+' mode 0100600']
    for f in ['ctc12',*[q for q,_ in paths]]:
        for attr in ['uid','gid']:commands+=['set_inode_field /'+f+' '+attr+' 0']
    commands+=['stat /ctc12/'+k+'.ext4' for k in ['system','data','cache']]
    r=sp.run(['debugfs','-w','-f','-',end],input='\n'.join(commands)+'\n',text=True,capture_output=True,check=True)
    (t/('host'+n+'.log')).write_text(r.stdout+r.stderr)
    check(len(r.stderr.splitlines())<=1 and r.stdout.count('Allocated inode:')==5 and r.stdout.count('Type: regular')==3,'container')
    sp.run(['e2fsck','-fn',end],check=True,stdout=sp.DEVNULL)
    print(end.name,sha(end),flush=True)
if __name__=='__main__':make(sys.argv[1])
