"""Rebase the CTC rev11 board on the Android 11 Qualcomm bindings.

Called in a fresh, patched kernel tree. A backup next to each changed source
allows repeated runs to produce the same output.
"""
from pathlib import Path as P
import re, os
work=P(os.environ["WORK"])
tree=P("arch/arm/boot/dts/samsung/msm8916")

def original(f):
    src=f.with_suffix(f.suffix+".ctc-orig")
    if not src.is_file():
        src.write_bytes(f.read_bytes())
    return src.read_text()

def replace(s,match,rep,n=1):
    if s.count(match)!=n:
        raise ValueError(match)
    return s.replace(match,rep)

def prop(s, name, value):
    s,count=re.subn(re.escape(name)+r"\s*=\s*[^;]+;", name+" = "+value+";",s)
    if count!=1: raise ValueError((name,count))
    return s

def section(s,a,b): return s[s.index(a):s.index(b,s.index(a))]

# This 2015 AOI1 board uses the KitKat Qualcomm SCM transport. Its vendor
# kernel has only the legacy 32-bit calling convention. Keep the firmware
# services and all their return-code checks, and use the matching ABI.
d=P("drivers/soc/qcom/scm.c")
s=original(d)
s=replace(s,"} scm_version = SCM_UNKNOWN;", """}
#ifdef CONFIG_MACH_FORTUNA_CTC
scm_version = SCM_LEGACY;
#else
scm_version = SCM_UNKNOWN;
#endif""")
d.write_text(s)

# Use Samsung's ARMv7-A code-generation target for its 32-bit boot chain.
# Leave ample room between the decompressor workspace and the DT/ramdisk.
d=P("arch/arm/Makefile")
s=original(d)
s,n=re.subn(r"^arch-\$\(CONFIG_ARCH_MSM8916\)[^\n]*cortex-a53[^\n]*\n","",s,flags=re.M)
assert n==1
d.write_text(s)
d=P("kernel/printk.c")
s=original(d)
s=replace(s,"#if defined(CONFIG_SAMSUNG_PRODUCT_SHIP)\n\tif (0 == sec_debug_is_enabled()) {",
          "#if defined(CONFIG_SAMSUNG_PRODUCT_SHIP) || defined(CONFIG_MACH_FORTUNA_CTC)\n\tif (0 == sec_debug_is_enabled()) {")
d.write_text(s)

# The camera power rails on this particular AOI1 unit report 2.8 V and
# 1.2 V. The original ANI4-era patch used 2.7/1.1 V. Keep the phone values.
d=tree/"msm8916-sec-fortunactc-r11.dtsi"
s=original(d)
s=replace(s,"<2700000>","<2800000>",2)
s=replace(s,"<1100000>","<1200000>",2)
s=replace(s,"&cam_sensor_flash_default","&cam_flash_active")
s=replace(s,"&cam_sensor_flash_sleep","&cam_flash_sleep")
# Both observed boot headers' Rev11 trees disable the unused PM8916 linear
# charger in favor of the dedicated RT5033. Match that topology explicitly.
s=replace(s,'&pm8916_chg {\n\tstatus = "ok";','&pm8916_chg {\n\tstatus = "disabled";')
old=(work/"sources/ctc14-msm8916-pinctrl-sec-fortuna-r11.dtsi").read_text()
usb=section(old,"\t\tpmx_muic_chg_det {","\n\t\tcci0_pinmux {")
assert "<&gp 51>" in usb and "muic_chg_det: default" in usb
s+="\n&tlmm_pinmux {\n"+usb+"\n};\n"

# CTC has one Himax panel. Keep the CTC pin numbers, but describe them
# through the Samsung TFT/PWM properties consumed by the new driver.
same=(tree/"msm8916-sec-fortuna-r11.dtsi").read_text()
tft=section(same,"&pmx_lcd_esd_det {","&dsi_sdc_tft_qhd_video{")
tft+=section(same,"&mdss_dsi0 {","&qcom_tzlog {").replace("&mdss_dsi0 {","&mdss_dsi0 {\n\tqcom,dsi-pref-prim-pan = <&dsi_himax_tft_qhd_video>;")
s=replace(s,section(s,"&dsi_himax_tft_qhd_video{","&pm8916_chg {"),tft)
# Match the device's 206/ce08ff01/11 only. The boot image carries a QCDT v2.
s+="\n/ { qcom,msm-id = <206 0>; };\n"
# AOI1 follows the KitKat firmware reservations. The later 8916 defaults
# put the modem end and the beginning of the peripheral heap 2 MiB too low.
# Keep the later driver's separate Venus allocation, adjacent to the fixed
# peripheral heap. Its end stays below the old board's 0x90000000 limit.
reservations="""
&external_image_mem { reg = <0 0x85a00000 0 0x00e00000>; };
&modem_adsp_mem { reg = <0 0x86800000 0 0x05a00000>; };
&peripheral_mem { reg = <0 0x8c200000 0 0x00600000>; };
&venus_mem { reg = <0 0x8c800000 0 0x00500000>; };
&secure_mem { reg = <0 0 0 0x03200000>; };
&qseecom_mem { linux,memory-limit = <0x90000000>; };
&qcom_seecom { reg = <0x85a00000 0x500000>; };
&cont_splash_mem { reg = <0 0x83200000 0 0x00fa0000>; };
"""
d.write_text(s)
d=tree/"msm8916-sec-fortunactc-r11.dts"
d.write_text(replace(original(d),"<0xCE08FF01 11>, <0xF808FF01 11>","<0xCE08FF01 11>")+reservations)

# Restore the production frequency list (hardware/power.txt). Keep the
# kernel's 533330 kHz request, which the PLL rounds to 533333 kHz.
khz=[200000,400000,533330,800000,998400,1094400,1190400]
hz=[v*1000 for v in khz]
d=tree/"msm8916.dtsi"
s=original(d)
s=prop(s,"qcom,speed0-bin-v0",", ".join("<%d %d>"%(v,i) for i,v in enumerate([0]+hz)).replace("533330000","533333000"))
s=prop(s,"qcom,cpufreq-table",", ".join("<%d>"%v for v in khz))
s=prop(s,"cpu-to-dev-map",", ".join("<%d %d>"%pair for pair in
       zip(khz,[762,762,1525,1525,3051,3051,4066])))
d.write_text(s)
d=tree/"msm8916-regulator.dtsi"
s=original(d)
first=section(s,"/* SPM controlled regulators */","/* RPM controlled regulators */")
adc=first.replace("1375000","1350000").replace("regulator-max-microvolt = <12>;","regulator-max-microvolt = <7>;")
adc=prop(adc,"qcom,cpr-corner-map","<1 1 2 2 3 3 3>")
adc=prop(adc,"qcom,cpr-corner-frequency-map",", ".join("<%d %d>"%(i+1,v) for i,v in enumerate(hz)))
adc=prop(adc,"qcom,cpr-speed-bin-max-corners","<0 0 2 4 7>")
d.write_text(s.replace(first,adc))

d=tree/"msm8916-gpu.dtsi"
s=original(d)
def gpu(m):
    i=int(m[1])
    if i<4 or i==7: return ""
    j=3 if i==8 else i-4
    f=400000000,310000000,200000000,19200000
    return "qcom,gpu-pwrlevel@%d { reg = <%d>; qcom,gpu-freq = <%d>; qcom,bus-freq = <%d>; };"%(j,j,f[j],3-j)
s,count=re.subn(r"qcom,gpu-pwrlevel@([0-8]) \{[^}]+\};",gpu,s)
assert count==18
d.write_text(s)

d=P("drivers/input/touchscreen/zinitix/zinitix_bt541_ts.c")
s=original(d)
for define in ("TOUCH_ONESHOT_UPGRADE","TOUCH_FORCE_UPGRADE"):
    s,n=re.subn(r"(#define "+define+r"\s+)1",r"\g<1>0",s)
    assert n==1
d.write_text(s)

d=P("arch/arm/configs/msm8916_sec_defconfig")
s=original(d)
s+="\nCONFIG_CC_OPTIMIZE_FOR_SIZE=y\n"
# Keep the CTC boot governor until the Android post-boot service switches
# to interactive. Its private state is set up after MSM CPUFreq is probed.
# Honor USB host current negotiation. Never force ACA current for a data port.
s=replace(s,"CONFIG_FORCE_FAST_CHARGE=y","# CONFIG_FORCE_FAST_CHARGE is not set")
s=re.sub(r"^CONFIG_CPU_FREQ_GOV_(?!PERFORMANCE=|INTERACTIVE=|ONDEMAND=|POWERSAVE=)(\w+)=y",r"# CONFIG_CPU_FREQ_GOV_\1 is not set",s,flags=re.M)
d.write_text(s)
d=P("arch/arm/configs/msm8916_sec_fortuna_ctc_defconfig")
s=original(d)
s=s.replace("CONFIG_PANEL_S6D78A0_GH9607501A_QHD=y","# CONFIG_PANEL_S6D78A0_GH9607501A_QHD is not set")
s=s.replace("CONFIG_TOUCHSCREEN_IST30XX=y","# CONFIG_TOUCHSCREEN_IST30XX is not set")
d.write_text(s)

# Restore normal Linux reporting of the bootloader's full command line.
# Do not mask verified boot / security status flags in this port.
d=P("fs/proc/cmdline.c")
s=original(d)
s=replace(s, "static char new_command_line[COMMAND_LINE_SIZE];\n", "")
s=replace(s, section(s, "static void remove_flag(", '\tproc_create("cmdline"'),
          "static int __init proc_cmdline_init(void)\n{\n")
s=replace(s,'seq_printf(m, "%s\\n", new_command_line);',
          'seq_printf(m, "%s\\n", saved_command_line);')
d.write_text(s)

# This CTC handset returns to CWM for Samsung's exact menu target "restart".
# A plain adb reboot (empty reason) boots the system. Normalize the one
# observed nonstandard reason before notifying drivers or preparing a reset.
# Other commands, especially intentional recovery, pass through unmodified.
d=P("kernel/sys.c")
s=original(d)
anchor="void kernel_restart(char *cmd)\n{\n"
normalizer="""#ifdef CONFIG_MACH_FORTUNA_CTC
	/* G5309W Rev11 AOI1: match a normal reboot for the TouchWiz menu. */
	char ctc_normal_reboot[] = "";
	if (cmd && !strcmp(cmd, "restart"))
		cmd = ctc_normal_reboot;
#endif
"""
s=replace(s,anchor,anchor+normalizer)
d.write_text(s)
