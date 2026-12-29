"""Translate available Android S common features into the separate ARM64 test .config.
No claims about Android CTS/VTS compliance of a newer upstream kernel.
"""
import os,re,sys,subprocess as sp,json
from pathlib import Path
lab=Path(os.environ['LAB'])
d=lab/'mainline-rev11'
out=d/'out'
k=d/'tree'
s=lab/'los19/kernel/configs/s/android-5.10/android-base.config'
def enabled(path):
    return set(re.findall(r'^CONFIG_(\w+)=y$',path.read_text(),re.M))
def main():
    before=enabled(out/'.config')
    base=enabled(s)
    # No radio, USB gadget profile or camera is needed to execute the test
    # programs. Do not acquire or provision any other firmware here.
    selected={item for item in base if not item.startswith(('USB_','WLAN','HID_','INPUT_JOYSTICK'))}
    extras=set('''
    CGROUPS MEMCG MEMCG_V1 CPUSETS CPUSETS_V1 CGROUP_CPUACCT CGROUP_DEVICE CGROUP_PIDS
    CGROUP_FREEZER CGROUP_SCHED FAIR_GROUP_SCHED CFS_BANDWIDTH CGROUP_BPF BLK_CGROUP
    PSI SYSVIPC PROC_FS PROC_SYSCTL HIGH_RES_TIMERS BPF_JIT BPF_SYSCALL
    NET_SCHED NET_CLS NET_CLS_ACT NET_CLS_BPF NET_ACT_BPF NET_SCH_INGRESS NET_CLS_U32
    NETFILTER NETFILTER_ADVANCED NETFILTER_XTABLES NETFILTER_XTABLES_LEGACY
    IP_NF_IPTABLES IP_NF_IPTABLES_LEGACY IP6_NF_IPTABLES IP6_NF_IPTABLES_LEGACY
    IPV6 IP_ADVANCED_ROUTER NF_CONNTRACK NF_NAT NF_CT_NETLINK NETFILTER_NETLINK
    NETFILTER_XT_MATCH_OWNER NETFILTER_XT_MATCH_QUOTA NETFILTER_XT_MATCH_BPF
    NETFILTER_XT_MATCH_ADDRTYPE NETFILTER_XT_MATCH_MARK NETFILTER_XT_MATCH_POLICY NETFILTER_XT_MATCH_SOCKET
    NETFILTER_XT_TARGET_MARK NETFILTER_XT_TARGET_CONNMARK NETFILTER_XT_TARGET_NFLOG
    IP_NF_FILTER IP6_NF_FILTER IP_NF_TARGET_REJECT IP6_NF_TARGET_REJECT IP_NF_RAW IP6_NF_RAW
    INET_DIAG INET_UDP_DIAG INET_TCP_DIAG INET_DIAG_DESTROY UNIX_DIAG NETLINK_DIAG
    IPV6_MULTIPLE_TABLES IP_MULTIPLE_TABLES XFRM XFRM_USER XFRM_INTERFACE PACKET_DIAG
    FB FB_VIRTUAL FB_MODE_HELPERS FB_DEVICE DEVTMPFS TMPFS_XATTR FS_POSIX_ACL
    DMA_SHARED_BUFFER DMABUF_HEAPS DMABUF_HEAPS_SYSTEM SYNC_FILE SW_SYNC
    RTC_CLASS RTC_DRV_PL031 RTC_HCTOSYS CONFIGFS_FS DEVTMPFS VIRTIO_MMIO VIRTIO_BLK
    TUN PACKET UNIX VETH MACVLAN DUMMY BRIDGE EROFS_FS EROFS_FS_ZIP LZ4_DECOMPRESS
    SECURITY SECURITY_NETWORK SECURITY_SELINUX SECCOMP SECCOMP_FILTER AUDIT
    '''.split())
    command=['bash','scripts/config','--file',str(out/'.config')]
    for item in sorted((selected|extras)-before):
        command.extend(['-e',item])
    if '--inspect' not in sys.argv:
        sp.run(command,cwd=k,check=True)
        sp.run(['make','ARCH=arm64','CROSS_COMPILE=aarch64-linux-gnu-','O='+str(out),'olddefconfig'],cwd=k,check=True)
    now=enabled(out/'.config')
    report={'reference':'Android S 5.10 base config used as guidance only','base_enabled':len(base),
            'satisfied_base_y':len(now&base),'base_unavailable_or_not_selected':sorted(base-now),
            'lab_additions_unavailable':sorted(extras-now)}
    (d/'android64-options.json').write_text(json.dumps(report,indent=2)+'\n')
    print('Android common y:',len(now&base),'of',len(base),'additional options unavailable',sorted(extras-now))
    required=set('PSI CPUSETS_V1 MEMCG_V1 BPF_SYSCALL CGROUP_BPF ANDROID_BINDER_IPC ANDROID_BINDERFS SECURITY_SELINUX SECCOMP_FILTER IP_NF_FILTER IP6_NF_FILTER NETFILTER_XT_MATCH_BPF NETFILTER_XT_MATCH_OWNER FB_VIRTUAL'.split())
    if not required<=now:raise RuntimeError('review '+str(sorted(required-now)))
if __name__=='__main__':main()

