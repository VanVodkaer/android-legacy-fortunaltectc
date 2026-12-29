"""Rerun the FB1 build in a private Linux directory. Needs the original ARM toolchains."""
import hashlib, json, shutil, tarfile, sys, os, subprocess as sp
from pathlib import Path
def require(ok,err):
    if not ok:raise RuntimeError(str(err))
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    if len(sys.argv)!=3:raise SystemExit('replay_fb.py ABSOLUTE_TOOLCHAIN_ROOT NEW_BUILD_DIRECTORY')
    src=Path(__file__).resolve().parent
    tool=Path(sys.argv[1]).resolve(strict=True)
    dst=Path(sys.argv[2]).resolve()
    require(not dst.exists() and dst.parent.is_dir(),'new Linux tree required')
    tc=src/'tools/ctc11lite'
    arch=src/'SM-G5309W-R11.2-source.tar.gz'
    old=src/'inputs/R11.2-recovery.bin'
    require(sha(arch)=='b7ce8775cf57323ea6746bed1a32e0499cf6177c3e5f898cd9ce916347322355','source')
    require(sha(old)=='f4ffd5e37e233f7efa956baaf1ee2d79572b32269d8977c82101a113486756c6','reference recovery')
    dst.mkdir(mode=0o700)
    with tarfile.open(arch,'r:gz') as tar:
        wanted=[m for m in tar if m.name.startswith('kernel28r/') or m.name in
                ('kernel28r','board/twrp.config','port/prepare-recovery-kernel.py')]
        require(len(wanted)>45000,'missing files')
        tar.extractall(dst,members=wanted,filter='data')
    for d in ('toolchain','sysroot','cross'):
        require((tool/d).is_dir(),d)
        (dst/d).symlink_to(tool/d,target_is_directory=True)
    (dst/'k28tobj').mkdir()
    config=dst/'board/twrp.config'
    require(sha(config)=='e878ff2f825f74b9821073d18d7f3d0cecd14c241023c56f6b46a0b539837921','configuration')
    shutil.copyfile(config,dst/'k28tobj/.config')
    out=dst/'build/ctcfb'
    env=dict(os.environ,TOP=str(dst),FB_WORK=str(out),PYTHONDONTWRITEBYTECODE='1',LC_ALL='C')
    env['PATH']=str(dst/'cross/usr/bin')+':'+env['PATH']
    env['LD_LIBRARY_PATH']=str(dst/'cross/usr/lib/x86_64-linux-gnu')+':'+env.get('LD_LIBRARY_PATH','')
    require((tool/'toolchain/ctc/arm-linux-androidkernel-gcc').is_file(),'Linux toolchain naming')
    for command in ([sys.executable,'-B',dst/'port/prepare-recovery-kernel.py'],
                    ['bash',tc/'build_recovery_fb.sh'],[sys.executable,'-B',tc/'check_recovery_fb.py']):
        sp.run(command,cwd=dst,env=env,check=True)
    sys.path.insert(0,str(tc))
    from pack_recovery_fb import pack,file,ksha,patchsha
    require(sha(out/'zImage')==ksha and sha(out/'rev11-mdss-fbdev.patch')==patchsha,'kernel build')
    img,data,result=pack(old.read_bytes(),(out/'zImage').read_bytes())
    require(data==(src.parent/'Packages'/file).read_bytes(),'AP package differs')
    (out/'recovery.img').write_bytes(img)
    (out/file).write_bytes(data)
    result['exact_package']=True
    (out/'replayed.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print('Reproduced recovery and complete Odin package byte for byte.',result['archive'])
if __name__=='__main__':main()

