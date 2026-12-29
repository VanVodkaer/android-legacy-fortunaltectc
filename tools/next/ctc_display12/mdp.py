# SPDX-License-Identifier: Apache-2.0
"""Restore the board's canonical MDP5 capabilities path to the normal Android display class.
No grants, mode changes, policy exceptions or firmware modifications.
"""
from pathlib import Path
import ctypes as c, hashlib, re, stat, tempfile
FC='/system/vendor/etc/selinux/vendor_file_contexts'
POLICY='/system/vendor/etc/selinux/precompiled_sepolicy'
MDP='/sys/devices/soc.0/1a00000.qcom,mdss_mdp/caps'
LED='/sys/devices/soc.0/1a00000.qcom,mdss_mdp/qcom,mdss_fb_primary.134/leds/lcd-backlight/brightness'
ALIAS='/sys/class/graphics/fb0/mdp/caps'
CONTEXT='u:object_r:sysfs_graphics:s0'
ENTRY=r'/sys/devices/soc\.0/1a00000\.qcom,mdss_mdp/caps    '+CONTEXT
RC='/system/etc/init/ctc-mdp.rc'
ACTION=('# Rev11 MDP 5 capability metadata. No write to the hardware node.\n'
        'on init && property:ro.hardware=qcom && property:ro.product.system.device=fortunaltectc\n'
        '    restorecon '+MDP+'\n').encode()
OLD_FC='4c0a3f3b2998970edff6e7696375842e8356c3ece7fd2d8d40dc07cf5b78c9f4'
OLD_POLICY='bab0c21333346ba8fbf07c4514dfa5535894dc3eec7ddab4fbc7af258b67ea8a'
def check(t,why):
    if not t:raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def lookup(contexts,paths):
    """Run the public SELinux file-context library only on a private text file."""
    class Opt(c.Structure):
        _fields_=[('kind',c.c_int),('value',c.c_char_p)]
    so=c.CDLL('libselinux.so.1',use_errno=True)
    so.selabel_open.restype=c.c_void_p
    so.selabel_open.argtypes=[c.c_uint,c.POINTER(Opt),c.c_uint]
    so.selabel_lookup_raw.argtypes=[c.c_void_p,c.POINTER(c.c_char_p),c.c_char_p,c.c_int]
    so.freecon.argtypes=[c.c_char_p]
    so.freecon.restype=None
    so.selabel_close.argtypes=[c.c_void_p]
    so.selabel_close.restype=None
    with tempfile.TemporaryDirectory(dir='/dev/shm') as d:
        db=Path(d)/'file_contexts'
        db.write_bytes(contexts)
        one=Opt(3,str(db).encode('ascii'))
        handle=so.selabel_open(0,c.byref(one),1)
        check(handle,'file context table rejected')
        labels={}
        try:
            for path in paths:
                out=c.c_char_p()
                rc=so.selabel_lookup_raw(handle,c.byref(out),path.encode('ascii'),stat.S_IFREG)
                if rc:
                    check(c.get_errno()==2,'context lookup error')
                    labels[path]=None
                else:
                    labels[path]=out.value.decode('ascii')
                    so.freecon(out)
        finally:so.selabel_close(handle)
    return labels
def plan(fs):
    fc=fs.read(FC)
    check(sha(fc)==OLD_FC and sha(fs.read(POLICY))==OLD_POLICY and not fs.exists(RC),'known build')
    check(ENTRY.encode() not in fc and b'\0' not in fc,'original context text')
    new=fc.rstrip(b'\n')+b'\n'+ENTRY.encode()+b'\n'
    cases=[MDP,ALIAS,LED,MDP+'/x',MDP+'0',MDP[:-4]+'bw_mode_bitmap',
        MDP.replace('soc.0','soc'),MDP.replace('soc.0','socX0'),MDP.replace('1a00000','1b00000'),
        MDP.replace('00.qcom','00Zqcom'),'/sys/class/graphics/fb0/blank','/sys/devices/virtual/graphics/fb0/vsync_event']
    a,b=lookup(fc,cases),lookup(new,cases)
    check(a[ALIAS]==b[MDP]==CONTEXT and a[MDP] is None,'specific missing label')
    check([p for p in cases if a[p]!=b[p]]==[MDP] and a[LED]=='u:object_r:sysfs_leds:s0','single canonical file')
    check(sha(fs.read('/system/etc/init/hw/init.rc')).startswith('18e647c30837e7'),'init ordering')
    return new,dict(paths_tested=len(cases),old_contexts=sha(fc),new_contexts=sha(new),policy=OLD_POLICY,
        path=MDP,old=a[MDP],expected=b[MDP],alias=a[ALIAS],only_changed=[MDP],rc=sha(ACTION))
def apply(fs):
    new,info=plan(fs)
    fs.replace(FC,new)
    fs.replace(RC,ACTION,template='/system/etc/init/bootstat.rc')
    check(fs.read(FC)==new and fs.read(RC)==ACTION and sha(fs.read(POLICY))==OLD_POLICY,'readback')
    check(fs.meta(RC)==fs.meta('/system/etc/init/bootstat.rc') and
        fs.meta(FC)==('100644','0','0',b'u:object_r:vendor_configs_file:s0\0'),'metadata')
    return info
