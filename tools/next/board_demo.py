"""Collect QEMU-only test fixtures and exercise the exact distributed runner."""
from export_lab import *
import sys
d=lab/'mainline-rev11'
boot=d/'out/arch/arm64/boot'
root=d/'demo'
reg=root/'samples.json'
def build():
    samples={
        'sensor':('kernel-java-mock', None),
        'arm32':('arm32-java',lab/'arm64/control/arm32/system.img'),
        'arm64':('arm64-java',lab/'arm64/control/arm64/system.img'),
        'r11':('arm32-native-ctc-hal30',lab.parent/'build/system.img')}
    copy(here/'run_board_selftest.py',root/'run_board_selftest.py')
    copy(boot/'Image.gz',root/'Image.gz')
    copy(d/'mock-Image.gz',root/'sensor-test-only.gz')
    data={}
    for name,(vm,ref) in samples.items():
        rd=name+'.cpio.gz'
        k='sensor-test-only.gz' if name=='sensor' else 'Image.gz'
        copy(d/('virt-'+vm)/'initramfs.gz',root/rd)
        sample={'kernel':k,'kernel_sha256':sha(root/k),'ramdisk':rd,'ramdisk_sha256':sha(root/rd)}
        if ref:sample.update(disk_sha256=sha(ref),disk_bytes=ref.stat().st_size)
        data[name]=sample
    jsave(reg,data)
    lines=[]
    env=os.environ.copy()
    env['QEMU_SHARE_DIR']=env['LHOST']+'/usr/share/qemu'
    for name,(vm,ref) in samples.items():
        cmd=[sys.executable,'-B',root/'run_board_selftest.py']+([name,ref] if ref else [])
        s=sp.check_output(cmd,env=env,text=True).strip()
        print(s,flush=True)
        lines.append(s)
    jsave(d/'demo-results.json',{'script':sha(root/'run_board_selftest.py'),'fixtures':sha(reg),'observations':lines})
if __name__=='__main__':build()

