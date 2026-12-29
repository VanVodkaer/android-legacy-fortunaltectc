# SPDX-License-Identifier: Apache-2.0
"""C3.7 -> C3.8, Rev11. Host-side filesystem edit only, no device or NV access."""
import io,json,os,re,shutil,sys,tempfile,zipfile
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path[:0]=[str(here),str(here.parents[1])]
from driver36 import V,RC,TAB,BP,require,sub,filehash,preserve_primary,Ext4,sha,mdp
PARENT='0006c18ad42cadf448269dd15a797488f6218e3002bff7172ebd4f15b487e48f'
S=V+'selinux/'
PCT=S+'vendor_property_contexts'
SA=S+'vendor_seapp_contexts'
BTS='/system/vendor/bin/init.qcom.bt.sh'
BTX='/system/vendor/bin/hci_qcomm_init'
QL='u:object_r:qti_init_shell_exec:s0'
TM='u:object_r:vendor_time_data_file:s0'
PROPS=('vendor.bluetooth.status','ro.qualcomm.bt.hci_transport','qcom.bt.dev_power_class','qcom.bt.le_dev_pwr_class')
def plan(g):
    require(sha(g.read(mdp.POLICY))==mdp.OLD_POLICY,'unknown policy')
    a=g.read(mdp.FC)
    require(g.meta(BTX)[:3]==g.meta(BTS)[:3]==('100755','0','2000'),'init ownership')
    require(g.meta(BTX)[3]==b'u:object_r:vendor_file:s0\0' and g.meta(BTS)[3]==QL.encode()+b'\0','factory tags')
    # Only this build's Qualcomm HCI init binary belongs to the already
    # confined qti_init_shell task. No blanket vendor_file execute grant.
    exact=[BTX,BTX[7:],'/data/time','/data/time/ats_1']
    also=[x+'x' for x in exact[:3]]+[BTS,BTS[7:],'/data/vendor/time','/data/vendor/time/ats_1','/vendor/bin/btnvtool',
          '/vendor/bin/time_daemon','/vendor/bin/rmt_storage','/efs','/dev/smd2','/dev/smd3','/persist','/data/timeservice','/data/media']
    old=mdp.lookup(a,exact+also)
    require(all(old[x] is None for x in exact) and old['/data/vendor/time']==TM,'initial types')
    more='/(vendor|system/vendor)/bin/hci_qcomm_init '+QL+'\n/data/time(/.*)? '+TM+'\n'
    fc=a.rstrip(b'\n')+b'\n'+more.encode()
    new=mdp.lookup(fc,exact+also)
    require([new[x] for x in exact]==[QL,QL,TM,TM] and all(old[x]==new[x] for x in also),'exact labels')
    pc=g.read(PCT).decode()
    require('vendor.wc_transport.' in pc and all(not re.search('^'+re.escape(k)+r'\s',pc,re.M) for k in PROPS),'exact properties')
    pc=pc.rstrip('\n')+'\n'+''.join(k+' u:object_r:vendor_bluetooth_prop:s0 exact string\n' for k in PROPS)
    sc=sub(g.read(SA).decode(),
           'user=_app seinfo=platform name=com.qualcomm.timeservice domain=timeservice_app type=app_data_file levelFrom=all',
           'user=system seinfo=platform name=com.qualcomm.timeservice domain=timeservice_app type=system_app_data_file')
    # The platform-signed TimeService uses android.uid.system on Rev11.
    # Keep its original data type. Use the existing qcom client domain.
    with zipfile.ZipFile(io.BytesIO(g.read('/system/app/TimeService/TimeService.apk'))) as z:
        manifest=z.read('AndroidManifest.xml')
    require(all(x.encode('utf-16-le') in manifest for x in ('android.uid.system','com.qualcomm.timeservice')),'time service UID')
    rc=sub(g.read(RC).decode(),'    mkdir /data/time/ 0700 system system\n',
           '    mkdir /data/time 0700 system system\n    restorecon_recursive /data/time\n')
    bp=sub(g.read(BP).decode(),'ro.ctc.channel=12L-C3.7\n','ro.ctc.channel=12L-C3.8\n')
    bt=g.read(BTS).decode()
    # The original command only used stdout to log the Bluetooth address.
    # Use its exit status, without evaluating stdout or logging identifiers.
    bt=sub(bt,'eval $(/vendor/bin/hci_qcomm_init -e $PWR_CLASS $LE_PWR_CLASS && echo "exit_code_hci_qcomm_init=0" || echo "exit_code_hci_qcomm_init=1")',
           '/vendor/bin/hci_qcomm_init -e $PWR_CLASS $LE_PWR_CLASS >/dev/null\nexit_code_hci_qcomm_init=$?')
    bt=sub(bt,'succeeded, $BTS_DEVICE $BTS_TYPE $BTS_BAUD $BTS_ADDRESS','succeeded')
    changes={mdp.FC:fc,PCT:pc.encode(),SA:sc.encode(),RC:rc.encode(),BP:bp.encode(),BTS:bt.encode()}
    require(all((len(v)+4095)//4096==(len(g.read(k))+4095)//4096 for k,v in changes.items()),'small update')
    return changes,dict(exact=exact,properties=PROPS,preserved=len(also),loader=sha(g.read(BTX)),time_app=sha(g.read('/system/app/TimeService/TimeService.apk')),policy=mdp.OLD_POLICY)
def make(parent,dest):
    require(os.getuid()!=0 and not dest.exists() and not dest.is_symlink() and filehash(parent)==PARENT,'offline C3.7 input')
    original=Ext4(parent)
    changes,report=plan(original)
    dest.mkdir(mode=0o700)
    dst=dest/'system.img'
    with parent.open('rb') as a,dst.open('xb') as b:shutil.copyfileobj(a,b,2**20)
    fs=Ext4(dst,False)
    for name,data in changes.items():fs.replace(name,data)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        ctx=Path(tmp)/'ctx'
        ctx.write_bytes(QL.encode()+b'\0')
        fs.modify([f'ea_set -f {ctx} {BTX} security.selinux'])
    require(fs.meta(BTX)==original.meta(BTS),'loader label')
    require(len(fs.edits)==6 and all(fs.read(p)==b for p,b in changes.items()),'content')
    for name in (BTX,mdp.POLICY,S+'vendor_sepolicy.cil','/system/etc/selinux/plat_sepolicy.cil',TAB,
                 '/system/apex/com.android.adbd/bin/adbd','/system/vendor/bin/rmt_storage'):
        require(fs.read(name)==original.read(name),name+' conserved')
    preserve_primary(parent,dst)
    result=dict(parent=PARENT,system=filehash(dst),edits=fs.edits,loader_label=QL,driver=report,channel='12L-C3.8',size_bytes=dst.stat().st_size)
    (dest/'driver38.json').write_text(json.dumps(result,sort_keys=True,indent=2)+'\n')
    print('OK',result['channel'],result['system'],flush=True)
if __name__=='__main__':make(*[Path(v).absolute() for v in sys.argv[1:]])
