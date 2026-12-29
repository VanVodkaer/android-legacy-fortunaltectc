"""Compile and exercise only the exact CTC reason normalization statement.

The harness contains no system call to reboot, no hardware and no emulated
power controller. It tests string routing on ARMv7, not handset behavior.
"""
from unpack_system import TOP,require
import subprocess
s=(TOP/"kernel28r/kernel/sys.c").read_text()
start=s.index("void kernel_restart(char *cmd)\n{\n")+len("void kernel_restart(char *cmd)\n{\n")
end=s.index("\tkernel_restart_prepare(cmd);",start)
snippet=s[start:end]
require("CONFIG_MACH_FORTUNA_CTC" in snippet and 'strcmp(cmd, "restart")' in snippet,"missing CTC fix")
require("ctc_trial_" not in s and "androidboot.init_rc=" not in s,"must test the release kernel")
config=(TOP/"k28robj/.config").read_text()
for line in ("CONFIG_MACH_FORTUNA_CTC=y","CONFIG_SEC_DEBUG=y"):
    require(line in config.splitlines(),line)
require(all(flag not in config.splitlines() for flag in ("CONFIG_RESTART_REASON_SEC_PARAM=y",
    "CONFIG_QCOM_HARDREBOOT_IMPLEMENTATION=y")),"unexpected alternate handler")
s=(TOP/"kernel28r/drivers/power/reset/msm-poweroff.c").read_text()
section=s[s.index('pr_info("preparing for restart now'):s.index('flush_cache_all();',s.index('pr_info("preparing for restart now'))]
require('strlen(cmd) == 0' in section and '0x12345678' in section and
        '"recovery", 8' in section and '0x77665502' in section,"unexpected downstream handler")
source="""#include <stdio.h>
#include <string.h>
int check(char *cmd, const char *want){
""" +snippet+"""
    if(cmd==NULL)return want!=NULL;
    return want==NULL || strcmp(cmd,want)!=0;
}
int main(){
    char *keep[]={"","recovery","recovery-update","bootloader","download","rtc","restartXYZ","restart,extra","normal","system","shutdown","Restart"};
    if(check(NULL,NULL))return 1;
    for(size_t i=0;i<sizeof(keep)/sizeof(keep[0]);i++)
       if(check(keep[i],keep[i]))return 2;
#ifdef CONFIG_MACH_FORTUNA_CTC
    if(check("restart",""))return 3;
    puts("ARMv7 CTC: restart -> empty. 13 unaffected cases PASS");
#else
    if(check("restart","restart"))return 4;
    puts("ARMv7 non-CTC: all 14 cases unchanged PASS");
#endif
    return 0;
}
"""
out=TOP/"updater"
for ctc in (True,False):
    exe=out/("reason-ctc" if ctc else "reason-other")
    flags=["-DCONFIG_MACH_FORTUNA_CTC"] if ctc else []
    subprocess.run(["arm-linux-gnueabi-gcc","--sysroot="+str(TOP/"cross"),"-O2","-march=armv7-a",
                    "-static","-Wall","-Wextra","-Werror","-marm","-x","c","-","-o",exe]+flags,
                   text=True,input=source,check=True)
    subprocess.run(["qemu-arm-static",exe],check=True)
print("Reboot target mapping verified. Physical PMIC and cold boot untested.")
