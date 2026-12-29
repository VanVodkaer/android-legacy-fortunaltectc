"""Add a system-only ION provider for the isolated ARM64 virtual board."""
from pathlib import Path
import os,hashlib,difflib
def valid(f,h):
    if hashlib.sha256(f.read_bytes()).hexdigest()!=h:raise ValueError(f)
def generate():
    lab=Path(os.environ['LAB'])/'abi-dual/older'
    if os.getuid()==0 or lab!=Path.cwd() or (lab/'tree').resolve()!=lab/'tree':raise ValueError('development tree')
    src=Path(__file__).resolve().parents[1]/'virt_ion.c'
    valid(src,'0fdb13f0ec489dd0a2ef8d571034c6c5bad8b2e2bb3fb88caa67cb888b03658d')
    p='drivers/staging/android/ion/'
    make=lab/'tree'/p/'Makefile'
    valid(make,'d9e52178184fcdfa9a2c33b35a5620d16c70add20c6e92940d43f317594f0d84')
    code=src.read_text().replace('!defined(CONFIG_ARCH_VIRT)','!defined(CONFIG_ARCH_VEXPRESS) || !defined(CONFIG_ARM64) || !defined(CONFIG_ION)').replace('ARM virt kernel','AArch64 virt kernel')
    add='\nifeq ($(CONFIG_ARCH_VEXPRESS),y)\nobj-$(CONFIG_ION) += virt_ion.o\nendif\n'
    lines=[]
    for name,a,b in [('Makefile',make.read_text(),make.read_text()+add),('virt_ion.c','',code)]:
        lines+=difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/'+p+name if a else '/dev/null','b/'+p+name)
    with (lab/'virt-ion.diff').open('x') as f:f.writelines(lines)
if __name__=='__main__':generate()
