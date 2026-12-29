"""Capability fixes for the exact Rev11 Linux builds on Android 12L, staged before integration."""
from ctc_source import *
import re
out=lab/'compat32/source'
ART='art/libartbase/base/memfd.cc'
SETUP='system/core/libprocessgroup/setup/cgroup_map_write.cpp'
GROUP='system/core/libprocessgroup/processgroup.cpp'
def old(path):
    original=initial/path
    return original.read_text() if original.exists() else read(path)
def stage():
    status=(lab/'logs/fd32.log').read_text(errors='replace')
    assert 'MEMFD nr=385 modes=plain,sealed size=8192 two_views=ok future_write_seal=ok PASS' in status
    for f in ['mm/shmem.c','arch/arm/kernel/calls.S','arch/arm/include/uapi/asm/unistd.h','include/uapi/linux/fcntl.h']:
        assert (lab/'arm32/kernel'/f).read_bytes()==(lab/'sid32/kernel'/f).read_bytes()
    for f in [lab/'arm32/config.virt',lab/'sid32/board-fixed/config']:
        cfg=f.read_text()
        assert all('CONFIG_'+n+'=y\n' in cfg for n in ['CGROUPS','CGROUP_CPUACCT','SHMEM','TMPFS'])
        assert all('CONFIG_'+n+'=y\n' not in cfg for n in ['CPUSETS','MEMCG','BLK_CGROUP'])
        assert 'CONFIG_CGROUP_SCHED=y\n' in cfg and 'CONFIG_FAIR_GROUP_SCHED=y\n' in cfg
    files={}
    src=old(ART)
    anchor='int memfd_create(const char* name, unsigned int flags) {\n'
    assert src.count(anchor)==1
    helper='''// Both named AArch32 trees carry the complete shmem memfd + sealing backport.
// Do not infer the feature on any other pre-3.17 kernel.
static bool HasCtcMemfdBackport(const struct utsname& uts) {
#if defined(__BIONIC__) && defined(__arm__) && __NR_memfd_create == 385
  return strcmp(uts.machine, "armv7l") == 0 &&
         (strcmp(uts.release, "3.10.28-g5309w-r") == 0 ||
          strcmp(uts.release, "3.10.28-ctc32-virt") == 0);
#else
  (void)uts;
  return false;
#endif
}

'''
    gate='(major < kRequiredMajor || (major == kRequiredMajor && minor < kRequiredMinor))) {'
    assert src.count(gate)==1
    src=src.replace(anchor,helper+anchor)
    files[ART]=src.replace(gate,'('+gate[:-3]+'\n       && !HasCtcMemfdBackport(uts))) {')
    su=old(SETUP)
    assert su.count('#include <unistd.h>')==1
    su=su.replace('#include <unistd.h>','#include <unistd.h>\n#include <sys/utsname.h>')
    anchor='''    // load vendor cgroup descriptors if the file exists'''
    gate='''static bool CtcLegacyCgroupBoard() {
#if defined(__BIONIC__) && defined(__arm__)
    struct utsname ctc_kernel = {};
    return uname(&ctc_kernel) == 0 && strcmp(ctc_kernel.machine, "armv7l") == 0 &&
        android::base::GetProperty("ro.product.device", "") == "fortunaltectc" &&
        (strcmp(ctc_kernel.release, "3.10.28-g5309w-r") == 0 ||
         (strcmp(ctc_kernel.release, "3.10.28-ctc32-virt") == 0 &&
          android::base::GetProperty("ro.hardware", "") == "ctcvirt"));
#else
    return false;
#endif
}

'''
    start='static bool ReadDescriptorsFromFile('
    assert su.count(start)==1
    su=su.replace(start,gate+start)
    h='''    // Samsung 3.10.28 has CPU scheduling and accounting, no unified
    // hierarchy, cpuset, blkio or memory controllers. Expose just the real
    // ones. This does not disable the kernel's cgroup v1 freezer.
    if (CtcLegacyCgroupBoard()) {
        descriptors->erase(CGROUPV2_CONTROLLER_NAME);
        descriptors->erase("freezer");
        descriptors->erase("cpuset");
        descriptors->erase("memory");
        descriptors->erase("blkio");
        Json::Value cpuacct;
        cpuacct["Path"] = "/acct";
        cpuacct["Mode"] = "0755";
        // The pre-existing mount point is on read-only storage. The live
        // hierarchy gets its owner only after mount succeeds.
        MergeCgroupToDescriptors(descriptors, cpuacct, "cpuacct", "", 1);
        LOG(INFO) << "CTC: selected cpuacct v1 for process groups";
    }

'''
    assert su.count(anchor)==1
    su=su.replace(anchor,h+anchor)
    where='    if (result < 0) {\n        bool optional = controller->flags()'
    assert su.count(where)==1
    mount='''    // Match the 12L process-group owner's identity on the *mounted*
    // cpuacct root. Never change the files in /acct or the rootfs itself.
    if (result == 0 && !strcmp(controller->name(), "cpuacct") &&
        !strcmp(controller->path(), "/acct") && CtcLegacyCgroupBoard()) {
        const passwd* system_user = getpwnam("system");
        if (!system_user || lchown("/acct", system_user->pw_uid, system_user->pw_gid) != 0) {
            PLOG(ERROR) << "Failed to set cpuacct owner";
            return false;
        }
    }

'''
    files[SETUP]=su.replace(where,mount+where)
    src=old(GROUP)
    anchor='void removeAllProcessGroups() {'
    helper='''// Keep explicit cgroup2 queries truthful. Only the internal process-group
// tree can use a legacy, mounted /acct hierarchy instead of cgroup2.
static const char* ProcessGroupControllerName() {
    const auto& map = CgroupMap::GetInstance();
    if (!map.FindController(CGROUPV2_CONTROLLER_NAME).HasValue()) {
        auto controller = map.FindController("cpuacct");
        if (controller.IsUsable() && controller.version() == 1 &&
            !strcmp(controller.path(), "/acct")) {
            return "cpuacct";
        }
    }
    return CGROUPV2_CONTROLLER_NAME;
}

'''
    assert src.count('CgroupGetControllerPath(CGROUPV2_CONTROLLER_NAME,')==3 and src.count(anchor)==1
    src=src.replace('CgroupGetControllerPath(CGROUPV2_CONTROLLER_NAME,','CgroupGetControllerPath(ProcessGroupControllerName(),')
    for var in ['hierarchy_root_path','cgroup']:
        oldcall='    CgroupGetControllerPath(ProcessGroupControllerName(), &'+var+');'
        assert src.count(oldcall)==1
        src=src.replace(oldcall,'    if (!CgroupGetControllerPath(ProcessGroupControllerName(), &'+var+')) return -ENODEV;')
    src=src.replace('if (CgroupGetControllerPath("memory", &path)) {','if (isMemoryCgroupSupported() && CgroupGetControllerPath("memory", &path)) {')
    # stat(2) returns -1 on failure. Do not read an uninitialized struct.
    find='if (stat(cgroup.c_str(), &cgroup_stat) == 1) {'
    assert src.count(find)==1 and src.count('cgroup_mode = cgroup_stat.st_mode;')==1
    src=src.replace(find,'if (stat(cgroup.c_str(), &cgroup_stat) != 0) {\n        int error = errno;')
    src=src.replace('PLOG(ERROR) << "Failed to get stats for " << cgroup;', 'PLOG(ERROR) << "Failed to get stats for " << cgroup;\n        return -error;')
    src=src.replace('cgroup_mode = cgroup_stat.st_mode;', '''// Keep the R11.2 per-UID and per-process mode on the legacy tree.
        cgroup_mode = cgroup == "/acct" ? 0750 : cgroup_stat.st_mode;''')
    found='    return createProcessGroupInternal(uid, initialPid, cgroup);'
    assert src.count(found)==1
    src=src.replace(found,'''    // The system_server startup sweep can reap an empty group between
    // mkdir and writing the PID. Only retry a vanished legacy directory,
    // once. Permission failures and exhausted resources always propagate.
    const int status = createProcessGroupInternal(uid, initialPid, cgroup);
    if (status == -ENOENT && cgroup == "/acct") {
        LOG(WARNING) << "Retrying concurrent removal of cpuacct group " << initialPid;
        return createProcessGroupInternal(uid, initialPid, cgroup);
    }
    return status;''')
    files[GROUP]=src.replace(anchor,helper+anchor)
    for n,s in files.items():
        f=out/n
        f.parent.mkdir(parents=True,exist_ok=True)
        if not f.is_file() or f.read_text()!=s:f.write_text(s)
    return files
if __name__=='__main__':
    files=stage()
    if '--apply' in sys.argv:
        for n,s in files.items():
            assert read(n) in (s,old(n)),n
            save(n,s)
        export()
    print('Prepared',len(files),'ARM runtime source changes')

