"""Produce only an offline test filesystem in the lab. No installer or device operations."""
from limited import *
import re,difflib
# Image-relative paths. Optional radio daemons are not tested in this storage/boot session.
v='/system/vendor/'
source={
 '/system/bin/init':reference,
 '/system/build.prop':'1ba98eecd7354e613707a27a8091c57c779e9d514513286674904a7c2bc2aafa',
 v+'build.prop':'3c23585180c83540aea8a8cd29c7f2a41c026146c597791e3d10f30025737791',
 v+'etc/init/hw/init.qcom.rc':'e2222f7a2c373f1287f3fa6c2284367472228b3243eeee88beb79ebaf0baea96',
 v+'etc/init/rild.rc':'8a2721ba9219a5d3e70f81896faa956e968fbaa77f7cbeb2b16dea601fae11c3',
 v+'bin/init.qcom.sh':'7119e6037fd29b6dda38193794d82e994ca7556592d7ab533c258a45a2c20d8c',
 v+'etc/fstab.qcom':'5c5c4b6faa8212f6e5414395a7efba63b24a718ecb9c038f1af58d17cd12b8df'}
excluded=set('vendor.qcom-c_main-sh vendor.rmt_storage vendor.config_bt_addr vendor.qmuxd vendor.link_ril_db vendor.ril-daemon2 vendor.usb_uicc_enable vendor.loc_launcher wcnss-service vendor.hciattach vendor.fm'.split())
def transform(name,current,managed=False):
    if name.endswith('/init'):
        if managed:
            p=W/'second04/init'
            check(sha(p)==bounded,'managed shutdown timer')
            return p.read_bytes()
        p=W/'second03/init'
        check(sha(p)==signature,'trial timer');return p.read_bytes()
    s=current.decode()
    if name.endswith('/build.prop'):
        check(s.count('persist.sys.usb.config=none\n')==1,'guest mode')
        s=s.replace('persist.sys.usb.config=none\n','persist.sys.usb.config=adb\n')
        if name=='/system/build.prop':
            check(all(s.count(x+'\n')==1 for x in ('ro.secure=1','ro.adb.secure=1','ro.zygote=zygote32',
              'ro.product.locale=zh-CN','persist.sys.timezone=Asia/Shanghai')),'baseline protections')
            check('ro.radio.noril=' not in s,'radio gate')
            s=s.rstrip()+'\nro.radio.noril=true\n'
    elif name.endswith('rild.rc'):
        check(s.count('service vendor.ril-daemon ')==1,'RIL')
        s='# Radio is not part of this isolated boot experiment.\n'
    elif name.endswith('init.qcom.rc'):
        body=[];omitted=set();skip=False
        for line in s.splitlines(keepends=True):
            if re.match(r'(?:on|service|import)\s',line):
                service=line.split()[1] if line.startswith('service ') else ''
                skip=service in excluded
                if skip:omitted.add(service)
            if skip:continue
            cmd=line.strip().split()
            if not cmd or cmd[0].startswith('#'):body.append(line);continue
            if cmd[0] in ('start','stop','restart') and len(cmd)>1 and cmd[1] in excluded:continue
            if re.search(r'/(?:efs|persist)(?:/|[\s"]|$)',line):
                check(cmd[0] in ('rm','mkdir','chown','chmod','restorecon','restorecon_recursive'),'unexpected action '+line[:55])
                continue
            body.append(line)
        check(omitted==excluded,'optional services '+str(excluded-omitted))
        s=''.join(body)
        check(not re.search(r'(?m)^\s*(?:service|start|restart|stop) (?:vendor\.(?:rmt_storage|qmuxd|ril-daemon2)|rfs_access)\b',s),'radio linkage')
    elif name.endswith('init.qcom.sh'):
        for svc in ('vendor.rmt_storage','rfs_access'):
            check(s.count('start '+svc+'\n')==1,'remote storage '+svc)
            s=s.replace('start '+svc+'\n',': # remote storage disabled for the trial\n')
        check('/dev/block/' not in s,'raw access')
    elif name.endswith('fstab.qcom'):
        # Retain only the original, read-only AP firmware volume. No physical
        # efs, persist, modem, boot, misc, recovery, removable storage or user mounts.
        line=next(l for l in s.splitlines() if 'by-name/apnhlos' in l)
        fields=line.split()
        check(fields[:3]==['/dev/block/bootdevice/by-name/apnhlos','/firmware','vfat'] and fields[3].startswith('ro,') and fields[4]=='wait','firmware')
        s=fstab().decode()+line+'\n'
        check(len(s.splitlines())==4 and s.count('by-name/')==1,'mount list')
    else:raise ValueError(name)
    return s.encode()
def configs(t,managed=False,graceful=False):
    p=env('P12')/'system'
    parts=[p,p/'vendor',p/'product',p/'system_ext']
    exe=env('X12')/'bin/host_init_verifier'
    check(exe.is_file(),'verifier')
    args=[a for r in parts if (r/'etc/passwd').exists() for a in ('-p',r/'etc/passwd')]
    changes={}
    for name,expected in source.items():
        old=(env('P12')/name[1:]).read_bytes()
        check(hashlib.sha256(old).hexdigest()==expected,'baseline '+name)
        new=transform(name,old,managed)
        if graceful and name=='/system/build.prop':new=timed_shutdown(new)
        path=t/name.split('/')[-1]
        if name==v+'build.prop':path=t/'vendor.prop'
        with path.open('xb') as f:f.write(new)
        if name.endswith('.rc'):
            r=sp.run([exe,*args,path],stdout=sp.PIPE,stderr=sp.STDOUT)
            (t/(path.name+'.check')).write_bytes(r.stdout)
            check(r.returncode==0,'Android init verifier '+name+' '+str(r.returncode))
        if name.endswith('.sh'):
            sp.run(['bash','-n',path],check=True)
        if name!='/system/bin/init':
            (t/(path.name+'.patch')).write_text(''.join(difflib.unified_diff(
                old.decode().splitlines(True),new.decode().splitlines(True),'a'+name,'b'+name)))
        changes[name]=new
    return changes
def main(n,operation):
    check(os.getuid()!=0 and re.fullmatch('[0-9]{2}',n) and operation in ('test','preview','managed','graceful'),'options')
    t=W/('preview'+n);t.mkdir()
    changes=configs(t,operation in ('managed','graceful'),operation=='graceful')
    print('validated',len(changes),'files',len(excluded)+1,'optional radio services excluded')
    if operation=='test':return
    root=D/('board-preview'+n);root.mkdir()
    img=root/'offline.ext4'
    fs=copy(D/'r3-board.ext4',img,b)
    for name,content in changes.items():
        check(hashlib.sha256(fs.read(name)).hexdigest()==source[name],'baseline drift '+name)
        fs.replace(name,content)
    check(len(fs.edits)==len(changes) and all(fs.read(k)==x for k,x in changes.items()),'readback')
    (root/'edits.json').write_text(json.dumps(fs.edits,indent=2)+'\n')
    sp.run(['e2fsck','-fn',img],check=True,stdout=sp.DEVNULL)
    metadata(root,img,'board preview')
if __name__=='__main__':main(*sys.argv[1:])

