"""Compare an unmounted Android 11 system partition against the delivered ZIP.

Never writes the handset. Only accept the four observed ext4 mount-accounting
fields in a clean, non-journaled filesystem. Compare every byte after block 0.
"""
import hashlib, json, struct, zipfile
from bootimage import ROOT,W,SYSTEM,require,sha256
from check_phone import ROM

SAMPLE=ROOT/"logs/ctc-raw-first.block"
LIVE=W/"ctc-final-compare.img"
FIELDS={"s_mtime":(0x2c,"I"),"s_wtime":(0x30,"I"),
        "s_mnt_count":(0x34,"H"),"s_kbytes_written":(0x178,"Q")}

def classify(original,observed):
    require(len(original)==len(observed)==4096,"wrong block size")
    require(original[1080:1084]==b"\x53\xef\x01\x00","original not a clean ext filesystem")
    require(struct.unpack_from("<I",original,1024+24)[0]==2,"expected 4KiB ext4")
    require(struct.unpack_from("<I",original,1024+4)[0]*4096==SYSTEM,"ext4 block count")
    require(struct.unpack_from("<I",original,1024+92)[0]&4==0,"unexpected journal")
    changes={}
    normalized=bytearray(observed)
    for key,(delta,kind) in FIELDS.items():
        off=1024+delta
        fmt="<"+kind
        a,b=(struct.unpack_from(fmt,data,off)[0] for data in (original,observed))
        changes[key]=[a,b]
        struct.pack_into(fmt,normalized,off,a)
    require(normalized==original,"unexpected change inside block 0")
    require(changes["s_mnt_count"][0]==0 and 0<changes["s_mnt_count"][1]<=20,"mount count")
    require(changes["s_mtime"][1]==changes["s_wtime"][1],"different mount and write times")
    require(0<changes["s_kbytes_written"][1]-changes["s_kbytes_written"][0]<=100,"write statistic")
    return changes

def compare(expected,live_hash=None):
    sha=hashlib.sha256()
    raw=hashlib.sha256()
    tail=hashlib.sha256()
    reference=SAMPLE.read_bytes()
    require(sha256(reference)=="f22485dcabd0ca6605f82776e445e37fc33f3d598cff12344994bda40ebed632",
            "unexpected ext4 header sample")
    from contextlib import ExitStack
    with ExitStack() as stack:
        z=stack.enter_context(zipfile.ZipFile(ROM))
        require(z.getinfo("system.img").file_size==SYSTEM,"incorrect zip system size")
        packaged=stack.enter_context(z.open("system.img"))
        actual=None
        if live_hash is not None:
            require(not LIVE.is_symlink() and LIVE.stat().st_size==SYSTEM,"incomplete raw transfer")
            actual=stack.enter_context(LIVE.open("rb"))
            require(actual.read(4096)==reference,"different live header")
        first=packaged.read(4096)
        fields=classify(first,reference)
        diffs=[i for i,(a,b) in enumerate(zip(first,reference)) if a!=b]
        sha.update(first)
        raw.update(reference)
        off=4096
        while off<SYSTEM:
            data=packaged.read(min(SYSTEM-off,2**20))
            require(len(data)>0,"partial system image")
            read=actual.read(len(data)) if actual else data
            require(read==data,"unexpected system change at or after byte "+str(off))
            sha.update(data)
            raw.update(read)
            tail.update(data)
            off+=len(data)
        require(off==SYSTEM and not packaged.read(1) and sha.hexdigest()==expected,"ZIP verification")
        if actual:
            require(not actual.read(1) and raw.hexdigest()==live_hash,"handset and USB reads do not agree")
    return {"package_sha256":sha.hexdigest(),"observed_sha256":raw.hexdigest(),
            "byte_count":off,"changed_offsets":diffs,"fields":fields,
            "after_block0_sha256":tail.hexdigest(),"fully_compared":live_hash is not None}

if __name__=="__main__":
    state=json.loads((ROOT/"docs/system-edits.json").read_text())
    print(json.dumps(compare(state["system"]),indent=2))
