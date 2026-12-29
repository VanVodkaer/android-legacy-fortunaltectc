"""Adapt the Android Common ashmem C driver for the isolated Linux 6.18 guest."""
from pathlib import Path
import os, hashlib, difflib, json
lab=Path(os.environ['LAB']).resolve()
d=lab/'guest64a'
tree=d/'tree'
r=d/'recipe'
src=lab/'ashmem-check/originals'
pin='c0a5051a72853684b8d1badb447b68bed00a3f92'
inputs={'ashmem.c':'84d62fe0286680ecdb474f3ba1a9a51f3f25da096a0302a7b0d49156b4266f17',
        'ashmem.h':'86f0d36ea8cd927acdce79a4e5262bc24bcdc1fa2416bff2a165cc50029ccd98',
        'uapi/ashmem.h':'99834c16bacd58c19d2e4f37abf729e45e505afbef0e236389a891751d12c95c'}
def sha(b):return hashlib.sha256(b).hexdigest()
def convert(text):
    def rep(a,b):
        nonlocal text
        assert text.count(a)==1,a
        text=text.replace(a,b)
    rep('#include <linux/page_size_compat.h>','#include <linux/shrinker.h>\n#include <linux/sched/mm.h>')
    rep('current->mm->get_unmapped_area(file,','mm_get_unmapped_area(current->mm, file,')
    rep('__PAGE_ALIGN(asma->size)','PAGE_ALIGN(asma->size)')
    start=text.index('static struct shrinker ashmem_shrinker = {')
    end=text.index('};',start)+2
    text=text[:start]+'static struct shrinker *ashmem_shrinker;'+text[end:]
    assert text.count('(&ashmem_shrinker, &sc)')==2
    text=text.replace('(&ashmem_shrinker, &sc)','(ashmem_shrinker, &sc)')
    start=text.index('\tret = misc_register(&ashmem_misc);')
    end=text.index('\tpr_info("initialized',start)
    text=text[:start]+'''	ashmem_shrinker = shrinker_alloc(0, "android-ashmem");
	if (!ashmem_shrinker)
		goto out_free2;
	ashmem_shrinker->count_objects = ashmem_shrink_count;
	ashmem_shrinker->scan_objects = ashmem_shrink_scan;
	ashmem_shrinker->seeks = DEFAULT_SEEKS * 4;
	shrinker_register(ashmem_shrinker);

	ret = misc_register(&ashmem_misc);
	if (ret) {
		pr_err("failed to register misc device!\\n");
		goto out_shrinker;
	}

'''+text[end:]
    rep('out_demisc:\n\tmisc_deregister(&ashmem_misc);','out_shrinker:\n\tshrinker_free(ashmem_shrinker);')
    return text
def generate():
    assert d.is_dir() and tree.is_dir() and not tree.is_symlink()
    cfg=(d/'out/.config').read_text()
    assert all(('CONFIG_'+k+'=y\n') in cfg for k in ('SHMEM','COMPAT','MMU','ANDROID_BINDER_IPC','ARM64_4K_PAGES'))
    patch=[]
    beforeafter={}
    def change(k,old,text):
        f=tree/k
        assert f.resolve().is_relative_to(tree) and not f.is_symlink()
        f.parent.mkdir(parents=True,exist_ok=True)
        if not f.exists() or f.read_text()!=text:f.write_text(text)
        patch.extend(difflib.unified_diff((old or '').splitlines(True),text.splitlines(True),
            'a/'+k if old else '/dev/null','b/'+k))
        beforeafter[k]=[sha(old.encode()) if old else None,sha(f.read_bytes())]
    for fn,digest in inputs.items():
        b=(src/fn).read_bytes()
        assert sha(b)==digest,fn
        content=b.decode()
        if fn=='ashmem.c':content=convert(content)
        change('drivers/android/'+fn,None,content)
    k='drivers/android/Makefile'
    old=(lab/'guest64/tree'/k).read_text()
    change(k,old,old+'\n# QEMU ARM64 guest, Android 12L ashmem ABI.\nobj-$(CONFIG_ANDROID_BINDER_IPC) += ashmem.o\n')
    (r/'ashmem.patch').write_text(''.join(patch))
    index=json.loads((lab/'guest64/recipe/guest64.json').read_text())
    index['shared_memory']=beforeafter
    index['ashmem_source']=dict(project='https://android.googlesource.com/kernel/common',path='drivers/staging/android/',commit=pin,sha256=inputs)
    index['inputs']['ashmem.patch']=sha((r/'ashmem.patch').read_bytes())
    (r/'guest64.json').write_text(json.dumps(index,indent=2,sort_keys=True)+'\n')
    print('ashmem guest patch',index['inputs']['ashmem.patch'])
if __name__=='__main__':generate()

