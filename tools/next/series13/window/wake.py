"""Add a wakeup-capable push button to the ephemeral virt board's DT only."""
from pathlib import Path
import ctypes as c,hashlib,struct,subprocess as sp
def require(ok,why):
    if not ok:raise RuntimeError('虚拟电源键：'+why)
def mark_button(raw,library):
    require(len(raw)<4*1024*1024 and raw[:4]==bytes.fromhex('d00dfeed'),'设备树格式')
    require(hashlib.sha256(Path(library).read_bytes()).hexdigest()=='66c111808e61c7f6be6715b4b03d0fe75beb5bc5b3a8809608d58d99a6bc9828','libfdt 版本')
    f=c.CDLL(str(library))
    b=c.create_string_buffer(len(raw)+512)
    require(f.fdt_check_header(raw)==0 and f.fdt_open_into(raw,b,len(b))==0,'设备树读取')
    def node():
        n=f.fdt_path_offset(b,b'/gpio-keys/poweroff')
        require(n>0,'未找到按键')
        return n
    def get(k):
        n=c.c_int()
        f.fdt_getprop.restype=c.c_void_p
        v=f.fdt_getprop(b,node(),k,c.byref(n))
        if n.value==-1:return None
        require(v and 0<=n.value<100,'按键属性')
        return c.string_at(v,n.value)
    require(get(b'linux,code')==struct.pack('>I',116) and get(b'label')==b'GPIO Key Poweroff\0','非电源键')
    gpio=get(b'gpios')
    require(gpio is not None and len(gpio)==12 and gpio[4:]==struct.pack('>II',3,0),'PL061 引脚')
    require(get(b'wakeup-source') is None,'唤醒属性与基线不符')
    require(f.fdt_setprop(b,node(),b'wakeup-source',None,0)==0 and f.fdt_pack(b)==0,'写入失败')
    require(get(b'wakeup-source')==b'' and get(b'gpios')==gpio,'回读失败')
    size=struct.unpack_from('>I',b.raw,4)[0]
    require(1000<size<=len(b),'长度')
    return b.raw[:size]
def board(args,work,env):
    plain=work/'fresh.dtb'
    patched=work/'wake.dtb'
    require(not plain.exists() and not patched.exists() and ',' not in str(work),'临时目录')
    a=list(args)
    i=a.index('-machine')+1
    require(a[i]=='virt,gic-version=2,highmem=off' and '-dtb' not in a,'virt 机型')
    a[i]+=',dumpdtb='+str(plain)
    sp.run(a,cwd=work,env=env,timeout=12,stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.PIPE,check=True)
    lib=Path(env['LD_LIBRARY_PATH'])/'libfdt-1.7.0.so'
    blob=mark_button(plain.read_bytes(),lib)
    with patched.open('xb') as fp:fp.write(blob)
    return list(args)+['-dtb',str(patched)]

