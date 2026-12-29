"""Constrain legacy QMI log-mask reads to a single non-writable vendor setting.
This working-tree stager never runs on a phone; it generates board sources.
"""
from legacy_board12 import *
import re
kind='vendor_ctc_qmi_mask_prop'
qmi=qdir+'/ctc_qmi_mask.te'
key='persist.data.qmi.adb_logmask'
rule='''# libqmi_client_qmux is used by the location service and rild. Keep just
# this diagnostic option readable. Do not grant setters or enable logging.
vendor_internal_prop(vendor_ctc_qmi_mask_prop)
get_prop(hal_gnss_default, vendor_ctc_qmi_mask_prop)
get_prop(rild, vendor_ctc_qmi_mask_prop)
'''
final=contexts.replace(':vendor_radio_prop:',':'+kind+':')
def preview():
    area=lab/'compat32/board'
    host=root/'out/host/linux-x86/bin'
    system=root/'out/target/product/fortunaltectc/system'
    v=system/'vendor/etc/selinux'
    base=(v/'vendor_property_contexts').read_text()
    assert key not in base and 'persist.soc_camera.flicker' not in base
    assert key.encode()+b'\0' in (system/'vendor/lib/libqmi_client_qmux.so').read_bytes()
    policy=(v/'vendor_sepolicy.cil').read_text()
    assert kind not in policy
    # Mirror the two macros for a preliminary build with the existing CILs.
    # The full build must compile the actual .te sources and run the tools again.
    attrs=set(re.findall(r'^\(typeattributeset\s+(\S+)\s+[^\n]*\bvendor_pd_locater_dbg_prop\b',policy,re.M))
    assert attrs=={'property_type','vendor_property_type','vendor_internal_property_type'},attrs
    extra='(type '+kind+')\n'
    for n in sorted(attrs):extra+='(typeattributeset '+n+' ('+kind+'))\n'
    for n in ['rild','hal_gnss_default']:extra+='(allow '+n+' '+kind+' (file (getattr open read map)))\n'
    (area/'qmi-test.cil').write_text(extra)
    (area/'ctc_qmi_mask.te').write_text(rule)
    (area/'qmi-contexts').write_text(base.rstrip()+'\n'+final)
    ver=(v/'plat_sepolicy_vers.txt').read_text().strip()
    assert ver=='32.0'
    parts=[system/n/'etc/selinux' for n in ('','system_ext','product')]
    cils=[p/(n+'_sepolicy.cil') for p,n in zip(parts,['plat','system_ext','product'])]
    cils.extend(p/'mapping'/('32.0.cil') for p in parts)
    cils+=[v/'plat_pub_versioned.cil',v/'vendor_sepolicy.cil',area/'qmi-test.cil']
    se=area/'qmi-test.policy'
    sp.run([host/'secilc','-m','-M','true','-G','-c','30','-o',se,'-f',area/'qmi-test.files',*cils],check=True)
    verify(host,system,se,area/'qmi-contexts')
def verify(host,system,se,propfile):
    fields=[s.split() for s in propfile.read_text().splitlines()]
    for s in final.splitlines():
        if s.strip() and not s.startswith('#'):assert s.split() in fields,s
    sp.run([host/'checkfc','-p',se,propfile],check=True)
    sources=[system/'etc/selinux/plat_property_contexts',system/'system_ext/etc/selinux/system_ext_property_contexts']
    sp.run([host/'property_info_checker',se,*sources,propfile],check=True)
    assert sp.check_output([host/'sepolicy-analyze',se,'permissive']).strip()==b''
    print('Property contexts and policy checks passed. No permissive domains.')
if __name__=='__main__':
    if '--apply' in sys.argv:
        # Apply after legacy_board12. Verification against the final checked
        # sepolicy is separate because the preview is not installed.
        a=lab/'compat32/board'
        assert (a/'qmi-test.policy').is_file() and (a/'ctc_qmi_mask.te').read_text()==rule
        assert read(pc) in [contexts,final]
        assert not path(qmi).exists() or read(qmi)==rule
        save(pc,final);save(qmi,rule);export()
    elif '--verify' in sys.argv:
        system=root/'out/target/product/fortunaltectc/system'
        v=system/'vendor/etc/selinux'
        s=(v/'vendor_property_contexts').read_text()
        assert s.count(key)==1
        cil=(v/'vendor_sepolicy.cil').read_text()
        for n in ['hal_gnss_default','rild']:
            assert '(allow '+n+' '+kind+' (file (' in cil,n
            assert '(allow '+n+' '+kind+' (property_service (set' not in cil,n
        verify(root/'out/host/linux-x86/bin',system,v/'precompiled_sepolicy',v/'vendor_property_contexts')
    else:preview()

