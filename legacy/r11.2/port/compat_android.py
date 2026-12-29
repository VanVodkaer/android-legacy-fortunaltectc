"""Apply the Android R interfaces to the matching Samsung 3.10.28 CTC platform.

Source of each transplanted subsystem is the same MSM8916 18.1 tree as
the port. Keep the device-specific KitKat memory, clocks, drivers, protection
and power-management code. Run after build-compatible.sh from $TOP.
"""
from pathlib import Path
import os,re,shutil,hashlib,json
TOP=Path(os.environ["TOP"])
base=TOP/"kernel28"
src=TOP/"kernel18"
out=TOP/"kernel28r"
work=Path(os.environ["WORK"])
if not (out/"Makefile").exists():shutil.copytree(base,out,dirs_exist_ok=True,symlinks=True)
def apply(path,data):
    f=out/path
    if isinstance(data,str):data=data.encode()
    if f.exists() and f.read_bytes()==data:return
    f.parent.mkdir(parents=True,exist_ok=True)
    f.write_bytes(data)
def new(path):return (src/path).read_text()
def old(path):return (base/path).read_text()
def transplant(*items):
    for p in items:
        for f in sorted(src.glob(p)):
            if f.is_dir() or f.name.startswith(".") or f.name.endswith(".ctc-orig"):continue
            apply(f.relative_to(src),f.read_bytes())
def replace(s,a,b,n=1):
    assert s.count(a)==n,(a,s.count(a),n)
    return s.replace(a,b)
def part(s,a,b):
    p=s.index(a)
    return s[p:s.index(b,p+len(a))]
def fn(s,anchor):
    i=s.index(anchor)
    return s[i:s.index("\n}",i)+2]
def rebase(path,start,end):
    s=old(path)
    return replace(s,part(s,start,end),part(new(path),start,end))

# Binder ABI v8 on a 32-bit CPU, including hardware and vendor managers.
a="drivers/staging/android/"
transplant(a+"binder*.c",a+"binder*.h",a+"uapi/binder.h")
transplant("arch/arm/include/asm/uaccess.h","arch/arm/lib/getuser.S","lib/random32.c")
d=a+"Kconfig"
s=rebase(d,"config ANDROID_BINDER_IPC\n","config ASHMEM\n")
mark='source "drivers/staging/android/ion/Kconfig"'
apply(d,replace(s,mark,part(new(d),"config ONESHOT_SYNC\n",mark)+mark))
d=a+"Makefile"
apply(d,replace(old(d),"+= binder.o\n","+= binder.o binder_alloc.o\n")+"\nobj-$(CONFIG_ONESHOT_SYNC) += oneshot_sync.o\n")
transplant(a+"sync.c",a+"oneshot_sync.c","include/linux/sync.h","include/linux/oneshot_sync.h","include/uapi/linux/oneshot_sync.h")
# SELinux policy v30 and extended ioctl permissions from the target kernel.
transplant("security/selinux/**/*","include/linux/lsm_audit.h","security/lsm_audit.c","include/uapi/linux/sock_diag.h")
d="security/selinux/selinuxfs.c"
apply(d,replace(new(d),"struct dentry, d_child)","struct dentry, d_u.d_child)",3))

# ARM seccomp filter + TSYNC support and its fork locking.
transplant("include/linux/seccomp.h","include/uapi/linux/seccomp.h")
d="kernel/seccomp.c"
s=replace(new(d),"syscall_get_arch()","syscall_get_arch(current, task_pt_regs(current))",2)
s=replace(s,"for_each_thread(caller, thread) {",
          "for (thread = next_thread(caller); thread != caller; thread = next_thread(thread)) {",2)
s,n=re.subn(r"smp_store_release\(&thread->seccomp\.filter,\s*caller->seccomp\.filter\);",
            "smp_mb();\n\t\tACCESS_ONCE(thread->seccomp.filter) = caller->seccomp.filter;",s)
assert n==1
apply(d,s)
d="include/linux/sched.h"
s=replace(old(d),"unsigned no_new_privs:1;","unsigned long atomic_flags;")
p=s.index("\n};",s.index("struct task_struct {"))+3
s=s[:p]+"\n\n"+part(new(d),"#define PFA_NO_NEW_PRIVS","static inline void task_set_no_new_privs(")+fn(new(d),"static inline void task_set_no_new_privs(")+"\n"+s[p:]
apply(d,s)
for d in ("fs/exec.c","security/apparmor/domain.c"):
    apply(d,old(d).replace("current->no_new_privs","task_no_new_privs(current)"))
d="kernel/fork.c"
s=old(d)
s=replace(s,"\tsetup_thread_stack(tsk, orig);",
          "#ifdef CONFIG_SECCOMP\n\ttsk->seccomp.filter = NULL;\n#endif\n\tsetup_thread_stack(tsk, orig);")
s=replace(s,"\tget_seccomp_filter(p);\n","")
s=replace(s,"static struct task_struct *copy_process(",fn(new(d),"static void copy_seccomp(")+"\n\nstatic struct task_struct *copy_process(")
s=replace(s,"\tspin_lock(&current->sighand->siglock);\n","\tspin_lock(&current->sighand->siglock);\n\tcopy_seccomp(p);\n")
s=replace(s,"mapping->i_mmap_writable++;","atomic_inc(&mapping->i_mmap_writable);")
apply(d,s)
# Use the target 3.10 drivers for getrandom and sealed memory files.
transplant("drivers/char/random.c","include/uapi/linux/random.h","include/linux/random.h",
           "include/linux/shmem_fs.h","include/uapi/linux/memfd.h","include/uapi/linux/fcntl.h")
d="mm/shmem.c"
s=new(d)
s=replace(s,part(s,"static int\nshmem_tmpfile(","static int shmem_mkdir("),"")
s,n=re.subn(r"^\s*\.tmpfile\s*=\s*shmem_tmpfile,\n","",s,flags=re.M)
assert n==1
apply(d,s)
d="fs/fcntl.c"
s=replace(new(d),"BUILD_BUG_ON(20 - 1","BUILD_BUG_ON(19 - 1")
s=replace(s,"O_PATH\t| __O_TMPFILE","O_PATH")
apply(d,s)
d="lib/string.c"
apply(d,old(d)+"\n"+fn(new(d),"void memzero_explicit(").replace("barrier_data(s);",'__asm__ __volatile__("": :"r"(s) :"memory");')+"\nEXPORT_SYMBOL(memzero_explicit);\n")
d="include/linux/string.h"
apply(d,replace(old(d),"#include <linux/types.h>","#include <linux/types.h>\nvoid memzero_explicit(void *s, size_t count);"))
d="include/linux/fs.h"
s=old(d)
s=re.sub(r"unsigned int\s+i_mmap_writable;",r"atomic_t i_mmap_writable;",s)
assert "atomic_t i_mmap_writable;" in s
funcs=new(d)
start="static inline int mapping_writably_mapped("
block=funcs[funcs.index(start):funcs.index("\n}",funcs.index("static inline void mapping_allow_writable("))+2]
apply(d,replace(s,fn(s,start),block))
# The memfd backport uses a signed, per-inode writable mapping count.
# Match the donor's inode_init_always, including the reset for each NEW
# address_space. A live inode's seals and write checks remain unchanged.
d="fs/inode.c"
first="\tmapping->host = inode;\n"
last="\tmapping_set_gfp_mask(mapping, GFP_HIGHUSER_MOVABLE);"
assert part(new(d),first,last)==part(old(d),first,last)+"\tatomic_set(&mapping->i_mmap_writable, 0);\n"
apply(d,rebase(d,first,last))
d="mm/mmap.c"
s=old(d)
s=replace(s,"mapping->i_mmap_writable++;","atomic_inc(&mapping->i_mmap_writable);")
s=replace(s,"mapping->i_mmap_writable--;","mapping_unmap_writable(mapping);")
s=replace(s,"int correct_wcount = 0;","int correct_wcount = 0, shared_map = 0;")
s=replace(s,"\t\tvma->vm_file = get_file(file);\n\t\terror = file->f_op->mmap(file, vma);","""\
		if (vm_flags & VM_SHARED) {
			error = mapping_map_writable(file->f_mapping);
			if (error) {
				if (correct_wcount)
					atomic_inc(&inode->i_writecount);
				goto free_vma;
			}
			shared_map = 1;
		}
		vma->vm_file = get_file(file);
		error = file->f_op->mmap(file, vma);""")
s=replace(s,"\tif (correct_wcount)\n\t\tatomic_inc(&inode->i_writecount);",
          "\tif (shared_map)\n\t\tmapping_unmap_writable(file->f_mapping);\n\tif (correct_wcount)\n\t\tatomic_inc(&inode->i_writecount);",2)
def entropy_decls(path):
    return part(new(path),"#ifdef CONFIG_HAVE_ARCH_MMAP_RND_BITS\n","#ifdef CONFIG_HAVE_ARCH_MMAP_RND_COMPAT_BITS\n")
# Android's libc names allocator mappings with PR_SET_VMA. Preserve the
# names across every vma_merge caller and in both maps and smaps.
def vma_calls(d,s):
    def calls(t): return re.findall(r"\bvma_merge\(mm,[^;{}]+?\);",t)
    before,after=calls(s),calls(new(d))
    assert len(before)==len(after)==(3 if d=="mm/mmap.c" else 1)
    for a,b in zip(before,after):
        norm=lambda t: re.sub(r"\s+","",t)
        assert norm(a)[:-2] in norm(b) and norm(b).endswith((",NULL);",",vma_get_anon_name(vma));"))
        s=replace(s,a,b)
    return s
start,end="static inline int is_mergeable_vma(","static int anon_vma_compatible("
s=replace(s,part(s,start,end),part(new(d),start,end))
s=vma_calls(d,s)
apply(d,replace(s,"#ifndef arch_mmap_check",entropy_decls(d)+"\n#ifndef arch_mmap_check"))
for d in ("mm/madvise.c","mm/mlock.c","mm/mprotect.c","mm/mempolicy.c"):
    apply(d,vma_calls(d,old(d)))
d="include/linux/mm_types.h"
s=replace(old(d),"\t\tstruct list_head nonlinear;","\t\tstruct list_head nonlinear;\n\t\tconst char __user *anon_name;")
end="#endif /* _LINUX_MM_TYPES_H */"
apply(d,replace(s,end,fn(new(d),"static inline const char __user *vma_get_anon_name(")+"\n\n"+end))
d="fs/proc/task_mmu.c"
start="static void vma_stop("
s=replace(old(d),start,fn(new(d),"static void seq_print_vma_name(")+"\n\n"+start)
start,end="\t\ttid = vm_is_stack(task, vma, is_pid);","\ndone:\n"
s=replace(s,part(s,start,end),part(new(d),start,end))
start="\tif (vma_get_anon_name(vma)) {\n\t\tseq_puts(m, \"Name:"
end="\tif (m->count < m->size)  /* vma is copied successfully */"
ix=s.index(end,s.index("static int show_smap("))
apply(d,s[:ix]+part(new(d),start,end)+s[ix:])
# Android R checks and sets the ARM mmap base randomization range at boot.
d="arch/Kconfig"
apply(d,old(d)+"\n"+part(new(d),"config HAVE_ARCH_MMAP_RND_BITS\n","config HAVE_ARCH_MMAP_RND_COMPAT_BITS\n"))
d="arch/arm/Kconfig"
s=replace(old(d),"\tselect HAVE_ARCH_KGDB\n","\tselect HAVE_ARCH_KGDB\n\tselect HAVE_ARCH_MMAP_RND_BITS if MMU\n")
apply(d,s+"\n"+part(new(d),"config ARCH_MMAP_RND_BITS_MIN\n",'#\n# The "ARM system type"'))
d="include/linux/mm.h"
s=rebase(d,"extern struct vm_area_struct *vma_merge(",";\n")
apply(d,replace(s,"extern int page_cluster;\n","extern int page_cluster;\n\n"+entropy_decls(d)))
d="kernel/sysctl.c"
marker="static struct ctl_table vm_table[] = {\n"
apply(d,replace(old(d),marker,marker+entropy_decls(d)))
d="arch/arm/mm/mmap.c"
apply(d,replace(old(d).replace("8 bits of randomness in 20 address space bits","ARM runtime-adjustable mmap randomization"),
      "(get_random_int() % (1 << 8)) << PAGE_SHIFT",
      "(get_random_long() & ((1UL << mmap_rnd_bits) - 1)) << PAGE_SHIFT"))
# Keep Samsung's build information consistent with KBUILD_BUILD_TIMESTAMP.
d="arch/arm/mach-msm/sec_debug.c"
apply(d,replace(old(d),"\t__DATE__,\n\t__TIME__\n",'\t"Jan  1 2026",\n\t"00:00:00"\n'))
# Android services express their minimal required privileges in the rc files.
# Match the 18.1 kernel capability API. Keep this kernel's ptrace hook ABI.
transplant("include/uapi/linux/prctl.h")
d="include/linux/capability.h"
apply(d,new(d).replace("struct user_namespace;\n","struct user_namespace;\nstruct user_namespace *current_user_ns(void);\n"))
d="include/linux/cred.h"
s=replace(old(d),"kernel_cap_t	cap_bset;	/* capability bounding set */",
                 "kernel_cap_t	cap_bset;	/* capability bounding set */\n\tkernel_cap_t\tcap_ambient;\t/* Ambient capability set */")
s=replace(s,"/**\n * get_new_cred -",fn(new(d),"static inline bool cap_ambient_invariant_ok(")+"\n\n/**\n * get_new_cred -")
apply(d,s)
d="security/commoncap.c"
k="int cap_capset("
apply(d,old(d)[:old(d).index(k)]+new(d)[new(d).index(k):])
d="fs/proc/array.c"
apply(d,replace(old(d),fn(old(d),"static inline void task_cap("),fn(new(d),"static inline void task_cap(")))
# In a supervised trial, capture any reboot between the start of Android and
# the one-shot recovery check, without lengthening the AOI1 command line.
d="fs/pstore/ram.c"
s=old(d)
if os.getenv("CTC_TRIAL")=="1":
    s=replace(s,"static ulong record_size = MIN_MEM_SIZE;","static ulong record_size = 262144;")
    s=replace(s,"static ulong ramoops_console_size = MIN_MEM_SIZE;","static ulong ramoops_console_size = 524288;")
    s=replace(s,"static ulong ramoops_ftrace_size = MIN_MEM_SIZE;","static ulong ramoops_ftrace_size;")
    s=replace(s,"static ulong mem_address;","static ulong mem_address = 0x9ff00000;")
    s=replace(s,"static ulong mem_size;","static ulong mem_size = 1048576;")
apply(d,s)
transplant("fs/timerfd.c")
# Match the camera GPIO indices used by IMX219/S5K5E3YX on the later HAL.
# The board has sixteen valid[] entries. Pins not declared in its own DT
# remain absent and are skipped, just as in the later Qualcomm driver.
d="include/media/msm_cam_sensor.h"
s=replace(rebase(d,"enum msm_sensor_power_seq_gpio_t {","enum msm_camera_vreg_name_t {"),
          fn(old(d),"enum msm_camera_vreg_name_t {"),fn(new(d),"enum msm_camera_vreg_name_t {"))
# The Samsung R sensor HAL includes flicker_type before the setting union.
# The ioctl command number encodes the size of this entire structure.
apply(d,replace(s,fn(old(d),"struct sensorb_cfg_data {"),fn(new(d),"struct sensorb_cfg_data {")))
core="drivers/media/platform/msm/camera_v2/"
# The R camera daemon supplies a frame ID in msm_vfe_cfg_cmd2. Use the
# matching ISP pipeline for the VFE40 from the handset's device tree.
transplant("include/media/msmb_isp.h",core+"isp/msm_isp.c",
           core+"isp/msm_isp.h",core+"isp/msm_isp[34][024].c",
           core+"isp/msm_isp_axi_util.*",core+"isp/msm_isp_util.c")
d=core+"isp/msm_buf_mgr.c"
apply(d,replace(new(d),"msm_ion_client_create(ctx_name)","msm_ion_client_create(-1, ctx_name)"))
d=core+"sensor/io/msm_camera_io_util.c"
apply(d,old(d)+"\n"+fn(new(d),"void msm_camera_io_memcpy_mb(")+"\n")
d=core+"sensor/io/msm_camera_io_util.h"
mark="void msm_camera_io_memcpy("
apply(d,replace(old(d),mark,part(new(d),"void msm_camera_io_memcpy_mb(",";")+";\n"+mark))
# The 18.1 camera daemon acknowledges a session with msm_v4l2_event_data
# rather than the entire V4L2 event. Keep the CTC power and error paths.
transplant("include/media/msmb_camera.h")
d=core+"msm.c"
anchor="static long msm_private_ioctl("
dispatch=replace(fn(new(d),anchor),"struct v4l2_event event;","struct v4l2_event event = { 0 };")
dispatch=replace(dispatch,"\tsession_id = event_data->session_id;","""\
	BUILD_BUG_ON(sizeof(struct msm_v4l2_event_data) > sizeof(event.u.data));
	if (cmd != MSM_CAM_V4L2_IOCTL_NOTIFY &&
	    cmd != MSM_CAM_V4L2_IOCTL_CMD_ACK &&
	    cmd != MSM_CAM_V4L2_IOCTL_NOTIFY_ERROR)
		return -ENOTTY;
	if (!event_data)
		return -EINVAL;
	session_id = event_data->session_id;""")
s=replace(old(d),fn(old(d),anchor),dispatch)
for mode in ("init","destroy"):
    line=f"mutex_{mode}(&session->lock);"
    s=replace(s,line,line+"\n\t"+line.replace("lock);","lock_q);"))
apply(d,s)
d=core+"msm.h"
apply(d,replace(old(d),"struct mutex lock;","struct mutex lock;\n\tstruct mutex lock_q;"))
d=core+"camera/camera.c"
apply(d,replace(old(d),"(&session->lock);","(&session->lock_q);",6))
cam=core+"sensor/"
d=cam+"io/msm_camera_dt_util.c"
s=old(d)
orig=fn(s,"int msm_camera_power_up(")
f=replace(orig,"power_up_failed:\n",'''power_up_failed:
	pr_err("CTC camera power failure step=%d type=%d index=%u result=%d\\n",
	       index, power_setting ? power_setting->seq_type : -1,
	       power_setting ? power_setting->seq_val : 0, rc);
	if (rc >= 0)
		rc = -EINVAL;
''')
f=replace(f,"if (power_setting->seq_val >= CAM_VREG_MAX) {",
          "if (power_setting->seq_val >= CAM_VREG_MAX ||\n\t\t\t    power_setting->seq_val >= ctrl->num_vreg) {")
f=replace(f,"if (!ctrl || !sensor_i2c_client) {","""BUILD_BUG_ON(SENSOR_GPIO_MAX > ARRAY_SIZE(((struct msm_camera_gpio_num_info *)0)->valid));
	if (!ctrl || !sensor_i2c_client) {""")
if os.getenv("CTC_TRIAL")=="1":
    f=replace(f,"switch (power_setting->seq_type) {","""pr_info("CTC-DIAG camera power step %d type %d index %u\\n",
			index, power_setting->seq_type, power_setting->seq_val);
		switch (power_setting->seq_type) {""",2)
s=replace(s,orig,f)
s=replace(s,"if (pd->seq_val >= CAM_VREG_MAX) {",
          "if (pd->seq_val >= CAM_VREG_MAX || pd->seq_val >= ctrl->num_vreg) {")
# No OIS supply is present on this CTC board. Preserve the timing of
# optional HAL steps without ever dereferencing a non-existent regulator.
s=replace(s,"\t\tcase SENSOR_VREG:\n\t\t\tif (power_setting->seq_val >= CAM_VREG_MAX",
          """		case SENSOR_VREG:
			if (power_setting->seq_val == CAM_VMOIS || power_setting->seq_val == CAM_VDDOIS)
				break;
			if (power_setting->seq_val >= CAM_VREG_MAX""")
s=replace(s,"\t\tcase SENSOR_VREG:\n\t\t\tmsm_camera_config_single_vreg(ctrl->dev,",
          """		case SENSOR_VREG:
			if (power_setting->seq_val >= ctrl->num_vreg)
				break;
			msm_camera_config_single_vreg(ctrl->dev,""")
s=replace(s,"if (pd->seq_val >= CAM_VREG_MAX || pd->seq_val >= ctrl->num_vreg) {",
          """if (pd->seq_val == CAM_VMOIS || pd->seq_val == CAM_VDDOIS)
				break;
			if (pd->seq_val >= CAM_VREG_MAX || pd->seq_val >= ctrl->num_vreg) {""")
apply(d,s)
d=cam+"msm_sensor_driver.c"
s=old(d)
s=replace(s,"\tint probe_fail = 0;\n","")
s=replace(s,"\t\tprobe_fail = rc;\n//\t\tgoto FREE_CAMERA_INFO;","""		s_ctrl->sensordata->slave_info = NULL;
		power_info->power_setting = NULL;
		power_info->power_down_setting = NULL;
		power_info->power_setting_size = 0;
		power_info->power_down_setting_size = 0;
		goto FREE_CAMERA_INFO;""")
s=replace(s,"\tif(probe_fail) {\n\t\trc = probe_fail;\n\t}\n","")
s=replace(s,'pr_err("%s probe succeeded", slave_info->sensor_name);','pr_info("CTC camera %.31s probe succeeded\\n", slave_info->sensor_name);')
apply(d,s)
d=cam+"cci/msm_cci.c"
s=old(d)
orig=fn(s,"static int32_t msm_cci_init(")
# Both failure paths already unreference at the shared cleanup label.
f=replace(orig,"\t\tcci_dev->ref_count--;\n\t\tCDBG(","\t\tCDBG(",2)
s=replace(s,orig,f)
orig=fn(s,"static int32_t msm_cci_config(")
f=replace(orig,"\tint32_t rc = 0;\n","""	struct cci_device *dev = v4l2_get_subdevdata(sd);
	int32_t rc = 0;
	if (!dev || !cci_ctrl)
		return -EINVAL;
	if (cci_ctrl->cmd == MSM_CCI_INIT &&
	    (!!dev->ref_count != (dev->cci_state == CCI_STATE_ENABLED))) {
		cci_ctrl->status = -EIO;
		return -EIO;
	}
	if (cci_ctrl->cmd != MSM_CCI_INIT &&
	    (dev->cci_state != CCI_STATE_ENABLED || !dev->ref_count)) {
		cci_ctrl->status = -ENODEV;
		pr_err("CTC camera CCI unavailable cmd=%d\\n", cci_ctrl->cmd);
		return -ENODEV;
	}
	if (cci_ctrl->cmd == MSM_CCI_INIT && dev->ref_count == 255) {
		cci_ctrl->status = -EBUSY;
		return -EBUSY;
	}
""")
s=replace(s,orig,f)
s=replace(s,"static long msm_cci_subdev_ioctl(","static DEFINE_MUTEX(ctc_cci_lock);\n\nstatic long msm_cci_subdev_ioctl(")
s=replace(s,"\t\trc = msm_cci_config(sd, arg);","\t\tmutex_lock(&ctc_cci_lock);\n\t\trc = msm_cci_config(sd, arg);\n\t\tmutex_unlock(&ctc_cci_lock);")
apply(d,s)
# ARM syscall numbering: preserve the two legacy scheduler holes while
# bringing up the userspace ABI. Calls 383-385 match the 18.1 tree.
transplant("arch/arm/include/uapi/asm/unistd.h")
d="arch/arm/include/asm/unistd.h"
apply(d,replace(old(d),"__NR_syscalls  (380)","__NR_syscalls  (388)"))
d="arch/arm/kernel/calls.S"
apply(d,new(d).replace("CALL(sys_sched_setattr)","CALL(sys_ni_syscall)").replace("CALL(sys_sched_getattr)","CALL(sys_ni_syscall)"))
d="include/linux/syscalls.h"
s=old(d)
s=s[:s.rfind("#endif")]+"\n"+"\n".join(re.search(r"asmlinkage long sys_"+v+r"\([^;]+;",new(d)).group(0)
                            for v in ("memfd_create","seccomp","getrandom"))+"\n\n#endif\n"
apply(d,s)
d="kernel/sys_ni.c"
apply(d,old(d)+"\ncond_syscall(sys_seccomp);\ncond_syscall(sys_memfd_create);\n")
# Restore this phone's normal reboot target for the Samsung menu reason.
d="kernel/sys.c"
s=old(d)
s=replace(s,"#include <linux/mman.h>","#include <linux/mman.h>\n#include <linux/mempolicy.h>")
anchor="SYSCALL_DEFINE5(prctl,"
s=replace(s,anchor,part(new(d),"#ifdef CONFIG_MMU\nstatic int prctl_update_vma_anon_name(",anchor)+anchor)
s=replace(s,"\tcase PR_SET_MM:","\tcase PR_SET_VMA:\n\t\terror = prctl_set_vma(arg2, arg3, arg4, arg5);\n\t\tbreak;\n\tcase PR_SET_MM:")
s=replace(s,"current->no_new_privs = 1;","task_set_no_new_privs(current);")
s=replace(s,"current->no_new_privs ? 1 : 0","task_no_new_privs(current) ? 1 : 0")
anchor="void kernel_restart(char *cmd)\n{\n"
s=replace(s,anchor,anchor+"""#ifdef CONFIG_MACH_FORTUNA_CTC
	char ctc_normal_reboot[] = "";
	if (cmd && !strcmp(cmd, "restart"))
		cmd = ctc_normal_reboot;
#endif
""")
if os.getenv("CTC_TRIAL")=="1":
    s=replace(s,"\tkernel_restart_prepare(cmd);","""	/* For a one-shot test ramdisk only. Leave p17 as the known working entry. */
	if (strstr(saved_command_line, "androidboot.init_rc=/postinstall/ctc.rc"))
		cmd = "recovery";
	kernel_restart_prepare(cmd);""")
    s+="""
#include <linux/workqueue.h>
static void ctc_trial_end(struct work_struct *work)
{
	if (system_state != SYSTEM_RUNNING)
		return;
	pr_warn("CTC-DIAG trial timeout, restarting to recovery\\n");
	sys_sync();
	kernel_restart("recovery");
}
static DECLARE_DELAYED_WORK(ctc_trial_work, ctc_trial_end);
static int __init ctc_trial_start(void)
{
	if (strstr(saved_command_line, "androidboot.init_rc=/postinstall/ctc.rc"))
		schedule_delayed_work(&ctc_trial_work, 15 * 60 * HZ);
	return 0;
}
late_initcall(ctc_trial_start);
"""
apply(d,s)
d="arch/arm/configs/msm8916_sec_fortuna_ctc_defconfig"
s=old(d)+"""
CONFIG_TASKSTATS=y
CONFIG_TASK_XACCT=y
CONFIG_TASK_IO_ACCOUNTING=y
CONFIG_SECCOMP=y
CONFIG_SECCOMP_FILTER=y
CONFIG_PROC_DEVICETREE=y
CONFIG_ARCH_MMAP_RND_BITS=16
CONFIG_ANDROID_BINDER_IPC=y
# CONFIG_ANDROID_BINDER_IPC_32BIT is not set
CONFIG_ANDROID_BINDER_DEVICES="binder,hwbinder,vndbinder"
CONFIG_CPU_FREQ_DEFAULT_GOV_PERFORMANCE=y
CONFIG_CPU_FREQ_GOV_INTERACTIVE=y
CONFIG_SWAP=y
CONFIG_ZRAM=y
CONFIG_TMPFS=y
CONFIG_FUSE_FS=y
CONFIG_ONESHOT_SYNC=y
# CONFIG_SDCARD_FS is not set
"""
if os.getenv("CTC_HW")=="1":
    # The AOI1 panel uses one mixer. R's MDP ioctl extends display_commit
    # by a second ROI and adds a color_space suffix to the overlay request.
    # Only translate the exact newer command layouts to the common prefix,
    # before the original wait / copy / validation / commit path. No change
    # to the board's sync fences, userspace pointers, DSI or panel timing.
    p="drivers/video/msm/mdss/mdss_fb.c"
    hook="static int mdss_fb_ioctl(struct fb_info *info, unsigned int cmd,\n\t\t\t unsigned long arg)\n{"
    layout="""#ifdef CONFIG_MACH_FORTUNA_CTC
struct ctc_mdp_commit_r {
	struct mdp_display_commit single;
	struct mdp_rect right_roi;
};

struct ctc_mdp_overlay_r {
	struct mdp_overlay legacy;
	uint8_t color_space;
};

static unsigned int ctc_single_panel_cmd(unsigned int cmd)
{
	BUILD_BUG_ON(sizeof(struct mdp_display_commit) != 184);
	BUILD_BUG_ON(sizeof(struct ctc_mdp_commit_r) != 200);
	BUILD_BUG_ON(sizeof(struct mdp_overlay) != 720);
	BUILD_BUG_ON(sizeof(struct ctc_mdp_overlay_r) != 724);
	switch (cmd) {
	case _IOW(MSMFB_IOCTL_MAGIC, 164, struct ctc_mdp_commit_r):
		return MSMFB_DISPLAY_COMMIT;
	case _IOWR(MSMFB_IOCTL_MAGIC, 135, struct ctc_mdp_overlay_r):
		return MSMFB_OVERLAY_SET;
	case _IOR(MSMFB_IOCTL_MAGIC, 140, struct ctc_mdp_overlay_r):
		return MSMFB_OVERLAY_GET;
	default:
		return cmd;
	}
}
#endif

"""
    body=fn(old(p),hook)
    call="""#ifdef CONFIG_MACH_FORTUNA_CTC
	cmd = ctc_single_panel_cmd(cmd);
#endif
	return mdss_fb_do_ioctl(info, cmd, arg);"""
    if os.getenv("CTC_TRIAL")=="1":
        call="""	{
		unsigned int mapped = ctc_single_panel_cmd(cmd);
		int ret = mdss_fb_do_ioctl(info, mapped, arg);
		static atomic_t logged = ATOMIC_INIT(0);
		static atomic_t errors = ATOMIC_INIT(0);
		if ((cmd != mapped && atomic_inc_return(&logged) <= 16) ||
		    (ret && atomic_inc_return(&errors) <= 20))
			pr_info("CTC-DIAG MDP cmd=%x mapped=%x result=%d\\n",
				cmd, mapped, ret);
		return ret;
	}"""
    apply(p,replace(old(p),body,layout+replace(body,"\treturn mdss_fb_do_ioctl(info, cmd, arg);",call)))
    # Adreno 306 requires the KGSL command, buffer and fence ABI used by
    # the Android 11 graphics libraries. Keep the CTC build flags, clocks
    # and the GPU's original device tree / power table.
    transplant("drivers/gpu/msm/*.h","drivers/gpu/msm/*.c",
               "include/uapi/linux/msm_kgsl.h","include/linux/msm_kgsl.h",
               "include/linux/msm_adreno_devfreq.h","include/soc/qcom/devfreq_devbw.h")
    p="drivers/gpu/msm/Makefile"
    apply(p,old(p).splitlines()[0]+"\n"+new(p)[new(p).index("msm_kgsl_core-y = \\\n\tkgsl.o"):])
    p="drivers/gpu/msm/kgsl.c"
    # 3.10.28's pm_qos_add_request always covers all cores.
    n=replace(new(p),part(new(p),"\t/*\n\t * The default request type PM_QOS_REQ_ALL_CORES","\tpm_qos_add_request(&device->pwrctrl.pm_qos_req_dma,"),"")
    if os.getenv("CTC_TRIAL")=="1":
        # Size diagnostics only for the supervised first boot.
        for key,field,count in [("alloc(entry);","size",2),("map(entry, param->fd);","len",1)]:
            hook="\ttrace_kgsl_mem_"+key
            note="""
	if (((entry->memdesc.flags & KGSL_MEMTYPE_MASK) >> KGSL_MEMTYPE_SHIFT) == KGSL_MEMTYPE_EGL_SURFACE) {
		static atomic_t calls = ATOMIC_INIT(0);
		if (atomic_inc_return(&calls) <= 64)
			pr_info("CTC-DIAG EGL @FIELD@ pid=%d requested=%u mapped=%u sg=%u\\n",
				current->tgid, (unsigned int)param->@FIELD@,
				(unsigned int)entry->memdesc.size,
				(unsigned int)entry->memdesc.sglen);
	}
""".replace("@FIELD@",field)
            n=replace(n,hook,hook+note,count)
    apply(p,n)
    # The Rev11 tree uses the direct MSM bus vote. A second vote is only
    # defined on trees that supply the optional VBIF bandwidth governor.
    p="drivers/gpu/msm/kgsl_pwrctrl.c"
    n=new(p)
    for call in (fn(n,"static unsigned int kgsl_get_bw(void)"),
                 "\tdevfreq_vbif_update_bw(ib_votes[last_vote_buslevel], ab);",
                 "\tdevfreq_vbif_register_callback(kgsl_get_bw);"):
        n=replace(n,call,"#ifdef CONFIG_DEVFREQ_GOV_MSM_GPUBW_MON\n"+call+"\n#endif")
    assert "msm_bus_scale_client_update_request(pwr->pcl, buslevel)" in n
    apply(p,n)
    p="drivers/gpu/msm/kgsl_sharedmem.c"
    # This board uses the ARM32 SCM call convention. Keep the two matching
    # allocation and release calls and their normal error handling.
    n=new(p)
    n,count=re.subn(r"\tstruct scm_desc desc(?: = \{0\})?;\n","",n)
    assert count==2
    n,count=re.subn(r"desc.args\[[0-4]\] = request\.","request.",n)
    assert count==10
    n,count=re.subn(r"\tdesc\.args\[5\] = 0;\n\tdesc\.arginfo = SCM_ARGS\([^;]+;\n","",n)
    assert count==2
    n,count=re.subn(r"\tif \(!is_scm_armv8\(\)\) \{\n\t(\tresult = scm_call\([^;]+;\n)\t\} else \{\n\t\tresult = scm_call2\([^;]+;\n\t\tresp = desc\.ret\[0\];\n\t\}",r"\1",n)
    assert count==2 and n.count('scm_call(SCM_SVC_MP, MEM_PROTECT_LOCK_ID2,')==2
    apply(p,n)
    # Honor privileged-only GPU page mappings, including read-only pages.
    p="include/linux/iommu.h"
    apply(p,replace(old(p),"struct iommu_ops;\n","#define IOMMU_PRIV\t(16)\n\nstruct iommu_ops;\n"))
    p="drivers/iommu/msm_iommu_pagetable.c"
    n=old(p)
    for level in ("FL","SL"):
        bit=level+"_AP0 | "+level+"_AP1"
        n=replace(n,"pgprot |= "+bit+";","pgprot |= prot & IOMMU_PRIV ? "+level+"_AP0 : ("+bit+");")
    apply(p,n)
    p="drivers/iommu/msm_iommu_pagetable_lpae.c"
    n=old(p)
    for bit in ("TL_AP_PR_RW","TL_AP_PR_RO"):
        n=replace(n,"#define TL_AP_RW ",next(l for l in new(p).splitlines() if l.startswith("#define "+bit))+"\n#define TL_AP_RW ")
    apply(p,replace(n,"\t*lower_attr |= (prot & IOMMU_WRITE) ? TL_AP_RW : TL_AP_RO;",part(new(p),"\tif (prot & IOMMU_PRIV)","\n}")))
    s+="""
CONFIG_NFC_PN547=y
CONFIG_NFC_PN547_8916_USE_BBCLK2=y
CONFIG_PRONTO_WLAN=y
CONFIG_PRIMA_WLAN_LFR=y
CONFIG_PRIMA_WLAN_OKC=y
CONFIG_PRIMA_WLAN_11AC_HIGH_TP=y
CONFIG_WLAN_FEATURE_11W=y
CONFIG_QCOM_VOWIFI_11R=y
CONFIG_ENABLE_LINUX_REG=y
CONFIG_WLAN_OFFLOAD_PACKETS=y
CONFIG_QCOM_TDLS=y
"""
    # Use the same built-in Pronto driver set as the Android 11 donor.
    transplant("drivers/staging/prima/**/*")
    apply("drivers/staging/Kconfig",old("drivers/staging/Kconfig")+'\nsource "drivers/staging/prima/Kconfig"\n')
    apply("drivers/staging/Makefile",old("drivers/staging/Makefile")+'\nobj-$(CONFIG_PRONTO_WLAN) += prima/\n')
    # Keep the original CTC WCNSS rail settings and supply sequence.
    # Add only the extra Pronto host APIs and the indoor channel flag.
    p="include/net/cfg80211.h"
    apply(p,replace(old(p),"IEEE80211_CHAN_NO_160MHZ	= 1<<8,","IEEE80211_CHAN_NO_160MHZ	= 1<<8,\n\tIEEE80211_CHAN_INDOOR_ONLY\t= 1<<9,"))
    p="net/wireless/reg.c"
    apply(p,replace(old(p),fn(old(p),"static u32 map_regdom_flags("),fn(new(p),"static u32 map_regdom_flags(")))
    p="include/linux/wcnss_wlan.h"
    w=replace(old(p),"int	is_pronto_vt;","int	is_pronto_vt;\n\tu32 iris_id;")
    apply(p,replace(w,"void wcnss_reset_intr(void);","""void wcnss_reset_intr(void);
void wcnss_reset_fiq(bool clk_chk_en);
int wcnss_get_iris_name(char *iris_name);
int wcnss_is_hw_pronto_ver3(void);
void wcnss_get_monotonic_boottime(struct timespec *ts);
void wcnss_dump_stack(struct task_struct *task);"""))
    p="drivers/net/wireless/wcnss/wcnss_wlan.c"
    w=old(p)+"\n"+fn(new(p),"void wcnss_get_monotonic_boottime(")+"\n"+fn(new(p),"void wcnss_dump_stack(")
    w+="""
int wcnss_is_hw_pronto_ver3(void)
{
    return penv && penv->pdev && of_property_read_bool(penv->pdev->dev.of_node, "qcom,is-pronto-v3");
}
void wcnss_reset_fiq(bool clk_chk_en)
{
    if (!penv || wcnss_hardware_type() != WCNSS_PRONTO_HW || IS_ERR_OR_NULL(penv->fiq_reg))
        return;
    if (clk_chk_en)
        wcnss_log_debug_regs_on_bite();
    else
        wcnss_pronto_log_debug_regs();
    wmb();
    __raw_writel(1 << 16, penv->fiq_reg);
}
"""
    apply(p,w)
    p="drivers/net/wireless/wcnss/wcnss_vreg.c"
    w=replace(old(p),"auto_detect = xo_auto_detect(iris_reg);","cfg->iris_id = iris_reg;\n\t\t\tauto_detect = xo_auto_detect(iris_reg);")
    w+="\n"+"\n".join(l for l in new(p).splitlines() if re.match(r"#define WCN36",l))
    apply(p,w+"\n"+fn(new(p),"int wcnss_get_iris_name(")+"\n")
    p="drivers/misc/pn547.c"
    n=old(p).replace('= clk_get(dev, "nfc_clock")','= devm_clk_get(dev, "nfc_clock")')
    n=replace(n,"\t\tclk_put(pdata->nfc_clock);","")
    n=replace(n,"if(pn547_dev->nfc_clock)\n\t\tclk_unprepare(pn547_dev->nfc_clock);",
                "if(!IS_ERR_OR_NULL(pn547_dev->nfc_clock))\n\t\tclk_disable_unprepare(pn547_dev->nfc_clock);")
    apply(p,n)
else:
    for p in ("drivers/staging/Kconfig","drivers/staging/Makefile","drivers/misc/pn547.c",
              "include/net/cfg80211.h","net/wireless/reg.c","include/linux/wcnss_wlan.h",
              "drivers/net/wireless/wcnss/wcnss_wlan.c","drivers/net/wireless/wcnss/wcnss_vreg.c"):
        apply(p,old(p))
apply(d,s)
d="arch/arm/configs/msm8916_sec_defconfig"
apply(d,replace(old(d),"CONFIG_SDCARD_FS=y","# CONFIG_SDCARD_FS is not set"))

# Correlate small EGL images with the graphics allocator, without logging
# their contents. Keep instrumentation out of all normal boot images.
d="drivers/staging/android/ion/ion_priv.h"
p="drivers/staging/android/ion/ion.c"
if os.getenv("CTC_TRIAL")=="1":
    apply(d,replace(old(d),"struct ion_buffer {","struct ion_buffer {\n\tunsigned int ctc_owner, ctc_align;\n"))
    s=replace(old(p),"\tbuffer->heap = heap;","\tbuffer->ctc_owner = current->tgid;\n\tbuffer->ctc_align = align;\n\tbuffer->heap = heap;")
    anchor="\tion_buffer_sync_for_device(buffer, attachment->dev, direction);"
    s=replace(s,anchor,"""\
	if (buffer->size == PAGE_SIZE && attachment->dev &&
	    strstr(dev_name(attachment->dev), "kgsl")) {
		static atomic_t reports = ATOMIC_INIT(0);
		if (atomic_inc_return(&reports) <= 96)
			pr_info("CTC-DIAG ION pid=%d owner=%u heap=%u align=%u flags=%lx\\n",
			    current->tgid, buffer->ctc_owner, buffer->heap->id,
			    buffer->ctc_align, (unsigned long)buffer->flags);
	}
"""+anchor)
    apply(p,s)
else:
    apply(d,old(d))
    apply(p,old(p))
