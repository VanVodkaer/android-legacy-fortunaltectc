"""Collect the active ARM64 guest kernel recipe from the two tested development layers."""
from export_lab import *
d=lab/'guest64'
r=d/'recipe'
b=lab/'mainline-rev11'
r.mkdir(exist_ok=True)
for n in ['board.patch','board-source-hashes.json']:copy(b/'recipe'/n,r/n)
copy(d/'virtual-panel.patch',r/'virtual-panel.patch')
copy(d/'out/.config',r/'config')
t='drivers/video/fbdev/vfb.c'
boot='arch/arm64/boot/'
dest=['.config',boot+'Image',boot+'Image.gz',boot+'dts/qcom/msm8916-samsung-fortunaltectc.dtb']
config=(r/'config').read_text()
for n in ['COMPAT','ARM64','ANDROID_BINDER_IPC','FB_VIRTUAL','FUSE_FS','SECURITY_SELINUX','VIRTIO_BLK','CGROUPS','BPF_SYSCALL']:
    check('CONFIG_'+n+'=y\n' in config,'missing '+n)
inputs=['board.patch','board-source-hashes.json','virtual-panel.patch','config']
meta={'inputs':{f:sha(r/f) for f in inputs},
      'targets':{n:sha(d/'out'/n) for n in dest},
      'panel':{t:[sha(b/'tree'/t),sha(d/'tree'/t)]}}
jsave(r/'guest64.json',meta)
print('A53 guest',meta['targets'][boot+'Image.gz'])

