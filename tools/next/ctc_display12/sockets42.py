# SPDX-License-Identifier: Apache-2.0
"""Restore the original FD names for just three Samsung MSM8916 thermal sockets."""
from pathlib import Path
import hashlib,sys,difflib
REL=Path("system/core/init/service_utils.cpp")
BASE="6a12e9e78d225d816ee5804e34fa8777b8abea7c9cebc23fd0a7d2286d3f4859"
OLD="    setenv(published_name.c_str(), val.c_str(), 1);\n"
ADD="""    // G5309W Rev11: the bundled thermal-engine looks up literal socket names.
    // Only alias these three inherited descriptors. Keep all standard keys.
    if (name_ == ANDROID_SOCKET_ENV_PREFIX "thermal-send-client" ||
        name_ == ANDROID_SOCKET_ENV_PREFIX "thermal-recv-client" ||
        name_ == ANDROID_SOCKET_ENV_PREFIX "thermal-recv-passive-client") {
        setenv(name_.c_str(), val.c_str(), 1);
    }
"""
def check(test,reason):
    if not test:raise RuntimeError(reason)
def make(source,overlay):
    for p in (source,overlay):
        check(p.absolute()==p.resolve() and p.is_dir() and p!=Path('/'),'tree')
    check(source!=overlay and source not in overlay.parents and overlay not in source.parents,'distinct trees')
    old=source/REL
    check(old==old.resolve() and hashlib.sha256(old.read_bytes()).hexdigest()==BASE,'Android 12L service_utils.cpp')
    before=old.read_bytes().decode('utf8')
    check(before.count(OLD)==1 and ADD not in before,'original publish site')
    after=before.replace(OLD,OLD+ADD)
    path=overlay/REL
    check(path==path.resolve() and not path.exists(),'new private overlay only')
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:f.write(after.encode('utf8'))
    delta=''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),'a/'+REL.as_posix(),'b/'+REL.as_posix()))
    with (overlay.parent/'sockets42.patch').open('xb') as f:f.write(delta.encode('utf8'))
    print('source',hashlib.sha256(path.read_bytes()).hexdigest())
if __name__=='__main__':make(*map(Path,sys.argv[1:]))
