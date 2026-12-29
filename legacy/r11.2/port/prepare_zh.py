"""Make a compact, Latin + Chinese TWRP font on the Windows build host."""
import xml.etree.ElementTree as ET
import io,hashlib,gzip
from fontTools import subset
from fontTools.ttLib import TTFont
from bootimage import ROOT,require,sha256,W

src=ROOT/"sources/twrp-zh"
orig=(src/"DroidSansFallback.ttf").read_bytes()
require(sha256(orig)=="f63694f2d0910e2f31d00a818e23b13c8e3a24af04672789c19c1fb1c9da24ce","TWRP font source")
font=TTFont(io.BytesIO(orig),recalcTimestamp=False)
print("Font",font["name"].getDebugName(1),font["name"].getDebugName(13))
lang=(src/"zh_CN.xml").read_text(encoding='utf-8')
# The English TWRP theme cannot render Han characters until the Chinese
# override font has loaded. Keep the Latin label usable after a data reset.
label="Chinese (Simplified) 简体中文"
lang=lang.replace("<display>Chinese (Simplified)</display>","<display>"+label+"</display>")
require(ET.fromstring(lang).findtext("display")==label,"visible language label")
assert lang.count('filename="DroidSansFallback.ttf"')==4
texts="".join(ET.fromstring(lang).itertext())+"简体中文电信版三星刷机包型号检查继续系统数据恢复备份固件电池安装失败操作日志存储分区开机重启关机取消选择"
chars=set(ord(c) for c in texts if ord(c)>31)
chars.update(range(32,127))
avail=set(font.getBestCmap())
missing=chars-avail
require(not missing,"missing translated glyphs "+str(sorted(missing)))
# Include common punctuation and all first-level GB2312 characters to keep
# Chinese filenames and the installer text legible on the 13 MiB test slot.
for lead in list(range(0xa1,0xaa))+list(range(0xb0,0xd8)):
    for tail in range(0xa1,0xff):
        try:chars.add(ord(bytes([lead,tail]).decode("gb2312")))
        except UnicodeDecodeError:pass
chars|=set(range(0xa0,0x250))
opt=subset.Options()
opt.name_IDs=[0,1,2,3,4,5,6,13,14]
opt.recalc_timestamp=False
opt.hinting=True
s=subset.Subsetter(options=opt)
s.populate(unicodes=chars&avail)
s.subset(font)
for i,v in [(1,"CTC Recovery Sans"),(3,"CTCRecoverySans-1"),(4,"CTC Recovery Sans"),(6,"CTCRecoverySans")]:
    font["name"].setName(v,i,3,1,1033)
out=io.BytesIO()
font.save(out)
raw=out.getvalue()
check=TTFont(io.BytesIO(raw))
# A few mirrored mathematical operators are retained by OpenType layout.
require(chars&avail<=set(check.getBestCmap()),"requested glyph missing")
dest=W/"zh"
dest.mkdir(exist_ok=True)
(dest/"DroidSansFallback.ttf").write_bytes(raw)
(dest/"zh_CN.xml").write_bytes(lang.encode("utf-8"))
print("Coverage",len(chars&avail),"bytes",len(raw),"gzip",len(gzip.compress(raw,mtime=0)),sha256(raw))
