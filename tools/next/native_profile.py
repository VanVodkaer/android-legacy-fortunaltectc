"""SM-G5309W Rev11, offline AArch64 board driver build. No boot image generation."""
from pathlib import Path
import os,hashlib,sys,subprocess as sp,re,json
root=Path.cwd()
src=root/'tree'
base=root/'base.config'
old=Path(os.environ['TOP'])/'k11bobj/.config'
def check(v,m):
    if not v:raise ValueError(m)
def digest(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def read(f):return {k:v for k,v in re.findall(r'^CONFIG_(\w+)=(.+)$',f.read_text(),re.M)}
def once(f,a,b):
    s=f.read_text()
    check(s.count(a)==1,a)
    f.write_text(s.replace(a,b))
labels="""SEC_FORTUNA_PROJECT MACH_FORTUNA_CTC SENSORS SENSORS_GP2A002 SENSORS_K2HH
INPUT_TOUCHSCREEN TOUCHSCREEN_ZINITIX_BT541 KEYBOARD_GPIO INPUT_EVDEV INPUT_MISC INPUT_GPIO INPUT_UINPUT
I2C I2C_GPIO I2C_MSM_V2 MFD_CORE MFD_RT5033 REGULATOR REGULATOR_RT5033 REGULATOR_TPS65132
OF_BATTERYDATA BATTERY_SAMSUNG BATTERY_SAMSUNG_DATA_FILE FUELGAUGE_RT5033 CHARGER_RT5033
SM5502_MUIC USBID_STANDARD_VER_01 MUIC_SUPPORT_RUSTPROOF SWITCH
QPNP_VIBRATOR SENSORS_QPNP_ADC_VOLTAGE SENSORS_QPNP_ADC_CURRENT
THERMAL THERMAL_QPNP THERMAL_QPNP_ADC_TM POWER_SUPPLY
FB FB_MSM FB_MSM_MDSS FB_MSM_MDSS_WRITEBACK FB_MSM_MIPI_HX8389C_QHD_VIDEO_PANEL
FB_MSM_CAMERA_CSC MSM_MDSS_PLL BACKLIGHT_LCD_SUPPORT LCD_CLASS_DEVICE BACKLIGHT_CLASS_DEVICE
NEW_LEDS LEDS_CLASS LEDS_QPNP FLASHLIGHT RT_FLASH_LED FLED_RT5033 FLED_RT5033_EXT_GPIO
MEDIA_SUPPORT MEDIA_CAMERA_SUPPORT MEDIA_CONTROLLER VIDEO_DEV VIDEO_V4L2_SUBDEV_API VIDEO_V4L2
MSMB_CAMERA MSM_CAMERA_SENSOR MSM_CPP MSM_CCI MSM_CSI30_HEADER MSM_CSIPHY MSM_CSID MSM_EEPROM
MSM_ISPIF MSMB_JPEG MSM_VIDC_V4L2 MSM_KGSL
SND_SOC_MSM8X16 SND_SOC_MSM8X16_WCD SAMSUNG_JACK SAMSUNG_AUDIO
BT BT_HIDP RFKILL WCNSS_CORE WCNSS_CORE_PRONTO WCNSS_MEM_PRE_ALLOC WLAN PRONTO_WLAN PRIMA_WLAN_LFR
PRIMA_WLAN_OKC PRIMA_WLAN_11AC_HIGH_TP WLAN_FEATURE_11W WLAN_OFFLOAD_PACKETS QCOM_TDLS QCOM_VOWIFI_11R ENABLE_LINUX_REG
MSM_RMNET_BAM USB_GADGET USB_ANDROID USB_BAM USB_EHCI_MSM MMC_SDHCI_MSM
ANDROID_BINDER_IPC ANDROID_BINDER_DEVICES ION ION_MSM ASHMEM""".split()
def prepare():
    check(digest(old)=='32624315ed1f23e854b90a8e635fbd8b59241f639b5d03fa7964e614cc66ba94' and
        digest(base)=='c2994c4c978cc38a90177318cf8e90f80c95a1bc3da24d563114ff39ab3bbbcd','base')
    sp.run(['patch','-p1','--batch','--fuzz=0','-d',src,'-i',root/'vidc-priority.patch'],check=True)
    # Keep SoC selection native to arch/arm64, add only the two Samsung project choices.
    k32=(src/'arch/arm/mach-msm/Kconfig').read_text()
    extra=''
    for name in labels[:2]:
        block=k32.split('config '+name+'\n',1)[1].split('\n\n',1)[0]
        extra+='config '+name+'\n'+block+'\n\n'
    once(src/'arch/arm64/Kconfig','config ARCH_MSMPLUTONIUM\n',extra+'config ARCH_MSMPLUTONIUM\n')
def profile(dst,more):
    opts=read(old)
    wanted={k:opts[k] for k in labels if k in opts}
    wanted.update(dict(ARM64='y',COMPAT='y',ANDROID_BINDER_IPC_32BIT='n',ARCH_MSM8916='y',ARCH_MSM='y'))
    for pair in more:
        k,v=pair.split('=',1);wanted[k]=v
    cfg=base.read_text()
    for k,v in wanted.items():
        cfg=re.sub(r'^(?:# )?CONFIG_'+k+r'(?:=.*| is not set)\n','',cfg,flags=re.M)
        cfg+=('CONFIG_'+k+'='+v+'\n' if v!='n' else '# CONFIG_'+k+' is not set\n')
    dst.mkdir(exist_ok=False)
    (dst/'.config').write_text(cfg)
    (dst/'wanted.json').write_text(json.dumps(wanted,indent=2,sort_keys=True)+'\n')
def diff(dst):
    want=json.loads((dst/'wanted.json').read_bytes());real=read(dst/'.config')
    miss={k:[v,real.get(k,'n')] for k,v in want.items() if real.get(k,'n')!=v}
    (dst/'delta.json').write_text(json.dumps(miss,indent=2,sort_keys=True)+'\n')
    print(len(want)-len(miss),'of',len(want),'selected. Missing',','.join(miss))
if __name__=='__main__':
    a=sys.argv[1:]
    if a[0]=='prepare':prepare()
    elif a[0]=='diff':diff(root/a[1])
    elif a[0]=='profile':profile(root/a[1],a[2:])
    else:raise ValueError('action')
