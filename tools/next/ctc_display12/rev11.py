# SPDX-License-Identifier: Apache-2.0
"""Rev11 power-supply labels for the standard Health 2.1 service and one Go home.
The only updated app is our Trebuchet, keeping its signer. The compiled policy,
charging parameters and radio firmware are unchanged. No live device access.
"""
from pathlib import Path
import os, re, subprocess as sp, tempfile, xml.etree.ElementTree as et
import mdp
from mdp import sha, check

LAUNCHER='/system/system_ext/priv-app/TrebuchetQuickStepGo/TrebuchetQuickStepGo.apk'
APK='7a6ebf5dd920bee907db436ac1e7d47a1f6b26c8c5f9816d8f06d81ecbf07052'
HOME='/system/etc/sysconfig/ctc-compact-home.xml'
GO='com.android.launcher3.Launcher3QuickStepGo'
EXTRA='com.android.launcher3.uioverrides.QuickstepLauncher'
SYSTEM='com.android.launcher3'
B='u:object_r:sysfs_battery_supply:s0'
U='u:object_r:sysfs_usb_supply:s0'
S='/sys/devices/battery.80/power_supply/'
# Battery platform numbers are allocated by this board's kernel at boot.
# Match only the four actual Android supply classes on that controller.
STEM=r'/sys/devices/battery\.[0-9]+/power_supply/'
NAMES=('type','status','capacity','present','health','voltage_now','voltage_avg',
       'current_now','current_avg','charge_counter','charge_full','charge_full_design',
       'cycle_count','temp','technology','capacity_level','time_to_full_now','scope','uevent')
EXTERNAL=('type','online','current_max','voltage_max','scope','uevent')
CURRENT='f841e47fc19f5c04895b87c7ad044bc8aabac361f6557ab1e50ef40d3e596778'
def power(fs):
    src=fs.read(mdp.FC)
    check(sha(src)==CURRENT and sha(fs.read(mdp.POLICY))==mdp.OLD_POLICY,'Rev11 panel revision')
    add=[]
    paths={}
    for name,leaves,label in [('battery',NAMES,B),('usb',EXTERNAL,U),('ac',EXTERNAL,B),('wireless',EXTERNAL,B)]:
        add.append(STEM+name+'(/('+'|'.join(leaves)+'))?    '+label)
        paths[S+name]=label
        for leaf in leaves:paths[S+name+'/'+leaf]=label
    new=src.rstrip(b'\n')+b'\n'+('\n'.join(add)+'\n').encode('ascii')
    others=[S+'ps/type',S+'battery/call',S+'battery/batt_temp_table',S+'battery/wifi',
        S+'battery/charging_enabled',S+'battery/voltage_now/extra',S+'ac/current_set',
        S+'bat/voltage_now',S.replace('battery.80','batteryX80')+'battery/status',
        S.replace('battery.80','battery.')+'battery/type',S+'usb/online0',
        '/sys/devices/soc.0/78d9000.usb/power_supply/msm-usb/online',
        '/sys/devices/soc.0/i2c.68/i2c-10/10-0035/power_supply/sec-fuelgauge/capacity',
        mdp.MDP,mdp.ALIAS,mdp.LED]
    positive=list(paths)
    orig=mdp.lookup(src,positive+others)
    after=mdp.lookup(new,positive+others)
    check(all(orig[k] is None and after[k]==v for k,v in paths.items()),'target power labels')
    check(all(after[k]==orig[k] for k in others),'unrelated node label')
    check(after[mdp.MDP]==mdp.CONTEXT,'preserve MDP')
    check(mdp.lookup(new,[S.replace('80','81')+'battery/status'])[S.replace('80','81')+'battery/status']==B,'kernel platform ID')
    fs.replace(mdp.FC,new)
    check(fs.read(mdp.FC)==new and fs.meta(mdp.FC)==('100644','0','0',b'u:object_r:vendor_configs_file:s0\0'),'labels preserved')
    return dict(source=sha(src),current=sha(new),policy=mdp.OLD_POLICY,files=sorted(paths),rules=add,unaffected=others)

def homes(fs,tool):
    check(not fs.exists(HOME) and sha(fs.read(LAUNCHER))==APK,'known launcher')
    with tempfile.TemporaryDirectory() as d:
        a=Path(d)/'Home.apk'
        a.write_bytes(fs.read(LAUNCHER))
        m=sp.check_output([tool,'dump','xmltree','--file','AndroidManifest.xml',a],text=True)
        check('package="com.android.launcher3"' in m,'package')
        components=[]
        for block in re.split(r'\n\s*E: (?:activity|activity-alias)\b',m)[1:]:
            if 'android.intent.category.HOME"' not in block:continue
            match=re.search(r'android:name(?:\([^)]*\))?="([^"]+)"',block)
            check(match and 'android.intent.action.MAIN"' in block and
                  re.search(r'android:enabled\([^)]*\)=true',block),'enabled MAIN')
            components.append(match[1])
    check(sorted(components)==sorted([GO,EXTRA]),'two exposed desktop components')
    # SystemConfig applies this default at scan time, before the first user
    # starts the launcher. The duplicate activity class is still present for Go.
    t=('/system/etc/sysconfig/framework-sysconfig.xml')
    spec=('<?xml version="1.0" encoding="utf-8"?>\n'
          '<config>\n    <component-override package="'+SYSTEM+'">\n'
          '        <component class="'+EXTRA+'" enabled="false" />\n'
          '    </component-override>\n</config>\n').encode()
    fs.replace(HOME,spec,template=t)
    check(fs.read(HOME)==spec and fs.meta(HOME)==fs.meta(t),'override file')
    root=et.fromstring(fs.read(HOME))
    flags={v.get('class'):v.get('enabled') for v in root.findall("./component-override[@package='com.android.launcher3']/component")}
    kept=[v for v in components if flags.get(v)!='false']
    check(kept==[GO] and flags=={EXTRA:'false'},'sole Go home')
    return dict(before=components,expected=kept,package=SYSTEM,apk=APK,config=sha(spec),config_path=HOME)
def apply(fs,tool):
    labels=power(fs)
    desk=homes(fs,tool)
    check(sha(fs.read(mdp.POLICY))==mdp.OLD_POLICY and sha(fs.read(LAUNCHER))==APK,'unchanged policy and launcher')
    import home_go
    apk,fix=home_go.build(fs.read(LAUNCHER),Path(os.environ['TOP12']))
    check(fix['current']=='7095f17de3a060f899617009ceb49ab4f3c67321c0f018e1d978c2f3f11a2702' and fix['original']==APK,'reproducible launcher and certificate')
    attrs=fs.meta(LAUNCHER)
    fs.replace(LAUNCHER,apk)
    check(sha(fs.read(LAUNCHER))==fix['current'] and fs.meta(LAUNCHER)==attrs,'launcher recovered')
    return dict(power=labels,home=desk,quickstep=fix)
