"""Build an SM-G5309W-only product using the pinned 12L tree, never modified R11 artifacts."""
from sources import *
import hashlib
TOP=Path(os.environ['TOP'])
WORK=Path(os.environ['WORK'])
BASE=LAB/'android12'
NAME='fortunaltectc'
D=ROOT/'device/samsung'/NAME
M=ROOT/'device/samsung/msm8916-common'
G=ROOT/'device/samsung/gprimelte-common'
V=ROOT/'vendor/samsung'
def cp(orig,dst):
    assert orig.exists(),orig
    if not dst.exists():
        dst.parent.mkdir(parents=True,exist_ok=True)
        if orig.is_dir():shutil.copytree(orig,dst,symlinks=True)
        else:shutil.copy2(orig,dst)
def put(p,contents):
    assert str(p.resolve()).startswith(str(ROOT)+'/')
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(contents)
def fix(p,old,new):
    s=p.read_text()
    if new and new in s and old not in s:return
    assert s.count(old)==1,(p,old,s.count(old))
    put(p,s.replace(old,new))
def same(p,q):
    assert p.read_bytes()==q.read_bytes(),(p,q)
def materialize():
    p=get_projects()
    for entry in p.values():
        if entry['name'].startswith('Gabboxl/') and not skip(entry['path']):
            src=BASE/entry['name'].split('/')[-1]
            cp(src,ROOT/entry['path'])
    for item in p.values():
        for kind,rel,new in item['links']:
            root=ROOT/item['path']
            src=(root/rel)
            dst=ROOT/new
            assert src.resolve().is_relative_to(ROOT) and dst.resolve().is_relative_to(ROOT)
            if not src.exists():print('unresolved',item['path'],rel);continue
            if kind=='copyfile':
                cp(src,dst);same(src,dst);continue
            assert kind=='linkfile'
            if dst.is_symlink():assert dst.resolve()==src.resolve(),(dst,src)
            else:
                assert not dst.exists(),dst
                dst.parent.mkdir(exist_ok=True,parents=True)
                dst.symlink_to(os.path.relpath(src,dst.parent))
    assert (ROOT/'Makefile').exists() and (ROOT/'build/envsetup.sh').exists()
def variant():
    if D.exists():raise FileExistsError(D)
    src=TOP/'refs/fortunalteub'
    for n in ('AndroidProducts.mk','Android.mk','device.mk','BoardConfig.mk','lineage_fortunalteub.mk','system_prop.mk'):
        text=(src/n).read_text().replace('fortunalteub',NAME).replace('SM-G530M','SM-G5309W')
        put(D/n.replace('fortunalteub',NAME),text.rstrip()+'\n')
    cp(src/'overlay',D/'overlay')
    cp(src/'configs',D/'configs')
    cfg=D/'BoardConfig.mk'
    s=cfg.read_text()
    s=re.sub('(?m)^TARGET_OTA_ASSERT_DEVICE.*','TARGET_OTA_ASSERT_DEVICE := '+NAME,s)
    s=s.replace('msm8916_sec_fortuna_sea_defconfig','msm8916_sec_fortuna_ctc_defconfig')
    s=re.sub('(?m)^BOARD_USERDATAIMAGE_PARTITION_SIZE.*','BOARD_USERDATAIMAGE_PARTITION_SIZE := '+str(5687280*1024),s)
    assert '1468006400' in s
    put(cfg,s+"""
# Only for building the first system image and headers. No recovery installer.
TARGET_PREBUILT_KERNEL := device/samsung/fortunaltectc/prebuilt/zImage
TARGET_FORCE_PREBUILT_KERNEL := true
TARGET_SCREEN_DENSITY := 240
""")
    cp(WORK/'work/r12/ctc11/zImage',D/'prebuilt/zImage')
    assert hashlib.sha256((D/'prebuilt/zImage').read_bytes()).hexdigest()=='34567f040fac9e57a529cd813628d331cf6c76d17d15d2eaab7f284bbb86520d'
    cp(WORK/'work/ctc11/dt.img',D/'prebuilt/dt.img')
    pr=D/'lineage_fortunaltectc.mk'
    s=pr.read_text().replace('PRODUCT_GMS_CLIENTID_BASE := android-samsung','')
    put(pr,"PRODUCT_LOCALES := zh_CN en_US zh_TW\n"+s.strip()+"""
PRODUCT_SYSTEM_PROPERTIES += \\
    ro.ctc.revision=12L-dev \\
    ro.ctc.board=G5309W-A12L-AOI1 \\
    persist.sys.timezone=Asia/Shanghai \\
    ro.ctc.product=SM-G5309W
PRODUCT_PROPERTY_OVERRIDES += \\
    ro.sf.lcd_density=240 \\
    ro.multisim.simslotcount=2 \\
    persist.radio.multisim.config=dsds \\
    rild.libpath2=/vendor/lib/libsec-ril-dsds.so \\
    ro.multisim.audio_follow_default_sim=false \\
    ro.telephony.ril.config=simactivation
""")
    # Use the stock board files already matched to this specific CTC board on R11.
    sc=WORK/'hardware/stock-system'
    vend=V/NAME
    cp(V/'fortunalteub',vend)
    (vend/'fortunalteub-vendor.mk').rename(vend/'fortunaltectc-vendor.mk')
    for f in vend.glob('*.mk'):put(f,f.read_text().replace('fortunalteub',NAME))
    a=vend/'proprietary'
    def inject(origin,at):
        assert at.resolve().is_relative_to(ROOT)
        at.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(origin,at)
        same(at,origin)
    vib=TOP/'refs/vendor18'
    for f in (vib/'gprimeltezt/proprietary/etc').glob('*_cal.acdb'):inject(f,a/'etc'/f.name)
    assert len(list((a/'etc').glob('*_cal.acdb')))==7
    assert len((sc/'etc/firmware/wlan/prima/WCNSS_qcom_wlan_nv.bin').read_bytes())==29816
    inject(sc/'etc/firmware/wlan/prima/WCNSS_qcom_wlan_nv.bin',M/'configs/wifi/WCNSS_qcom_wlan_nv.bin')
    inject(vib/'gprimeltezt/proprietary/lib/hw/sensors.vendor.msm8916.so',a/'vendor/lib/hw/sensors.vendor.msm8916.so')
    inject(sc/'lib/hw/nfc_nci.MSM8916.so',a/'vendor/lib/hw/nfc_nci.msm8916.so')
    same(a/'vendor/lib/hw/camera.vendor.msm8916.so',vib/'fortunalteub/proprietary/vendor/lib/hw/camera.vendor.msm8916.so')
    for f in ['libsec-ril.so','libsec-ril-dsds.so']:inject(vib/'fortuna3g/proprietary/vendor/lib'/f,a/'vendor/lib'/f)
    for f in ['libnfc-nxp.conf','libnfc-brcm.conf']:inject(sc/'etc'/f,D/'configs/nfc'/f)
    for f in ['ctc-regional.rc','ctc-regional.sh']:inject(WORK/'tools/ctc11b'/f,D/'regional'/f)
    p=D/'device.mk'
    s=p.read_text().replace('$(LOCAL_PATH)/configs/nfc/libnfc-sec-hal.conf:system/etc/libnfc-sec-hal.conf','$(LOCAL_PATH)/configs/nfc/libnfc-nxp.conf:system/etc/libnfc-nxp.conf \\\n\t$(LOCAL_PATH)/configs/nfc/libnfc-brcm.conf:system/etc/libnfc-brcm.conf')
    put(p,s+"""
PRODUCT_COPY_FILES += \\
    vendor/samsung/fortunaltectc/proprietary/vendor/lib/libsec-ril-dsds.so:$(TARGET_COPY_OUT_VENDOR)/lib/libsec-ril-dsds.so \\
    device/samsung/fortunaltectc/regional/ctc-regional.sh:$(TARGET_COPY_OUT_SYSTEM)/bin/ctc-regional.sh \\
    device/samsung/fortunaltectc/regional/ctc-regional.rc:$(TARGET_COPY_OUT_SYSTEM)/etc/init/ctc-regional.rc
""")
    p=M/'system_prop.mk'
    s=p.read_text()
    assert 'ro.adb.secure=0' in s
    put(p,s[:s.index('# Debugging')]+'''# Use the platform's authenticated ADB configuration.
PRODUCT_DEFAULT_PROPERTY_OVERRIDES += ro.adb.secure=1

'''+s[s.index('# System',s.index('# Debugging')):]+'\n')
    p=M/'msm8916.mk'
    s=p.read_text().replace('    GcamGo\n','    Camera2\n')
    put(p,s[:s.index('# LiveDisplay')]+'# CTC panel has no MDNIE or CABC controls.\n'+s[s.index('# Touch',s.index('# LiveDisplay')):])
    p=M/'manifest.xml'
    s=p.read_text()
    start=s.rindex('<hal ',0,s.index('<name>vendor.lineage.livedisplay</name>'))
    end=s.index('</hal>',start)+len('</hal>')
    put(p,s[:start]+s[end:])
    ET.parse(p)
    p=G/'init/init_gprimelte.cpp'
    s=re.sub(r'void set_fingerprint\(\)\s*\{.*?\n\}\s*','',p.read_text(),flags=re.S).replace('\tset_fingerprint();','')
    assert 'walleye' not in s and 'set_fingerprint(' not in s
    assert 'G5309W' in s
    put(p,s)
    fix(G/'lineage.mk','vendor/lineage/config/common_full_phone.mk','vendor/lineage/config/common_mini_go_phone.mk')
    p=M/'BoardConfigCommon.mk'
    s=p.read_text().replace('androidboot.bootdevice=7824900.sdhci \\\n\tandroidboot.selinux=permissive','androidboot.bootdevice=7824900.sdhci')
    put(p,s.replace('SELINUX_IGNORE_NEVERALLOWS := true','# Run the platform SELinux policy checks.'))
    print('CTC Android 12L product ready',D)
if __name__=='__main__':
    materialize()
    if 'product' in sys.argv:variant()

