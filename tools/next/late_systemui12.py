"""Unregister the Lineage clock listener when the view goes away."""
from legacy_process12 import old
from ctc_source import lab,root,save,export
import hashlib,sys
name='frameworks/base/packages/SystemUI/src/com/android/systemui/statusbar/phone/fragment/CollapsedStatusBarFragment.java'
def stage():
    source=old(name)
    assert hashlib.sha256(source.encode()).hexdigest()=='b1a49931509201d8ed92cac3be05a5966c2db9458f76ececb333d1e43f1d2e4b'
    add='Dependency.get(TunerService.class).addTunable(this, StatusBarIconController.ICON_HIDE_LIST);'
    remove='Dependency.get(TunerService.class).removeTunable(this);'
    assert source.count(add)==1 and 'removeTunable(' not in source
    assert source.index('public void onViewCreated(')<source.index(add)<source.index('public void onResume(')
    mark='        super.onDestroyView();'
    assert source.count(mark)==1
    after=source.replace(mark,'''        // The listener is view-scoped. A later settings update must not
        // call getIconHideList() with a detached fragment's null context.
        '''+remove+'\n'+mark)
    assert after.index('public void onDestroyView()')<after.index(remove)<after.index(mark)
    dest=lab/'compat32/source'/name
    dest.parent.mkdir(parents=True,exist_ok=True)
    if not dest.is_file() or dest.read_text()!=after:dest.write_text(after)
    return after
if __name__=='__main__':
    result=stage()
    if '--apply' in sys.argv:
        assert (root/name).read_text() in [old(name),result]
        save(name,result);export()
    print('SystemUI: one addTunable in onViewCreated, one removeTunable in onDestroyView.')

