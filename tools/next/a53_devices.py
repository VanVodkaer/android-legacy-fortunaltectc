"""Peripheral and scheduling choices scoped exclusively to the no-radio Linux VM."""
import json
from pathlib import Path
def configure(root,put,device):
    # The distribution forces SIP even for products with no network devices.
    mk=Path('vendor/lineage/config/common.mk')
    s=(root/mk).read_text()
    i=s.index('# Enable SIP+VoIP on all targets')
    j=s.index('# Enable wireless Xbox',i)
    assert 'android.software.sip.voip.xml' in s[i:j] and 'PRODUCT_PACKAGES' not in s[i:j]
    put(mk,s[:i]+'# The isolated virtual target has no telephony, Wi-Fi or SIP hardware.\n'+s[j:])
    res=device/'overlay/frameworks/base/core/res/res/values/virtual_devices.xml'
    put(res,'''<resources>
    <bool name="config_voice_capable">false</bool>
    <bool name="config_sms_capable">false</bool>
    <bool name="config_built_in_sip_phone">false</bool>
</resources>
''')
    k=Path('packages/services/Telephony/sip/src/com/android/services/telephony/sip/SipUtil.java')
    s=(root/k).read_text()
    a='    public static void startSipService() {\n        Context phoneGlobalsContext = PhoneGlobals.getInstance();\n'
    assert s.count(a)==1
    put(k,s.replace(a,a+'''        // A freshly created offline guest has no WifiManager or voice service.
        if (!isVoipSupported(phoneGlobalsContext)) {
            return;
        }
'''))
    # Homogeneous TCG cores and a single emulated disk share host scheduling.
    # Upstream v1 cgroups correctly reject task moves from a different UID.
    # Retain the timer profiles. Keep the individual groups and boot profiles
    # intact for tasks setting their own policies.
    k=Path('system/core/libprocessgroup/profiles/task_profiles.json')
    profiles=json.loads((root/k).read_text())
    a=profiles['AggregateProfiles']
    assert len(a)==13
    for group in a:
        timer=[n for n in group['Profiles'] if n.startswith('TimerSlack')]
        assert len(timer)==1,group
        group['Profiles']=timer
    put(k,json.dumps(profiles,indent=2)+'\n')

