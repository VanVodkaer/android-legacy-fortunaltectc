"""Compile the real provider methods against a resource fixture and replay the INSERT into SQLite."""
from ctc_source import *
import re,subprocess as sp,sqlite3,xml.etree.ElementTree as ET, tempfile
d='device/samsung/fortunaltectc/'
provider='frameworks/base/packages/SettingsProvider/'
src=read(provider+'src/com/android/providers/settings/DatabaseHelper.java')
def method(name):
    i=src.index('    private void '+name+'(')
    return src[i:src.index('\n    }',i)+6]
fn=method('loadOptionalOemDefaults')+'\n'+method('loadSetting')
assert 'loadOptionalOemDefaults(stmt, res);' in method('loadGlobalSettings')
key='INSERT OR IGNORE INTO global(name,value)'
assert key in method('loadGlobalSettings') and ' VALUES(?,?);' in method('loadGlobalSettings')
def vals(p):return {e.get('name'):e.text or '' for e in ET.parse(path(p)).getroot()}
name=provider+'res/values/regional_defaults.xml'
base=vals(name);dev=vals(d+'overlay/'+name)
assert sorted(base)==sorted(dev) and len(dev)==5 and not any(base.values())
jdk=lab/'los19/prebuilts/jdk/jdk11/linux-x86/bin'
java='''import java.util.*;
public class VerifyDefaults {
 static class R { static class string {
'''+'\n'.join('   static final int '+k+' = '+str(i)+';' for i,k in enumerate(base))+'''
 }}
 static class Resources {
    String[] inputs;
    Resources(String[] data) { inputs=data; }
    String getString(int n) { return inputs[n]; }
 }
 static class SQLiteStatement {
    String[] data=new String[3];
    void bindString(int i, String v) { data[i]=v; }
    void execute() { System.out.println(data[1]+"="+data[2]); }
 }
'''+fn+'''
 public static void main(String[] args){
   new VerifyDefaults().loadOptionalOemDefaults(new SQLiteStatement(), new Resources(args));
 }
}
'''
with tempfile.TemporaryDirectory(dir=lab) as temp:
    t=Path(temp)
    (t/'VerifyDefaults.java').write_text(java)
    sp.run([jdk/'javac','-g:none','-encoding','UTF-8','VerifyDefaults.java'],check=True,cwd=t)
    def run(data):
        lines=sp.check_output([jdk/'java','-cp','.', 'VerifyDefaults',*[data[k] for k in base]],cwd=t,text=True)
        return dict(x.split('=',1) for x in lines.splitlines())
    assert run(base)=={}
    custom=run(dev)
assert custom==dict(re.findall(r'^default_setting ([a-z_]+) ([^ ]+) ',read(d+'regional/ctc-regional.sh'),re.M))
c=sqlite3.connect(':memory:')
c.execute('CREATE TABLE global (_id INTEGER PRIMARY KEY, name TEXT UNIQUE, value TEXT)')
key+=' VALUES(?,?);'
def invoke():
    c.executemany(key,custom.items())
    return dict(c.execute('SELECT name,value FROM global'))
assert invoke()==custom and invoke()==custom
c.execute("UPDATE global SET value='user.time.invalid' WHERE name='ntp_server'")
c.execute("UPDATE global SET value='https://local.invalid/check' WHERE name='captive_portal_https_url'")
test=invoke()
assert test['ntp_server']=='user.time.invalid' and test['captive_portal_https_url']=='https://local.invalid/check'
assert len(test)==5
network='packages/modules/NetworkStack/src/com/android/server/connectivity/NetworkMonitor.java'
n=read(network)
assert 'CAPTIVE_PORTAL_HTTPS_URL' in n and 'CAPTIVE_PORTAL_FALLBACK_URL' in n
assert 'mDependencies.getSetting(context, symbol, null)' in n
assert 'Settings.Global.NTP_SERVER' in read('frameworks/base/core/java/android/util/NtpTrustedTime.java')
for qual in ('values','values-mcc460'):
    assert vals(d+'overlay/frameworks/base/core/res/res/'+qual+'/ctc_time.xml')['config_ntpServer']==custom['ntp_server']
assert 'Asia/Shanghai' in read(d+'lineage_fortunaltectc.mk')
out={'scope':'JDK11 resource fixture, SettingsProvider method source, in-memory SQLite. Not device boot.',
     'empty_defaults_for_other_targets':True,'ctc_defaults':custom,
     'unchanged_after_second_load':True,'custom_settings_preserved':True,
     'time_zone':'Asia/Shanghai','ntp_overlay_qualifiers':['default','mcc460']}
(lab/'logs/region12.json').write_text(json.dumps(out,indent=2)+'\n')
print('REGION PASS 5 defaults, deduplication, 2 existing values preserved, NTP, zone')

