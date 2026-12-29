#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile a new board experiment, starting from the immutable Rev11 source kit."""
from pathlib import Path
import argparse,hashlib,json,subprocess as sp,sys,os,shutil,difflib
root=Path(__file__).resolve().parent
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def replace(s,a,b):
    check(s.count(a)==1,'expected one anchor '+repr(a))
    return s.replace(a,b)
def edits(base,folder):
    result={}
    patch=''
    for f,orig in [('drivers/video/fbmem.c','4718fb7075deb8122e9b056649ec29a73035cf8a642264ce36163bb5f1576d2a'),
                   ('sound/core/control_compat.c','950c7936950322fa1138f10c8995a532405ab32520751c10fb6019ce0535bfa0')]:
        path=base/f
        check(sha(path)==orig,'driver source '+f)
        old=path.read_text()
        if f.startswith('drivers'):
            code=replace(old,'\tu16\t\t\treserved[3];','\tu16\t\t\tcapabilities;\n\tu16\t\t\treserved[2];')
            anchor='\terr |= put_user(fix->accel, &fix32->accel);'
            code=replace(code,anchor,anchor+'\n\terr |= put_user(fix->capabilities, &fix32->capabilities);')
        else:
            # These are legacy slots in this ALSA version. Keep the established
            # behaviour (neither consumed nor modified) and name them in the ABI.
            code=replace(old,'\tunsigned char reserved[64];','''	/* Same eight-byte dimension slot as the ARM UAPI.  Reserved
	 * on this controller, including the obsolete indirect form.
	 * Leave it untouched as in the native caller. */
	union {
		unsigned short d[4];
		compat_uptr_t d_ptr;
	} dimen;
	unsigned char reserved[64 - 4 * sizeof(unsigned short)];''')
            code=replace(code,'        } value;\n        unsigned char reserved[128];','''        } value;
	/* Not written by the local mixer. Keep userspace's time slot
	 * separate from the trailing reserved bytes. */
	struct compat_timespec tstamp;
	unsigned char reserved[128 - sizeof(struct compat_timespec)];''')
        result[f]={'source':orig,'output':hashlib.sha256(code.encode()).hexdigest()}
        patch+=''.join(difflib.unified_diff(old.splitlines(True),code.splitlines(True),'a/'+f,'b/'+f))
    (folder/'io1.patch').write_text(patch,encoding='utf-8')
    (folder/'edits.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    return result
def build(src,out,ref=None):
    src=src.resolve(strict=True);out=out.absolute()
    check(os.name=='posix' and os.getuid()!=0 and ' ' not in str(out),'ordinary Linux user, output without spaces')
    check(sha(src/'inputs.sha256')=='03a171d714198c841807cefcdc680a29a4df3258cd3fcaeff6ba3d7e7aadce20','baseline inputs')
    script=src/'rebuild_rev11.sh'
    check(sha(script)=='db872ee7aa9381f0e6cc359f0ec7f6054f693990b9fb06e4d228ec24083387df','original recipe')
    sp.run(['sha256sum','--quiet','-c','inputs.sha256'],check=True,cwd=src)
    out.mkdir(); (out/'recipe').mkdir()
    cfg=out/'recipe'
    if ref:
        edits(ref.resolve(strict=True),cfg)
    else:
        for item in ('io1.patch','edits.json','io1.sha256'):
            shutil.copyfile(root/item,cfg/item)
    s=script.read_text()
    s=replace(s,'src=$(cd "$(dirname "$0")" && pwd -P)','src=$(cd "$2" && pwd -P)\nextra=$(cd "$(dirname "$0")" && pwd -P)')
    s=replace(s,'test $# -eq 1','test $# -eq 2')
    tag='for t in "$tc"/aarch64-linux-androidkernel-*; do'
    extra="""patch --quiet --forward --binary --batch --fuzz=0 -p1 -d tree < "$extra/io1.patch"
python3 -I -B - "$extra" <<'PY'
import hashlib,json,sys
from pathlib import Path
edits=json.loads((Path(sys.argv[1])/'edits.json').read_text())
if sorted(edits)!=['drivers/video/fbmem.c','sound/core/control_compat.c']:raise ValueError('unexpected files')
for f,r in edits.items():
    if hashlib.sha256((Path('tree')/f).read_bytes()).hexdigest()!=r['output']:raise ValueError('revision '+f)
PY
"""
    s=replace(s,tag,extra+tag)
    s=replace(s,'LOCALVERSION=-ctc64-rev11-lab','LOCALVERSION=-ctc64-rev11-io1')
    s=replace(s,'sha256sum -c "$src/images.sha256"',('sha256sum .config arch/arm64/boot/Image arch/arm64/boot/Image.gz > "$extra/io1.sha256"' if ref else 'sha256sum -c "$extra/io1.sha256"'))
    tmp=cfg/'compile.sh'
    tmp.write_text(s)
    sp.run(['bash',tmp,out/'build',src],check=True)
    print('IO1 finished. Laboratory build only. No mobile device connection.')
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('base',type=Path);ap.add_argument('dest',type=Path)
    ap.add_argument('--generate-from',type=Path)
    a=ap.parse_args()
    build(a.base,a.dest,a.generate_from)
if __name__=='__main__':main()
