"""R11.4 Lite uses the same stripped Android 11 base and adds Fcitx5 for ARMv7.
No user data, private keys, settings or host boot configuration are inputs.
"""
from slim11 import *
import slim11 as lite
from fcitx import add_keyboard,verify_ime
source='4fc120c9f7bbb0904a9dc0055ad986ed41a6fffb6f919b8a60e8537376efd1b4'
D=TOP/'build/r114'
out=D/'system.img'
def make():
    D.mkdir(parents=True,exist_ok=True)
    require(not out.is_symlink() and not D.is_symlink(),'staging')
    require(lite.out.is_file() and not lite.out.is_symlink() and digest(lite.out)==source,'prevalidated 11.3')
    original=Ext4(lite.out)
    old=json.loads((lite.D/'system.json').read_text())
    require(old['system']==source and old['base']==source_sha,'parent hash')
    before=apkpaths(original)
    with tempfile.TemporaryDirectory(dir=D,prefix='keyboard-') as td:
        tmp=Path(td)/'system.img'
        sp.run(['cp','--sparse=always',lite.out,tmp],check=True)
        i=Ext4(tmp,False)
        keyboard=add_keyboard(i,'arm')
        path='/system/build.prop'
        prop=i.read(path)
        require(prop.count(b'ro.ctc.revision=11.3-Lite\n')==1,'wrong revision')
        i.replace(path,prop.replace(b'ro.ctc.revision=11.3-Lite\n',b'ro.ctc.revision=11.4-Lite\n'))
        free=blank(tmp)
        sp.run(['e2fsck','-fn',tmp],check=True)
        require(tmp.stat().st_size==SYSTEM and free>256*1024**2,'space margin')
        new=Ext4(tmp)
        verify_ime(new,keyboard)
        after=apkpaths(new)
        require(len(after)==95 and set(after)==set(before)|{'Fcitx5'},'system application count')
        require(set(old['apps'])==set(before) and old['core']==keyfiles(new),'core')
        for k,p in before.items():
            require(after[k]==p and new.meta(p)==original.meta(p) and
                sha256(new.read(p))==old['apps'][k],'preserved app '+k)
        require(b'ro.ctc.revision=11.4-Lite\n' in new.read(path),'version')
        h=digest(tmp)
        require(not out.exists() or h==digest(out),'existing target differs')
        record={**old,'system':h,'parent':source,'intermediate_free':old['free'],'free':free,
            'after':len(after),'apps':dict(old['apps'],Fcitx5=keyboard['apk']),'keyboard':keyboard,
            'edits':old['edits']+i.edits}
        if not out.exists():tmp.replace(out)
        (D/'system.json').write_text(json.dumps(record,indent=2,ensure_ascii=False,sort_keys=True)+'\n')
        print('PASS R11.4-Lite,',len(after),'system apps, free bytes',free,'SHA256',h,flush=True)
if __name__=='__main__':make()

