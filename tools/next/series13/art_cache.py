"""Only the 21 predefined AOSP / test applications' ART outputs, from a fresh guest on tmpfs."""
from pathlib import Path
import json,os,sys,re,subprocess as sp
from policy import ok,sha,work
from virt_tree import C13
names={'ExtServices','PermissionController','AdServicesApk','Image32','Image64','Probe32','Probe64','WifiDialog',
       'Panel','webview','Weichi64','CellBroadcastServiceModule','Fcitx5','HalfSheetUX','TetheringNext',
       'CellBroadcastApp','SdkSandbox','MediaProvider','OsuLogin','OnDevicePersonalization','Bluetooth'}
def scan(n,tmp):
    ok(re.fullmatch(r'[0-9]{2}',n) and re.fullmatch(r'tmp[a-z0-9_]{8}',tmp) and os.getuid()!=0,'guest')
    folder=work/('trial'+n)
    disk=Path('/dev/shm')/tmp/'data.ext4'
    ok(folder==folder.resolve() and disk==disk.resolve() and disk.is_file() and disk.stat().st_size==3072<<20,'temporary guest')
    run=json.loads((folder/'launch.json').read_text())
    ok(run['system']==C13 and run['kernel']=='9f8a170bddd9dc40bedc60d04c031645ccdee2e518893b929a9ebb6bf961f4a8','build')
    ok(not (folder/'result.json').exists() and (folder/'controls').is_dir(),'active test')
    def q(command):
        return sp.run(['debugfs','-R',command,disk],capture_output=True,check=True).stdout
    info={};blobs={}
    for arch in ('arm','arm64'):
        base='/dalvik-cache/'+arch+'/'
        for row in q('ls -p '+base).decode().splitlines():
            if not row:continue
            parts=row.split('/')
            if len(parts)<8:continue
            _,ino,mode,uid,gid,file,size,*_=parts
            m=re.fullmatch(r'(apex|vendor|system)@[A-Za-z0-9.@_-]+@([a-zA-Z0-9]+)\.apk@classes\.(v?dex)',file)
            if not m or m[2] not in names:continue
            fixed={'CellBroadcastServiceModule':1073,'TetheringNext':1073,'Bluetooth':1002}
            group_ok=(int(gid)==fixed[m[2]]) if m[2] in fixed else (50000<=int(gid)<=59999)
            ok(mode=='100644' and uid=='1000' and group_ok and 0<int(size)<16*1024*1024,('ART output',m[2]))
            path=base+file
            blob=q('cat '+path)
            ok(len(blob)==int(size) and blob[:4]==(b'vdex' if m[3]=='vdex' else b'\x7fELF'),file)
            if m[3]=='dex':ok(blob[4]==(1 if arch=='arm' else 2),'class width')
            ok(q('ea_get -V '+path+' security.selinux').strip(b'\x00\n')==b'u:object_r:dalvikcache_data_file:s0',file)
            ok(q('cat '+path)==blob and path not in info,'coherent guest cache')
            info[path]=dict(name=m[2],arch=arch,mode=mode,uid=int(uid),gid=int(gid),size=len(blob))
            blobs[path]=blob
    ok(len(info)==42 and {v['name'] for v in info.values()}==names,'wait for all preinstalls')
    out=work/('art'+n)
    ok(out.parent==work and not out.exists() and out.resolve()==out,'new snapshot only')
    out.mkdir()
    for path,blob in blobs.items():
        dest=out/path.lstrip('/')
        dest.parent.mkdir(exist_ok=True,parents=True)
        dest.write_bytes(blob);info[path]['sha256']=sha(dest)
    (out/'index.json').write_text(json.dumps(info,indent=2,sort_keys=True)+'\n')
    print('ART',len(info),sum(v['size'] for v in info.values()),sha(out/'index.json'))
if __name__=='__main__':scan(*sys.argv[1:])

