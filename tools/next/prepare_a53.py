#!/usr/bin/env python3
"""Assemble a reproducible read-only source layer for a dual-ABI virtual target."""
import hashlib
import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from virt_buffers import patch as buffers
from prepare_gfx_policy import emulator_graphics
from a53_mem import memory_files
from a53_devices import configure
import a53_ime

lab = Path(os.environ['LAB']).resolve()
root = lab/'los19'
here = Path(__file__).resolve().parent
area = lab/'a53-product'
upper = area/'overlay'
device = Path('device/ctc/ctcvirt64')
files = {}
def put(name, data):
    if isinstance(data, str): data=data.encode()
    f=upper/name
    f.parent.mkdir(parents=True, exist_ok=True)
    assert not f.is_symlink() and f.resolve().is_relative_to(upper)
    if not f.exists() or f.read_bytes()!=data: f.write_bytes(data)
    files[str(name)]=hashlib.sha256(data).hexdigest()

assert (root/'build/soong/soong_ui.bash').is_file()
assert not (root/device).exists()
for item,text in buffers(root):put(item,text)
for item,text in memory_files(root):put(item,text)
configure(root,put,device)
a53_ime.include(lab,root,device,put)
# Use the original Android 12L shared memory configuration on Linux 6.18
# with the Android Common ashmem driver. No changes to the phone product.
initrc=Path('system/core/rootdir/init.rc')
base_init=(root/initrc).read_text()
assert base_init.count('    setprop sys.use_memfd false\n')==1
put(initrc,base_init)
emulator_graphics(put,device/'sepolicy')
put(device/'sepolicy/file_contexts',(here/'a53_root/sepolicy/file_contexts').read_bytes())
put(device/'sepolicy/hal_drm_clearkey.te',(root/'device/generic/goldfish/sepolicy/common/hal_drm_clearkey.te').read_bytes())
for f in sorted((here/'a53_root').iterdir()):
    if f.suffix in ('.mk','.rc','.ctcvirt','.xml','.sh'):
        put(device/f.name, f.read_bytes())
overlay = root/'device/samsung/fortunaltectc/overlay'
region = sorted(f for f in overlay.rglob('*.xml') if f.name in ['ctc_time.xml','regional_defaults.xml'])
assert len(region)==3
for f in region: put(device/'overlay'/f.relative_to(overlay),f.read_bytes())
# There is no Bluetooth adapter on this networkless QEMU machine.
put(device/'overlay/frameworks/base/packages/SettingsProvider/res/values/virtual_devices.xml',
    '<resources>\n    <bool name="def_bluetooth_on">false</bool>\n</resources>\n')
manifest = ET.Element('manifest', version='1.0',type='device',attrib={'target-level':'legacy'})
for src,names in [
    ('device/generic/goldfish/fvpbase', ('audio','audio.effect','drm','graphics.allocator','graphics.mapper','keymaster','media.omx')),
    ('device/samsung/msm8916-common', ('graphics.composer',))
]:
    inp=ET.parse(root/src/'manifest.xml')
    for name in names:
        items=[n for n in inp.findall('hal') if n.findtext('name')=='android.hardware.'+name]
        assert len(items)==1, (src,name)
        manifest.append(items[0])
ET.indent(manifest,space="    ")
put(device/'manifest.xml', ET.tostring(manifest,encoding='utf-8')+b"\n")
mk=Path('vendor/lineage/config/Android.mk')
s=(root/mk).read_text()
old='ifeq ($(TARGET_DEVICE),fortunaltectc)'
assert s.count(old)==1
put(mk,s.replace(old,'ifneq ($(filter fortunaltectc ctcvirt64,$(TARGET_DEVICE)),)'))
# Soong resolves the Microdroid build graph when targeting ARM64. These
# prebuilt arm64 objects are not a substitute kernel for our QEMU guest.
pins={'kernel/prebuilts/common-modules/virtual-device/5.10/arm64':
       ('178c640bcd7c546073915d3942913f2b340874e4','virt_device_prebuilts_kernel_modules-5.10-arm64'),
      'kernel/prebuilts/5.10/arm64':
       ('2c53f8f03c9923b75c423bcf02a10a12280e2ba6','kernel_prebuilts-5.10-arm64')}
def augment(original):
    t=ET.parse(original)
    mp=t.getroot()
    for pin,(rev,name) in pins.items():
        assert name in (root/pin/'Android.bp').read_text(),pin
        items=[n for n in t.findall('project') if n.get('path')==pin]
        if not items:ET.SubElement(mp,'project',path=pin,name=pin,remote='aosp',revision=rev)
        else:assert len(items)==1 and items[0].get('revision')==rev
    ET.indent(t,space='  ')
    return ET.tostring(mp,encoding='utf-8',xml_declaration=True)+b'\n'
pub=Path('device/samsung/fortunaltectc/manifests/public-source-pins.xml')
put(pub,augment(root/pub))
source=lab/'android12-mods/all-source-commits.xml'
if source.exists():(area/source.name).write_bytes(augment(source))
actual={str(p.relative_to(upper)) for p in upper.rglob('*') if p.is_file()}
assert set(files)==actual,actual-set(files)
(area/'overlay-hashes.json').write_text(json.dumps(files,indent=2,sort_keys=True)+'\n')
print('Dual ABI source layer:', len(files),'entries, SHA256',hashlib.sha256((area/'overlay-hashes.json').read_bytes()).hexdigest())
