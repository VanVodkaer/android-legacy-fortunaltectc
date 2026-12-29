"""Keep the 32.0 private policy snapshot consistent. No public API or test changes."""
from ctc_source import *
def sync():
    priv='system/sepolicy/private/su.te'
    api='system/sepolicy/prebuilts/api/32.0/private/su.te'
    before=(initial/priv).read_text()
    old='  # su is also permissive to permit setenforce.\n  permissive su;\n'
    stage='  # su is also permissive to permit setenforce.\n  # Keep the su domain enforcing in the offline 12L build.\n'
    assert before.count(old)==1
    strict=before.replace(old,'  # The CTC 12L lab keeps this domain enforcing in userdebug as well.\n')
    assert read(priv) in (strict,before.replace(old,stage))
    assert read(api) in (strict,before)
    for n in [priv,api]:save(n,strict)
    assert (initial/api).read_bytes()==(initial/priv).read_bytes() and 'permissive su;' not in strict
    assert path(priv).read_bytes()==path(api).read_bytes()
    export()
if __name__=='__main__':sync()

