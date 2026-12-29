"""Read boot metadata and selected board parameters in RAM, no partition copy.

Only use from the handset's existing CWM. Save a hardware comparison with
no bootloader/environment identifiers, no command lines or whole DT blobs.
"""
import base64,struct,subprocess,sys,json,re
from bootimage import ROOT,PAGE,DTB,HDR,require,sha256,align

def nodes(b):
    magic,size,off,strings=struct.unpack_from(">4I",b)
    require(magic==0xd00dfeed and len(b)>=size,"invalid FDT")
    stack=[]
    values={}
    while off<size:
        typ=struct.unpack_from(">I",b,off)[0]
        off+=4
        if typ==1:
            end=b.index(0,off)
            stack.append(b[off:end].decode())
            off=align(end+1,4)
            values["/".join(stack) or "/"]={}
        elif typ==2:
            stack.pop()
        elif typ==3:
            l,ind=struct.unpack_from(">II",b,off)
            off+=8
            key=b[strings+ind:b.index(0,strings+ind)].decode()
            values["/".join(stack) or "/"][key]=b[off:off+l]
            off+=align(l,4)
        elif typ==4:continue
        elif typ==9:
            require(not stack,"FDT node nesting")
            return values
        else:raise ValueError("invalid tag")
    raise ValueError("invalid FDT length")

def numbers(b):
    return list(struct.unpack(">"+str(len(b)//4)+"I",b))

def selected(data):
    result={}
    keep=re.compile(r"(board-id|msm-id|panel-(width|height|framerate|name|timings)|timing|pulse-width|porch|gpio|^gpios$|_resolution|pname|low-is-dual|,irq-|temp_table_(adc|data)|temp_(high|low)_(recovery|threshold)|voltage|charging_current|current_limit|init-powerlevel|dsi-on-command$|dsi-off-command$|vreg-(name|min|max)|,cpufreq-table|gpu-freq)")
    for path,p in nodes(data).items():
        key=path.split("/")[-1]
        if (path!="/" and not re.search(r"(8389|dsi@|dsi0|camera@|rt5033|sm5502|zinitix|bt541|gp2a|k2hh|pn547|simslot|gpio-keys|gpio_keys|vol_up|home_key|gpio_home|volume.?up|battery|charger|gp[u-].*level|cpufreq|mdss_dsi|touchscreen)",path.lower())
                and not re.search(rb"(zinitix|qpnp-pon|sec-battery|gpio-keys|rt5033|sm5502|pn547|msm-cpufreq|mdss-dsi)",p.get("compatible",b""))):
            continue
        d={}
        for k,v in p.items():
            if not (keep.search(k) or k in ("compatible","label","model","linux,code","status")):continue
            if v and len(v)<180 and v[-1]==0 and all(32<=i<127 or i==0 for i in v) and v[0]!=0:
                d[k]=v.rstrip(b"\0").decode().replace("\0",",")
            elif "command" in k or len(v)>256:
                d[k]={"len":len(v),"sha256":sha256(v)}
            elif len(v)%4==0:
                d[k]=numbers(v)
            else:d[k]=v.hex()
        if d:result[path]=d
    return result

def read_hardware(serial):
    cmd=["adb","-s",serial,"shell"]
    def shell(s):
        return subprocess.check_output(cmd+[s],timeout=35).replace(b"\r",b"").strip()
    require(shell("getprop ro.bootloader")==b"G5309WKEU1AOI1","bootloader")
    require(shell("getprop ro.build.display.id")==b"KTU84P.G5309WZNU1AOE2","CWM build")
    require(shell("cat /sys/class/block/mmcblk0p16/uevent | grep PARTNAME")==b"PARTNAME=boot","p16")
    require(shell("cat /sys/class/block/mmcblk0p17/uevent | grep PARTNAME")==b"PARTNAME=recovery","p17")
    def get(n,offset,length):
        require(n in (16,17) and offset%512==0 and length<400000,"metadata request")
        source=f"dd if=/dev/block/mmcblk0p{n} bs=512 skip={offset//512} count={(length+511)//512} 2>/dev/null | busybox base64"
        v=base64.b64decode(b"".join(shell(source).split()),validate=True)
        require(length<=len(v),"short read")
        return v[:length]
    report={}
    for n in [16,17]:
        h=HDR.unpack_from(get(n,0,PAGE))
        require(h[0]==b"ANDROID!" and h[8]==PAGE,"old boot format")
        pos=sum(align(v) for v in [PAGE,h[1],h[3],h[5]])
        table=get(n,pos,PAGE)
        typ,version,count=struct.unpack_from("<4sII",table)
        print("Partition",n,"address fields",[hex(h[i]) for i in (2,4,6,7)],"DT",version,count)
        require(typ==b"QCDT" and version in (1,2,3),"unexpected QCDT")
        width={1:5,2:6,3:10}[version]
        require(12+width*4*count<=len(table),"long QCDT")
        rows=[struct.unpack_from("<"+"I"*width,table,12+width*4*i) for i in range(count)]
        candidates=[r for r in rows if r[:3]==(206,0xce08ff01,11)]
        print("Board matches",candidates)
        if not candidates:print("QCDT sample",rows[:4])
        require(len(candidates)==1,"board ID not found")
        row=candidates[0]
        require(row[-2]+row[-1]<=h[9],"QCDT length")
        tree=get(n,pos+row[-2],row[-1])
        report[str(n)]={"physical_addresses":[hex(h[i]) for i in (2,4,6,7)],"page":h[8],"qcdt":row[:4],"tree":selected(tree)}
    report["port"]={"tree":selected(DTB.read_bytes())}
    (ROOT/"hardware/board-comparison.json").write_text(json.dumps(report,indent=2)+"\n")

if __name__=="__main__":read_hardware(sys.argv[1])
