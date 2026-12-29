"""Native, user-overridable regional defaults, scoped to fortunaltectc overlays."""
from ctc_source import *
import xml.etree.ElementTree as ET
import re
from urllib.parse import urlparse
d='device/samsung/fortunaltectc/'
provider='frameworks/base/packages/SettingsProvider/'
mdb=provider+'src/com/android/providers/settings/DatabaseHelper.java'
device=d+'device.mk'
src=read(d+'regional/ctc-regional.sh')
settings=dict(re.findall('^default_setting ([a-z_]+) ([^ ]+) ',src,re.M))
assert settings=={
    'captive_portal_http_url':'http://connect.rom.miui.com/generate_204',
    'captive_portal_https_url':'https://connect.rom.miui.com/generate_204',
    'captive_portal_fallback_url':'http://connectivitycheck.platform.hicloud.com/generate_204',
    'captive_portal_other_fallback_urls':'https://connectivitycheck.platform.hicloud.com/generate_204',
    'ntp_server':'ntp.aliyun.com',
}
for key,value in settings.items():
    if 'portal' in key:assert urlparse(value).path=='/generate_204'
assert 'INSERT OR IGNORE INTO global(name,value)' in read(mdb)
assert 'persist.sys.timezone=Asia/Shanghai' in read(d+'lineage_fortunaltectc.mk')
def resources(p,strings):
    e=ET.Element('resources')
    for k,v in strings.items():
        ET.SubElement(e,'string',name=k,translatable='false').text=v
    ET.indent(e,space='    ')
    save(p,'<?xml version="1.0" encoding="utf-8"?>\n'+ET.tostring(e,encoding='unicode',short_empty_elements=False)+'\n')
    ET.parse(path(p))
for overlay in [False,True]:
    resources((d+'overlay/' if overlay else '')+provider+'res/values/regional_defaults.xml',
        {'def_oem_'+k:(v if overlay else '') for k,v in settings.items()})
resources(d+'overlay/frameworks/base/core/res/res/values/ctc_time.xml',{'config_ntpServer':settings['ntp_server']})
resources(d+'overlay/frameworks/base/core/res/res/values-mcc460/ctc_time.xml',{'config_ntpServer':settings['ntp_server']})
sub='    private void loadGlobalSettings(SQLiteDatabase db) {'
helper='''    // An OEM can provide initial connectivity and time values via resource overlays.
    // Empty resources leave the platform values untouched. As with other defaults,
    // these are consumed only during INSERT OR IGNORE database initialization.
    private void loadOptionalOemDefaults(SQLiteStatement stmt, Resources res) {
'''
for k in settings:
    helper+='''        {
            String value = res.getString(R.string.def_oem_%s);
            if (!value.isEmpty()) loadSetting(stmt, "%s", value);
        }
'''%(k,k)
helper+='    }\n\n'
replace(mdb,sub,helper+sub)
anchor='            loadBooleanSetting(stmt, Settings.Global.AIRPLANE_MODE_ON,'
replace(mdb,anchor,'            loadOptionalOemDefaults(stmt, res);\n\n'+anchor)
s=read(device)
if 'regional/ctc-regional' in s:
    base='vendor/samsung/fortunaltectc/proprietary/vendor/lib/libsec-ril-dsds.so:$(TARGET_COPY_OUT_VENDOR)/lib/libsec-ril-dsds.so'
    assert s.count(base)==1 and s.endswith('$(TARGET_COPY_OUT_SYSTEM)/etc/init/ctc-regional.rc\n')
    save(device,s[:s.index(base)]+base+'\n')
assert 'ctc-regional' not in read(device)
assert read(mdb).count('loadOptionalOemDefaults(stmt, res);')==1
assert 'DEVICE_PACKAGE_OVERLAYS += device/samsung/fortunaltectc/overlay' in read(device)
print('5 CTC defaults, Shanghai time, no startup shell service')
export()

