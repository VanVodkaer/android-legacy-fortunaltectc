#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Only the USB transfer implementation changes on Linux 3.10."""
import sys,hashlib,re
from pathlib import Path
p=Path(sys.argv[1]).absolute()
if p.resolve()!=p or p.name!='daemon' or 'overlay' not in p.parts or p.parts[-5:]!=('overlay','packages','modules','adb','daemon'):raise ValueError('private build tree')
mods=[
 ('usb.cpp','5623e77ec728caff7c4b95570dad62f4318e150b7fb9d96393203026f75fe5de',
 '    bool use_nonblocking = android::base::GetBoolProperty(',
 '''    // Rev11's FunctionFS implements synchronous file operations only.
    // Do not rely on obsolete properties when choosing the transport.
    if (ctc_functionfs_is_sync_only()) {
        usb_init_legacy();
        return;
    }
    bool use_nonblocking = android::base::GetBoolProperty('''),
 ('usb_legacy.cpp','fb7b75e4468f61024df372689b1c6de93496fc1695b089bee7bb6483e81a507d',
 'if (android::base::GetBoolProperty("sys.usb.ffs.aio_compat", false)) {',
 '''if (ctc_functionfs_is_sync_only() ||
        android::base::GetBoolProperty("sys.usb.ffs.aio_compat", false)) {''')]
fn='''
#include <sys/utsname.h>
#include <cstring>
static bool ctc_functionfs_is_sync_only() {
    struct utsname u {};
    return uname(&u) == 0 && std::strncmp(u.release, "3.10.", 5) == 0;
}

'''
outputs=[]
for n,w,a,b in mods:
 f=p/n
 assert f.resolve()==f and hashlib.sha256(f.read_bytes()).hexdigest()==w
 t=f.read_text()
 assert t.count(a)==1
 t=t.replace(a,b)
 anchor='void usb_init() {' if n=='usb.cpp' else 'usb_handle* create_usb_handle('
 assert t.count(anchor)==1
 outputs.append((f,t.replace(anchor,fn+anchor)))
for f,s in outputs:
 f.write_text(s)
 print(f.name,hashlib.sha256(f.read_bytes()).hexdigest())
