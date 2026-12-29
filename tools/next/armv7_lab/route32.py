"""Generate the same permission-free audio check for the AArch32 virtual product."""
from pathlib import Path
import subprocess as sp,os,sys,shutil
from delta import change,sha,check
here=Path(__file__).resolve().parent
base=here.parent/'bridge_lab/audio'
out=Path(sys.argv[1]).absolute()
check(not out.exists() and out.resolve()==out and os.getuid()!=0,'new output folder')
check(sha(base/'build.py')=='95dc3ba390f2efb2a1795c957e1857cab5e490966cd53e45f73a639540728aee' and
    sha(base/'Route.java')=='7123330ad3a75dfb5e3a7352c17ac400b0c947d6b08571f1598994f3ddae9b47','audio')
out.mkdir()
for p in ('AndroidManifest.xml','build.py'):shutil.copyfile(base/p,out/p)
source=change((base/'Route.java').read_text(),'!"ctcvirt64".equals(Build.DEVICE)',
    '!"fortunaltectc".equals(Build.DEVICE) || Process.is64Bit() || !"3.10.28-ctc32-virt".equals(android.system.Os.uname().release)')
(out/'Route.java').write_text(source)
sp.run([sys.executable,'-IB',out/'build.py',out/'out'],check=True)

