# SPDX-License-Identifier: Apache-2.0
"""Generate a deterministic non-musical noise fixture. No sound input or output."""
import ctypes as C, hashlib, math, struct, sys
from pathlib import Path
from ctypes import c_int, c_int16, c_ubyte, c_void_p, POINTER
lib=C.CDLL('libopus.so.0')
lib.opus_encoder_create.argtypes=[c_int,c_int,c_int,POINTER(c_int)]
lib.opus_encoder_create.restype=c_void_p
lib.opus_encoder_destroy.argtypes=[c_void_p]
lib.opus_encoder_destroy.restype=None
lib.opus_encode.argtypes=[c_void_p,POINTER(c_int16),c_int,POINTER(c_ubyte),c_int]
lib.opus_encode.restype=c_int
err=c_int()
enc=lib.opus_encoder_create(48000,1,2049,C.byref(err))
assert enc and err.value==0
raw=bytearray()
x=57819
y=0
try:
    for i in range(40):
        src=(c_int16*960)()
        for n in range(960):
            x=(x*1664525+1013904223)&0xffffffff
            y=(3*y+((x>>16)-32768))>>2
            src[n]=y if i%10 in (1,2,3,4,5) else y//12
        dst=(c_ubyte*1276)()
        k=lib.opus_encode(enc,src,960,dst,1276)
        assert 0<k<=1275
        raw+=struct.pack('>H',k)+bytes(dst[:k])
finally:
    lib.opus_encoder_destroy(enc)
d=Path(sys.argv[1])
with d.open('xb') as f:f.write(raw)
print('Opus 48k mono packets 40',len(raw),hashlib.sha256(raw).hexdigest())
