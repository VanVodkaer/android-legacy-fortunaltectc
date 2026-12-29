"""Omit standalone extras only for the CTC products, at module selection time."""
from ctc_source import *
import re
gate='$(filter lineage_fortunaltectc lineage_ctcvirt32 lineage_ctcvirt64,$(TARGET_PRODUCT))'
plan={
    'build/make/target/product/handheld_system.mk':['BasicDreams','EasterEgg','Traceur'],
    'build/make/target/product/full_base.mk':['PhotoTable'],
    'build/make/target/product/aosp_product.mk':['PhotoTable'],
    'vendor/lineage/config/common_mobile.mk':['Backgrounds'],
    'vendor/lineage/config/common.mk':['Updater'],
    'device/samsung/msm8916-common/msm8916.mk':['FMRadio','qcom.fmradio'],
}
def stage():
    out={}
    for n,names in plan.items():
        b=read(n)
        for name in names:
            repl='$(if '+gate+',,'+name+')'
            if repl in b:continue
            token='(?m)^(    )'+re.escape(name)+r'(?= *(?:\\)?$)'
            b,count=re.subn(token,lambda m:m[1]+repl,b)
            assert count==1,(n,name,count)
        if n=='vendor/lineage/config/common.mk':
            key='PRODUCT_COPY_FILES += \\\n    vendor/lineage/prebuilt/common/etc/init/init.lineage-updater.rc:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/init/init.lineage-updater.rc\n'
            assert b.count(key)==1
            tagged='ifeq ('+gate+',)\n'+key+'endif\n'
            if tagged not in b:b=b.replace(key,tagged)
        out[n]=b
    return out
if __name__=='__main__':
    changes=stage()
    if '--apply' in sys.argv:
        for n,s in changes.items():save(n,s)
        export()
    print('CTC Lite selections:',len(changes),'makefiles')

