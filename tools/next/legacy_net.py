"""Integrate the tested QTAGUID/iptables path for this exact Samsung 3.10.28 target only."""
from ctc_source import *
import re
here=Path(__file__).parent
top=lab.parent
sv='system/netd/server/'
inc='system/bpf/libbpf_android/include/'
filt='bpf/CtcTraffic.h'
use='ctc_legacy::useQtaguid()'
checks=(top/'k11bobj/.config').read_text().splitlines()
for c in ('ANDROID_PARANOID_NETWORK','NETFILTER_XT_MATCH_QTAGUID','NETFILTER_XT_MATCH_QUOTA2',
          'NETFILTER_XT_MATCH_POLICY','IP_NF_FILTER','IP6_NF_FILTER','IP_NF_TARGET_REJECT','IP6_NF_TARGET_REJECT'):
    assert 'CONFIG_'+c+'=y' in checks,c
assert re.search(r'<permission name="android.permission.INTERNET"\s*>\s*<group gid="inet"',read('frameworks/base/data/etc/platform.xml'))
assert 'ANDROID_RULES unprivileged=2 loopback=12 PASS' in (lab/'logs/vm32-net-02.log').read_text()
stage=saved/'legacy-stage'
files={}
def load(n):
    if n not in files:
        src=initial/n
        files[n]=src.read_text() if src.exists() else read(n)
    return files[n]
def sub(n,a,b):
    s=load(n)
    assert s.count(a)==1,(n,a,s.count(a))
    files[n]=s.replace(a,b)
def insert_func(n,func,what,before=None):
    s=load(n)
    start=s.index(func+'(')
    pos=s.index('{',start)+1
    if before is not None:
        pos=s.index(before,pos)
        assert '\n}' not in s[start:pos],func
        files[n]=s[:pos]+what+'\n'+s[pos:]
    else:files[n]=s[:pos]+'\n'+what+s[pos:]
def include(n,base,extra=''):
    sub(n,base,base+'\n#include "bpf/CtcTraffic.h"'+extra)
files[inc+'bpf/CtcTarget.h']=(here/'CtcTarget.h').read_text()
files[inc+filt]='''// SPDX-License-Identifier: Apache-2.0
#pragma once
#include <sys/utsname.h>
#include <android-base/properties.h>
#include "bpf/CtcTarget.h"

namespace ctc_legacy {
inline bool useQtaguid() {
    static const bool selected = [] {
        struct utsname uts = {};
        if (uname(&uts) != 0) return false;
        const std::string device = android::base::GetProperty("ro.product.device", "");
        return isTarget(device, uts.release) ||
               isVirtualTarget(device, uts.release, android::base::GetProperty("ro.hardware", ""));
    }();
    return selected;
}
}  // namespace ctc_legacy
'''
files[sv+'CtcLegacyPolicy.h']=(here/'CtcLegacyPolicy.h').read_text()
# On this kernel the BPF filesystem and kernel API do not exist. Do not signal
# bpf.progs_loaded on this path. Netd checks the legacy controls at startup.
loader='system/bpf/bpfloader/BpfLoader.cpp'
include(loader,'#include <libbpf_android.h>')
insert_func(loader,'int main','''    if (ctc_legacy::useQtaguid()) {
        ALOGI("SM-G5309W: XT_QTAGUID and iptables will be initialized by netd");
        return 0;
    }''')
main=sv+'main.cpp'
include(main,'#include <libbpf_android.h>')
sub(main,'    android::bpf::waitForProgsLoaded();','    if (!ctc_legacy::useQtaguid()) android::bpf::waitForProgsLoaded();')
ctl=sv+'Controllers.cpp'
include(ctl,'#include "Controllers.h"')
sub(ctl,'    createChildChains(V4V6, "filter", "INPUT", FILTER_INPUT, true);','''    auto inputChains = FILTER_INPUT;
    if (ctc_legacy::useQtaguid()) inputChains.insert(inputChains.end() - 1, "fw_ctc_in");
    createChildChains(V4V6, "filter", "INPUT", inputChains, true);''')
fw=sv+'FirewallController.cpp'
include(fw,'#include "bpf/BpfUtils.h"')
sub(fw,'''    // mUseBpfOwnerMatch should be removed, but it is still depended upon by test code.
    mUseBpfOwnerMatch = true;''','''    // For 3.10.28 use the existing netd per-UID iptables firewall backend.
    mUseBpfOwnerMatch = !ctc_legacy::useQtaguid();''')
bw=sv+'BandwidthController.cpp'
bh=sv+'BandwidthController.h'
include(bw,'#include "bpf/BpfUtils.h"','\n#include "CtcLegacyPolicy.h"')
sub(bh,'    std::set<std::string> mSharedQuotaIfaces;', '''    std::set<std::string> mSharedQuotaIfaces;
    std::set<uint32_t> mCtcDenied;
    std::set<uint32_t> mCtcAllowed;''')
insert_func(bw,'std::vector<std::string> getBasicAccountingCommands','''    if (ctc_legacy::useQtaguid()) {
        return ctc_legacy::accounting(uidBillingMask, MAX_SYSTEM_UID, AID_CLAT);
    }''')
insert_func(bw,'int BandwidthController::enableBandwidthControl','''    mCtcDenied.clear();
    mCtcAllowed.clear();''')
insert_func(bw,'int BandwidthController::manipulateSpecialApps','''    if (ctc_legacy::useQtaguid()) {
        if (matchType != PENALTY_BOX_MATCH && matchType != HAPPY_BOX_MATCH) return -EINVAL;
        if (op != IptOpInsert && op != IptOpDelete) return -EINVAL;
        auto deny = mCtcDenied;
        auto allow = mCtcAllowed;
        auto& entries = matchType == PENALTY_BOX_MATCH ? deny : allow;
        for (uint32_t uid : appUids) {
            if (op == IptOpInsert) entries.insert(uid);
            else entries.erase(uid);
        }
        bool rollbackFailed = false;
        int rc = ctc_legacy::applyPolicy(
                ctc_legacy::metered(mCtcDenied, mCtcAllowed, MAX_SYSTEM_UID),
                ctc_legacy::metered(deny, allow, MAX_SYSTEM_UID),
                [](const std::string& batch) { return iptablesRestoreFunction(V4V6, batch, nullptr); },
                &rollbackFailed);
        if (rollbackFailed) ALOGE("Unable to restore previous metered UID policy");
        if (rc != 0) return -EREMOTEIO;
        mCtcDenied.swap(deny);
        mCtcAllowed.swap(allow);
        return 0;
    }''')
tc=sv+'TrafficController.cpp'
th=sv+'TrafficController.h'
include(tc,'#include "qtaguid/qtaguid.h"','\n#include "CtcLegacyPolicy.h"\n#include "NetdConstants.h"\n#include <net/if.h>\n#include <unistd.h>')
sub(th,'#include <linux/bpf.h>','#include <linux/bpf.h>\n#include <map>')
sub(th,'    std::set<uid_t> mPrivilegedUser GUARDED_BY(mMutex);','''    std::set<uid_t> mPrivilegedUser GUARDED_BY(mMutex);
    std::map<uint32_t, std::string> mCtcIngress GUARDED_BY(mMutex);
    netdutils::Status setCtcIngress(std::map<uint32_t, std::string> desired) REQUIRES(mMutex);''')
insert_func(tc,'Status TrafficController::start','''    if (ctc_legacy::useQtaguid()) {
        if (access("/proc/net/xt_qtaguid/ctrl", W_OK) != 0) {
            return statusFromErrno(errno, "Cannot access required kernel UID accounting controls");
        }
        if (access("/dev/xt_qtaguid", R_OK) != 0) {
            return statusFromErrno(errno, "Cannot access required kernel socket tracking device");
        }
        ALOGI("Using kernel INET group checks, xt_qtaguid and iptables owner policies");
        return netdutils::status::ok;
    }''')
for func,call,before in [
    ('tagSocket','legacy_tagSocket(sockFd, tag, uid)','    uint64_t sock_cookie = getSocketCookie('),
    ('untagSocket','legacy_untagSocket(sockFd)','    uint64_t sock_cookie = getSocketCookie('),
    ('setCounterSet','legacy_setCounterSet(counterSetNum, uid)','    // The default counter set'),
    ('deleteTagData','legacy_deleteTagData(tag, uid)','    // First we go through the cookieTagMap')]:
    insert_func(tc,'int TrafficController::'+func,'    if ('+use+') return '+call+';',before)
insert_func(tc,'int TrafficController::addInterface','''    // xt_qtaguid tracks interfaces in the kernel using the netdevice notifier.
    if (ctc_legacy::useQtaguid()) return 0;''','    strlcpy(iface.name, name, sizeof(IfaceValue));')
# All public firewall and bandwidth calls go through their concrete iptables
# implementations above. Direct eBPF map manipulation is explicitly unsupported.
for f in ('changeUidOwnerRule','replaceUidOwnerMap','toggleUidOwnerMap'):
    insert_func(tc,'int TrafficController::'+f,'    if ('+use+') return -EOPNOTSUPP;')
for f in ('updateUidOwnerMap','swapActiveStatsMap'):
    insert_func(tc,'Status TrafficController::'+f,'''    if (ctc_legacy::useQtaguid()) {
        return statusFromErrno(EOPNOTSUPP, "This kernel uses the netfilter backend");
    }''')
sub(tc,'Status TrafficController::addUidInterfaceRules(const int iif,','''Status TrafficController::setCtcIngress(std::map<uint32_t, std::string> desired) {
    bool rollbackFailed = false;
    int rc = ctc_legacy::applyPolicy(
            ctc_legacy::ingress(mCtcIngress), ctc_legacy::ingress(desired),
            [](const std::string& batch) { return execIptablesRestore(V4V6, batch); },
            &rollbackFailed);
    if (rollbackFailed) ALOGE("Unable to restore previous UID ingress policy");
    if (rc != 0) return statusFromErrno(EREMOTEIO, "Cannot apply UID ingress policy");
    mCtcIngress.swap(desired);
    return netdutils::status::ok;
}

Status TrafficController::addUidInterfaceRules(const int iif,''')
insert_func(tc,'Status TrafficController::addUidInterfaceRules','''    if (ctc_legacy::useQtaguid()) {
        char name[IF_NAMESIZE] = {};
        if (!if_indextoname(iif, name) || !ctc_legacy::safeInterface(name)) {
            return statusFromErrno(ENODEV, "Invalid UID ingress interface");
        }
        auto desired = mCtcIngress;
        for (auto uid : uidsToAdd) {
            if (uid < 0) return statusFromErrno(EINVAL, "Invalid UID");
            desired[uid] = name;
        }
        return setCtcIngress(std::move(desired));
    }''','    for (auto uid : uidsToAdd) {')
insert_func(tc,'Status TrafficController::removeUidInterfaceRules','''    if (ctc_legacy::useQtaguid()) {
        auto desired = mCtcIngress;
        for (auto uid : uidsToDelete) {
            if (uid < 0) return statusFromErrno(EINVAL, "Invalid UID");
            desired.erase(uid);
        }
        return setCtcIngress(std::move(desired));
    }''','    for (auto uid : uidsToDelete) {')
sub(tc,'''            mPrivilegedUser.erase(uid);
            Status ret = mUidPermissionMap.deleteValue(uid);''','''            mPrivilegedUser.erase(uid);
            if (ctc_legacy::useQtaguid()) continue;
            Status ret = mUidPermissionMap.deleteValue(uid);''')
sub(tc,'        if (permission != INetd::PERMISSION_INTERNET) {','''        // On this kernel android.permission.INTERNET is enforced by the INET group,
        // not by a BPF map. Keep the privileged UID set above in both cases.
        if (ctc_legacy::useQtaguid()) continue;
        if (permission != INetd::PERMISSION_INTERNET) {''')
sub(tc,'    ScopedIndent indentPreBpfModule(dw);','''    if (ctc_legacy::useQtaguid()) {
        dw.println("SM-G5309W: xt_qtaguid, iptables, INET group, UID interfaces: %zu",
                   mCtcIngress.size());
        return;
    }
    ScopedIndent indentPreBpfModule(dw);''')
for method in ('tagSocket','setCounterSet','deleteTagData'):
    body=files[tc].split('int TrafficController::'+method+'(',1)[1].split('\n}',1)[0]
    assert body.index('hasUpdateDeviceStatsPermission')<body.index('legacy_')
for n,s in files.items():
    assert n.startswith(('system/netd/','system/bpf/'))
    dest=stage/n
    dest.parent.mkdir(exist_ok=True,parents=True)
    dest.write_text(s)
    if 'apply' in sys.argv:save(n,s)
print('Legacy netfilter files',len(files),'applied' if 'apply' in sys.argv else 'staged')
if 'apply' in sys.argv:export()

