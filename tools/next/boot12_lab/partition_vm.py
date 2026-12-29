"""Build and audit a blank GPT in new tmpfs *regular files only*. No physical disk I/O."""
from disks import *
import uuid,zlib,stat
L=Path(__file__).with_name('layout_g5309w.txt')
check(sha(L)=='8b994ba1d503eff79105c5ad3f94561be911a2f56abc80b6365b8d355a7273de','fixture shape')
V=L.read_text().strip().splitlines()
sectors=int(V[1].split()[1])
table=[(int(n),int(a),int(b),s) for n,a,b,s in (r.split() for r in V[2:])]
check(len(table)==27 and all(n==i+1 and (a==8192 if not i else a==sum(table[i-1][1:3])) and b>0 for i,(n,a,b,s) in enumerate(table)),'continuous')
check(sectors-sum(table[-1][1:3])==40 and table[-1][3]=='userdata','padding')
OFFSET=table[-1][1]*512
SIZE=1<<32
TOTAL=sectors*512
def regular(p):
    st=p.lstat()
    check(p.resolve()==p and p.parent.parent==Path('/dev/shm') and p.parent.name.startswith('ctc12-') and
          p.name in ('outer.ext4','blank.gpt') and stat.S_ISREG(st.st_mode) and st.st_nlink==1,'private file')
def ident(name):
    return uuid.uuid5(uuid.NAMESPACE_URL,'https://example.invalid/ctc12/empty/'+name).bytes_le
def ends(rows):
    # Synthetic GUIDs. None of the unused partitions contain a filesystem or boot code.
    protective=bytearray(512)
    struct.pack_into('<B3sB3sII',protective,446,0,b'\0\2\0',0xee,b'\xff\xff\xff',1,sectors-1)
    protective[-2:]=b'\x55\xaa'
    entries=bytearray(128*128)
    linux=uuid.UUID('0fc63daf-8483-4772-8e79-3d69d8477de4').bytes_le
    for n,a,b,name in rows:
        struct.pack_into('<16s16sQQQ72s',entries,128*(n-1),linux,ident(name),a,a+b-1,0,name.encode('utf-16le'))
    def header(lba,other,base):
        h=bytearray(512)
        struct.pack_into('<8sIIIIQQQQ16sQIII',h,0,b'EFI PART',0x10000,92,0,0,lba,other,34,sectors-34,
                          ident('disk'),base,128,128,zlib.crc32(entries))
        struct.pack_into('<I',h,16,zlib.crc32(h[:92]))
        return h
    return protective+header(1,sectors-1,2)+entries,entries+header(sectors-1,1,sectors-33)
def limited_copy(a,b,count):
    blank=b'\0'*(1024**2)
    h=hashlib.sha256()
    while count:
        k=min(count,len(blank))
        v=a.read(k)
        check(len(v)==k,'read extent')
        h.update(v)
        if v==blank:b.seek(k,1)
        else:check(b.write(v)==k,'short write')
        count-=k
    return h.hexdigest()
def region(p,start,size):
    h=hashlib.sha256()
    with p.open('rb') as f:
        f.seek(start)
        while size:
            b=f.read(min(size,4*1024**2))
            check(len(b)>0,'short disk')
            size-=len(b);h.update(b)
    return h.hexdigest()
def guard(p):
    regular(p)
    check(p.stat().st_size==TOTAL,'length')
    return dict(head=region(p,0,OFFSET),tail=region(p,OFFSET+SIZE,TOTAL-OFFSET-SIZE))
def enter(disk,case):
    regular(disk)
    check(disk.name=='outer.ext4' and disk.stat().st_size==SIZE,'input fixture')
    p=disk.with_name('blank.gpt')
    rows=table[:]
    if case=='shape':
        n,a,b,name=rows[21]
        rows[21]=(n,a,b-8,name)
    if case=='naming':
        n,a,b,_=rows[20]
        rows[20]=(n,a,b,'sample')
    begin,end=ends(rows)
    with disk.open('rb') as src,p.open('xb') as out:
        regular(p)
        out.write(begin)
        for n,a,b,name in rows[:-1]:
            out.seek(a*512)
            out.write(('Synthetic guard '+str(n)+' '+name+'\n').encode())
        out.seek(OFFSET)
        digest=limited_copy(src,out,SIZE)
        out.seek(TOTAL-len(end))
        out.write(end)
    check(region(p,OFFSET,SIZE)==digest,'partition copy')
    # Use libfdisk only in read-only JSON mode, on this verified process-owned file.
    regular(p)
    fd=json.loads(sp.check_output(['sfdisk','--json',p],stderr=sp.DEVNULL,timeout=18))['partitiontable']
    check(fd['label']=='gpt' and fd['unit']=='sectors' and
          [(e['start'],e['size'],e['name']) for e in fd['partitions']]==[v[1:] for v in rows],'GPT decode')
    marks=guard(p)
    disk.unlink()
    return p,marks
def leave(p,marks):
    check(p.name=='blank.gpt' and guard(p)==marks,'non-test disk region changed')
    disk=p.with_name('outer.ext4')
    with p.open('rb') as src,disk.open('xb') as dst:
        regular(disk)
        src.seek(OFFSET)
        h=limited_copy(src,dst,SIZE)
        dst.truncate(SIZE)
    check(sha(disk)==h,'extracted test disk')
    p.unlink()
    return disk
def header():
    return '\n'.join('    {%d,%dULL,%dULL,"%s"},'%row for row in table)+'\n'
if __name__=='__main__':
    check(sys.argv==[sys.argv[0],'test'] and os.getuid()!=0,'self test')
    for case in ('shape','naming','full'):
        with tempfile.TemporaryDirectory(prefix='ctc12-',dir='/dev/shm') as tmp:
            d=Path(tmp)/'outer.ext4'
            with d.open('xb') as f:
                f.write(b'a fixture');f.seek(SIZE-1);f.write(b'!')
            s=sha(d)
            p,m=enter(d,case)
            check(sha(leave(p,m))==s,'roundtrip')
            print('PASS',case,OFFSET,TOTAL)

