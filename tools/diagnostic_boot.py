"""Build a one-off diagnostic boot image. No writes to any devices."""
from bootimage import *
from unpack_system import B,TOP
import sys,subprocess
name=sys.argv[1]
require(name.isalpha() and len(name)<6,"simple label")
source=Path(sys.argv[2]) if len(sys.argv)>2 else W/"boot.img"
h,parts,cmd,tail=read_image(source.read_bytes())
out=B/"ctc-init"
import os,json
trial="TRIAL" in os.environ
check_restart=os.environ.get("CHECK_RESTART")=="1"
require(not check_restart or trial,"restart test requires the one-shot supervisor")
if trial:
    require("CONTROL" not in os.environ and "CTC11" in os.environ,"trials use CTC11")
    script=(W/"ctc.sh").read_text().replace("@RUN@",name)
    config=(W/"ctc.rc").read_text().replace("@RUN@",name)
    if check_restart:
        require(config.count("setprop sys.powerctl reboot,recovery-test")==1,"return action")
        config=config.replace("setprop sys.powerctl reboot,recovery-test","setprop sys.powerctl reboot,restart")
    header="#define TRIAL 1\n"
    if os.getenv("TEST_PANEL")=="1":
        from ctc_vintf import panel_manifest
        require(not check_restart,"restart proof must use the installed system")
        manifest=panel_manifest((B/"vintf-donor.xml").read_bytes()).decode()
        header+="#define PANEL 1\nstatic const char manifest[]="+json.dumps(manifest)+";\n"
        config=config.replace("on early-init\n","on early-init\n    mount none /postinstall/manifest.xml /vendor/etc/vintf/manifest.xml bind\n")
        print("RAM-only panel manifest",sha256(manifest.encode()),len(manifest))
    if os.getenv("TEST_GRAPHICS")=="1":
        require(not check_restart,"use installed display settings during reboot test")
        config=config.replace("on early-init\n","on early-init\n    setprop debug.sf.latch_unsignaled 0\n    setprop debug.hwui.use_partial_updates false\n")
    if os.getenv("TEST_PRESENT")=="1":
        require(not check_restart,"use installed compositor during reboot test")
        config=config.replace("on early-init\n","on early-init\n    setprop debug.sf.disable_backpressure 1\n    setprop debug.sf.enable_gl_backpressure 0\n")
    if os.getenv("TEST_HAL")=="1":
        require(not check_restart,"release trials use the installed HAL")
        config=config.replace("on early-init\n","on early-init\n    setprop ro.hardware.gralloc ctctestb\n")
    script=script.replace("@TEST_UI@", "1" if os.getenv("TEST_UI")=="1" else "0")
    script=script.replace("@TEST_WAKE@", "1" if os.getenv("TEST_WAKE")=="1" else "0")
    script=script.replace("@TEST_SOAK@", "1" if os.getenv("TEST_SOAK")=="1" else "0")
    script=script.replace("@TEST_LIGHT@", "1" if os.getenv("TEST_LIGHT")=="1" else "0")
    (B/"trial.h").write_text(header+"static const char test_rc[]="+json.dumps(config)+";\nstatic const char test_sh[]="+json.dumps(script)+";\n")
subprocess.run(["arm-linux-gnueabi-gcc","--sysroot="+str(TOP/"cross"),"-O2","-static","-s","-marm","-march=armv7-a",
                *(["-DCONTROL"] if "CONTROL" in os.environ else []),
                *(["-include",B/"trial.h"] if trial else []),
                "-Wall","-Wextra","-Werror",'-DRUN="'+name+'"',W/"early-log.c","-o",out],check=True)
entries=parse_newc(unpack_ramdisk(parts[1]))
old=next(e for e in entries if e.name=="init")
require(not any(e.name=="init.android" for e in entries),"refusing nested trampoline")
old.name="init.android"
n=old.fields.copy()
n[0]=max(e.fields[0] for e in entries)+1
entries.insert(-1,Entry(n,"init",out.read_bytes()))
rd=gzip.compress(emit_newc(entries),compresslevel=8,mtime=0)
legacy="r11" if "CTC11" in os.environ else "COMPAT" in os.environ
if legacy is True or "BASELINE" in os.environ:
    cmd="console=null androidboot.hardware=qcom user_debug=31 msm_rtb.filter=0x3F ehci-hcd.park=3 androidboot.bootdevice=7824900.sdhci"
if "CONSOLE" in os.environ:
    cmd+=" ramoops.mem_address=0x9ff00000 ramoops.mem_size=1048576 ramoops.record_size=262144 ramoops.console_size=524288 ramoops.ftrace_size=0"
    if not legacy:cmd+=" ramoops.pmsg_size=0"
if "EXTRA" in os.environ:cmd+=" "+os.environ["EXTRA"]
if trial:
    cmd+=" androidboot.init_fatal_reboot_target=recovery androidboot.init_rc=/postinstall/ctc.rc"
    legacy="r11" if check_restart else "trial"
    require(len(cmd)<=270,"keep AOI1 command line within the tested range")
result=make_image(rd,cmd,BOOT,0 if legacy or "BASELINE" in os.environ else h[10],compat=legacy,ctctree="CTCTREE" in os.environ)
res=W/("diagnostic-"+name+".img")
res.write_bytes(result)
print(res.name,len(result),sha256(result))
