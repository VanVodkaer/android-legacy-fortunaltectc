"""Derive a single CTC diagnostic tree from the installed custom recovery.

Only reads the rev11 hardware description. Emits a new tree with the phone
identity restricted, a reserved console buffer and the Android first stage.
"""
from compare_regions import cwm_tree
from compare_board import nodes,numbers
from bootimage import *
import json

def emit(tree):
    b=bytearray()
    strings=bytearray()
    addr={}
    def add(n): b.extend(struct.pack(">I",n))
    def write(path):
        add(1)
        b.extend(pad(path.rsplit("/",1)[-1].encode()+b"\0",4))
        for k,v in tree[path].items():
            if k not in addr:
                addr[k]=len(strings)
                strings.extend(k.encode()+b"\0")
            add(3);add(len(v));add(addr[k]);b.extend(pad(v,4))
        for child in children[path]:
            write(child)
        add(2)
    children={p:[] for p in tree}
    for k in tree:
        if k!="/":children[k.rsplit('/',1)[0] or "/"].append(k)
    write("/");add(9)
    offset=56+len(b)
    h=struct.pack(">10I",0xd00dfeed,offset+len(strings),56,offset,40,17,16,0,len(strings),len(b))
    data=h+bytes(16)+b+strings
    require(nodes(data)==tree,"DTS round trip")
    return data

def encode(*nums):return struct.pack(">"+str(len(nums))+"I",*nums)

def compat():
    t=cwm_tree()
    require(t["/"]["model"]==b"Samsung FORTUNA PROJECT Rev11\0","board")
    require(numbers(t["/"]["qcom,board-id"])[:2]==[0xce08ff01,11],"identity")
    require(t["/memory/external_image__region@0"]["reg"]==encode(0,0x85a00000,0,0xe00000),"memory")
    require(t["/chosen"]=={},"no boot parameters retained")
    t["/"]["qcom,msm-id"]=encode(206,0)
    t["/"]["qcom,board-id"]=encode(0xce08ff01,11)
    gpio,=[v["zinitix,vdd_en-gpio"][:4] for v in t.values() if "zinitix,vdd_en-gpio" in v]
    require(any(v.get("linux,phandle")==gpio and "gpio-controller" in v for v in t.values()),"GPIO phandle")
    t["/soc/samsung,simslot"]={"compatible":b"simslot\0","samsung,sim-slot":gpio+encode(106,1),
                             "low-is-dual":b"","status":b"ok\0"}
    t["/memory/pstore_reserve_mem_region@0"]={"linux,reserve-contiguous-region":b"",
      "linux,reserve-region":b"","linux,remove-completely":b"",
      "reg":encode(0,0x9ff00000,0,0x100000),"label":b"pstore_reserve_mem\0"}
    # Android 11 first-stage mount on an older, non-Treble eMMC layout.
    m=nodes((W/"kernel/msm8916-sec-fortunactc-r11.dtb").read_bytes())
    t.setdefault("/firmware",{})
    require('/firmware/android' not in t,"already configured")
    for name,props in m.items():
        if name.startswith('/firmware/android'):t[name]=props
    require(t["/firmware/android/fstab/system"]["dev"]==b"/dev/block/platform/soc.0/7824900.sdhci/by-name/system\0","system layout")
    blob=emit(t)
    qcdt(blob)
    (W/"compat").mkdir(exist_ok=True)
    (W/"compat/ctc-rev11.dtb").write_bytes(blob)
    print("CTC rev11 diagnostic DTB",len(blob),sha256(blob))
if __name__=="__main__":compat()
