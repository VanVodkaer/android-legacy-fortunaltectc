"""Use the goldfish/FVP SwiftShader configuration only in isolated virtual builds."""
from pathlib import Path
import os,json,hashlib
lab=Path(os.environ['LAB']).resolve()
root=lab/'los19'
def emulator_graphics(put,path):
    for domain in ('surfaceflinger','bootanim'):
        f='device/generic/goldfish/sepolicy/common/'+domain+'.te'
        src=(root/f).read_text().splitlines()
        rule='allow '+domain+' self:process execmem;'
        assert src.count(rule)==1
        put(path/(domain+'.te'),('# QEMU SwiftShader only. From '+f+'\n'+rule+'\n').encode())
def generate():
    base=lab/'emulator-policy32'
    upper=base/'overlay'
    table={}
    def put(name,data):
        f=upper/name
        f.parent.mkdir(exist_ok=True,parents=True)
        assert not f.is_symlink() and f.resolve().is_relative_to(upper)
        if not f.exists() or f.read_bytes()!=data:f.write_bytes(data)
        table[str(name)]=hashlib.sha256(data).hexdigest()
    ed=Path('device/samsung/fortunaltectc')
    product=ed/'lineage_fortunaltectc.mk'
    orig=(root/product).read_text()
    assert 'PRODUCT_REQUIRES_INSECURE_EXECMEM_FOR_SWIFTSHADER' not in orig
    orig=orig.replace('lineage_fortunaltectc','lineage_ctcvirt32')
    assert 'lineage_ctcvirt32' in orig
    put(ed/'lineage_ctcvirt32.mk',(orig+'\n# Disposable virtual target.\nPRODUCT_REQUIRES_INSECURE_EXECMEM_FOR_SWIFTSHADER := true\n').encode())
    products=ed/'AndroidProducts.mk'
    put(products,(root/products).read_text().replace('lineage_fortunaltectc','lineage_ctcvirt32').encode())
    board=ed/'BoardConfig.mk'
    contents=(root/board).read_text()
    assert 'BOARD_SEPOLICY_M4DEFS += ctc_single_slot=true' in contents
    put(board,(contents+'\nBOARD_VENDOR_SEPOLICY_DIRS += device/ctc/virt-screen/sepolicy\n').encode())
    emulator_graphics(put,Path('device/ctc/virt-screen/sepolicy'))
    assert set(str(f.relative_to(upper)) for f in upper.rglob('*') if f.is_file())==set(table)
    (base/'overlay-hashes.json').write_text(json.dumps(table,indent=2,sort_keys=True)+'\n')
    print('Created read-only virtual-policy source layer with',len(table),'entries')
if __name__=='__main__':generate()

