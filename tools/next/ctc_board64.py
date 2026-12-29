"""Reproducible ARM64-only driver experiment on a separate, clean Linux tree."""
from pathlib import Path
import os,shutil,hashlib,difflib,json,sys
lab=Path(os.environ['LAB']).resolve()
d=lab/'mainline-rev11'
k=d/'tree'
base=lab/'src/linux-6.18.71'
src=Path(__file__).resolve().parent
board='arch/arm64/boot/dts/qcom/'
lcd='drivers/gpu/drm/panel/'
acc='drivers/iio/accel/'
assert k.is_dir() and not k.is_symlink() and k.resolve()!=base.resolve()
mods={}
def original(n):
    return (base/n).read_text()
def save(n,s):
    before=original(n) if (base/n).is_file() else ''
    target=k/n
    assert target.resolve()==target and target.is_relative_to(k)
    if not target.exists() or target.read_text()!=s:target.write_text(s)
    mods[n]=[before,s]
def mod(n,old,new):
    s=original(n)
    assert s.count(old)==1,(n,old)
    save(n,s.replace(old,new))
def use(rel):
    return (src/rel).read_text()
name='msm8916-samsung-fortunaltectc'
base_dts=use(name+'.dts')
assert '&st_accel { status = "disabled"; };' in base_dts
s=base_dts.replace('&st_accel { status = "disabled"; };','/* K2HH is specified in the Rev11 include below. */')
s=s.replace('CTC Rev11 research','CTC Rev11 driver experiment')
s+='\n#include "ctc-rev11-drivers.dtsi"\n'
save(board+name+'.dts',s)
save(board+'ctc-rev11-drivers.dtsi',use('ctc-rev11-drivers.dtsi'))
save(board+'Makefile',original(board+'Makefile').rstrip()+'\ndtb-$(CONFIG_ARCH_QCOM) += '+name+'.dtb\n')
for n in ['panel-samsung-ctc-rev11.c','ctc-steps.h']:save(lcd+n,use(n))
save(lcd+'ctc-data.h',(d/'ctc-data.h').read_text())
save(lcd+'Makefile',original(lcd+'Makefile').rstrip()+'\nobj-$(CONFIG_DRM_PANEL_SAMSUNG_CTC_REV11) += panel-samsung-ctc-rev11.o\n')
mod(lcd+'Kconfig','config DRM_PANEL_ABT_Y030XX067A','''config DRM_PANEL_SAMSUNG_CTC_REV11
	tristate "Samsung SM-G5309W CTC Rev11 Innolux QHD (experimental)"
	depends on OF && DRM_MIPI_DSI && BACKLIGHT_CLASS_DEVICE && GPIOLIB
	depends on REGULATOR
	help
	  DSI display for the CTC Rev11 offline board only.
	  Do not select on unrelated Grand Prime variants.

config DRM_PANEL_ABT_Y030XX067A''')
# Reuse the verified ST register profile with a distinct modalias, not a
# different chip's name. Nothing changes for existing compatible strings.
mod(acc+'st_accel.h','#define LIS2HH12_ACCEL_DEV_NAME','#define K2HH_ACCEL_DEV_NAME\t\t"k2hh"\n#define LIS2HH12_ACCEL_DEV_NAME')
mod(acc+'st_accel_core.c','[0] = LIS2HH12_ACCEL_DEV_NAME,\n\t\t\t[1] = LSM303C_ACCEL_DEV_NAME,',
    '[0] = LIS2HH12_ACCEL_DEV_NAME,\n\t\t\t[1] = LSM303C_ACCEL_DEV_NAME,\n\t\t\t[2] = K2HH_ACCEL_DEV_NAME,')
s=original(acc+'st_accel_i2c.c')
s=s.replace('.compatible = "st,lis2hh12",','.compatible = "st,k2hh",\n\t\t.data = K2HH_ACCEL_DEV_NAME,\n\t},\n\t{\n\t\t.compatible = "st,lis2hh12",')
s=s.replace('{ LIS2HH12_ACCEL_DEV_NAME },','{ K2HH_ACCEL_DEV_NAME },\n\t{ LIS2HH12_ACCEL_DEV_NAME },')
assert s.count('K2HH_ACCEL_DEV_NAME')==2
s=s.replace('#include <linux/i2c.h>','#include <linux/i2c.h>\n#include <linux/regmap.h>')
# ST's common verifier only warns. For this lab alias do not program registers
# at all if the Rev11 chip is not present. Other aliases keep upstream behavior.
extra='''	/* Confirm K2HH before attempting the first configuration write. */
	if (!strcmp(client->name, K2HH_ACCEL_DEV_NAME)) {
		unsigned int id;

		ret = regmap_read(adata->regmap, settings->wai_addr, &id);
		if (ret)
			return ret;
		if (id != settings->wai)
			return -ENODEV;
	}

'''
assert s.count('\treturn st_accel_common_probe(indio_dev);')==1
s=s.replace('\treturn st_accel_common_probe(indio_dev);',extra+'\treturn st_accel_common_probe(indio_dev);')
save(acc+'st_accel_i2c.c',s)
save(acc+'Makefile',original(acc+'Makefile').rstrip()+'\n# Only linked into the explicitly requested QEMU test build.\nobj-$(CTC_IIO_MOCK) += ctc_iio_mock.o\n')
save(acc+'ctc_iio_mock.c',use('ctc_iio_mock.c'))
mod('Documentation/devicetree/bindings/iio/st,st-sensors.yaml','          - st,lis2hh12\n','          - st,k2hh\n          - st,lis2hh12\n')
if '--quota' in sys.argv:
    common=d/'aosp'/'ed4eb7cd878201429937953707f7c1aa637a8fbc'
    inputs={
        'include/linux/netfilter/xt_quota2.h':'b61e0c65914a21a1d31b4df339c949439885fc609bdd5625aa573b1d509298cc',
        'net/netfilter/xt_quota2.c':'f3875f26c6200c7fc6a8e0551cd12808dff901adce999c215634192b88a6a94d',
        'net/netfilter/Kconfig':'c468ea4a7ab8e711d283a93be6e9cf7c42ab166c78a25d737fcbb67a4828c03c',
        'net/netfilter/Makefile':'ff1cc447dd22507bc20a5c65b34aa07056198ebf90ea0808580325504cdd7bb4',
    }
    for n,h in inputs.items():
        assert hashlib.sha256((common/n).read_bytes()).hexdigest()==h,n
        if n.endswith(('.c','.h')):save(n,(common/n).read_text())
    n='net/netfilter/Kconfig'
    flags=(common/n).read_text()
    header='config NETFILTER_XT_MATCH_RATEEST\n'
    mod(n,header,flags[flags.index('config NETFILTER_XT_MATCH_QUOTA2\n'):flags.index(header)]+header)
    n='net/netfilter/Makefile'
    line=next(s for s in (common/n).read_text().splitlines() if 'xt_quota2.o' in s)
    assert line not in original(n)
    save(n,original(n).rstrip()+'\n'+line+'\n')
    (d/'android-common-inputs.json').write_text(json.dumps({'commit':common.name,'inputs':inputs},indent=2)+'\n')
def sha(s):return hashlib.sha256(s.encode()).hexdigest()
patch=[]
for n,(a,b) in sorted(mods.items()):
    assert b.endswith('\n')
    patch.extend(difflib.unified_diff(a.splitlines(keepends=True),b.splitlines(keepends=True),'a/'+n if a else '/dev/null','b/'+n))
(d/'board.patch').write_text(''.join(patch))
(d/'board-source-hashes.json').write_text(json.dumps({n:[sha(a) if a else None,sha(b)] for n,(a,b) in sorted(mods.items())},indent=2)+'\n')
print('Rev11 independent kernel patch:',len(mods),'files')

