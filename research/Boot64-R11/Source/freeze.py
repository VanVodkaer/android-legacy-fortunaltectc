# SPDX-License-Identifier: BSD-3-Clause
"""Export the corresponding unmodified lk2nd sources from a local git clone.
Never uses the network or a phone. Local additions are outside this archive.
"""
from pathlib import Path
import hashlib, subprocess, os, sys, io, tarfile, lzma, json

REV = 'e9c8b21735c13dd7ace808b1e35451638f0a0c6d'
ORIGIN = 'https://github.com/msm8916-mainline/lk2nd'
ARCHIVE = 'lk2nd-23.1-msm8916-source.tar.xz'
INCLUDE = [
 'LICENSE','README.md','makefile','make','kernel','include','app/app.c','app/rules.mk','app/aboot',
 'arch/arm','dev/dev.c','dev/rules.mk','dev/fbcon','dev/keys','dev/vib','dev/gcdb','dev/pmic',
 'lib/bcache','lib/bio','lib/debug','lib/fs','lib/heap','lib/libc','lib/libfdt','lib/partition','lib/ptable',
 'lib/zlib_inflate','lk2nd','platform/init.c','platform/debug.c','platform/rules.mk','platform/msm8916',
 'platform/msm_shared','project/msm8916.mk','project/lk2nd-msm8916.mk',
 'target/target_display.c','target/init.c','target/rules.mk','target/msm8916',
 'Documentation/boot.md','Documentation/building.md','Documentation/dt-bindings.md','Documentation/devices.md',
 ':(exclude)lk2nd/certs',':(exclude)lk2nd/scripts/bootsignature.py',
]
LINKS = {'lk2nd/device/dts/include/dt-bindings':'../../../include/dt-bindings',
         'lk2nd/include/dt-bindings/lk2nd/key-codes.h':'../../../../include/dev/key-codes.h'}

def check_members(t):
    members=t.getmembers()
    if len(members)>4000 or sum(m.size for m in members)>35*1024**2:raise ValueError('archive size')
    seen=set(); links={}
    for m in members:
        name=m.name;p=Path(name)
        if (not name or name.startswith('/') or p.is_absolute() or '..' in p.parts or '\\' in name or
            name in seen or name.startswith(('lib/openssl/','lk2nd/certs/')) or
            p.suffix in {'.pem','.key','.pk8','.p12','.img','.mbn','.zip','.o','.exe','.elf','.so'}):
            raise ValueError('unwanted entry '+name)
        if m.issym():links[name]=m.linkname
        elif not (m.isdir() or m.isfile()):raise ValueError('type '+name)
        seen.add(name)
    if links!=LINKS:raise ValueError('upstream links')
    return len(members)

def freeze(repo,out):
    if os.getuid()==0 or not repo.is_dir() or out.exists():raise ValueError('non-root and a fresh output required')
    def git(*args):return subprocess.check_output(['git','-C',str(repo),*args])
    if git('rev-parse','HEAD').decode().strip()!=REV:raise ValueError('checkout lk2nd tag 23.1')
    data=git('archive','--format=tar',REV,'--',*INCLUDE)
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:') as t:
        if t.pax_headers.get('comment')!=REV:raise ValueError('commit')
        total=check_members(t)
    blob=lzma.compress(data,preset=6)
    with out.open('xb') as f:f.write(blob)
    print(json.dumps(dict(commit=REV,origin=ORIGIN,entries=total,tar_sha256=hashlib.sha256(data).hexdigest(),
          tar_bytes=len(data),xz_bytes=len(blob),xz_sha256=hashlib.sha256(blob).hexdigest()),indent=2))

if __name__=='__main__':freeze(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).absolute())
