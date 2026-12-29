"""Narrow virtio-mmio fix for QEMU Arm virt 5.15.194 only. Restore Google's exact source after the build."""
import os,difflib,subprocess as sp,hashlib,shutil,sys
from pathlib import Path
K=Path(os.environ['K13'])
Z=Path(os.environ['Z13'])
source=K/'ack'
name='drivers/virtio/virtio_mmio.c'
p=source/name
old='83dd2bc4dbee2083dabfaf3d43d378b5af67a3db13b069d4f61c19b5b881c388'
def digest(data):return hashlib.sha256(data).hexdigest()
helper=r"""/*
 * A QEMU Arm "virt" machine keeps its devices powered in s2idle.
 * This 5.15 virtgpu driver has no freeze/restore pair, so resetting its
 * live scanout on resume destroys the only copy of the host resources.
 * Keep the transport and the queues intact for this case alone. Never
 * take this path on hibernation, storage, input or non-virt boards.
 */
static bool ctc_virt_gpu_retained(struct virtio_mmio_device *vm_dev)
{
	struct virtio_device *vdev = &vm_dev->vdev;
	struct virtio_driver *drv;

	if (pm_suspend_target_state != PM_SUSPEND_TO_IDLE ||
	    vm_dev->version != 2 || vdev->id.device != VIRTIO_ID_GPU ||
	    !of_machine_is_compatible("linux,dummy-virt") ||
	    !vdev->dev.driver)
		return false;

	drv = drv_to_virtio(vdev->dev.driver);
	return !drv->freeze && !drv->restore;
}

"""
def generate(previous):
    assert digest(previous)==old and p.resolve()==p
    s=previous.decode()
    at='#include <linux/pm.h>\n'
    assert s.count(at)==1
    s=s.replace(at,at+'#include <linux/of.h>\n#include <linux/suspend.h>\n#include <uapi/linux/virtio_ids.h>\n')
    start='static int virtio_mmio_freeze(struct device *dev)'
    assert s.count(start)==1
    s=s.replace(start,helper+start)
    for func,msg in [('freeze','retaining'),('restore','resuming')]:
        prefix='static int virtio_mmio_'+func+'(struct device *dev)\n{\n\tstruct virtio_mmio_device *vm_dev = dev_get_drvdata(dev);\n'
        assert s.count(prefix)==1
        s=s.replace(prefix,prefix+('\n\tif (ctc_virt_gpu_retained(vm_dev)) {\n\t\tdev_info(dev, "%s virtio-gpu state for s2idle\\n");\n\t\treturn 0;\n\t}\n'%msg))
    return s.encode()
def build():
    before=p.read_bytes()
    after=generate(before)
    out=K/'out04'
    assert not out.exists()
    shutil.copytree(K/'out03',out,symlinks=True)
    diff=''.join(difflib.unified_diff(before.decode().splitlines(True),after.decode().splitlines(True),'a/'+name,'b/'+name))
    (out/'virtgpu-s2idle.patch').write_text(diff)
    print('input',old,'patched',digest(after),flush=True)
    try:
        p.write_bytes(after)
        sp.run(['bash',Z/'kernel.sh','04','resume'],check=True)
    finally:
        if p.read_bytes()!=after:raise RuntimeError('source changed by another task')
        p.write_bytes(before)
        assert digest(p.read_bytes())==old
        print('source restored',flush=True)
if __name__=='__main__':build()
