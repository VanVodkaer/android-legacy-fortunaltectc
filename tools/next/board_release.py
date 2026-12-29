"""Prepare a non-flashable, self-tested reference package."""
from export_lab import *
import sys
d=lab/'mainline-rev11'
name='SM-G5309W-Rev11-ARM64-board-lab.tar.gz'
src_linux=notes/'ARM64/Source/linux-6.18.71.tar.xz'
def copy_files(src,dst,items):
    for n in items:copy(src/n,dst/n)
def folder(src,dst):
    for p in sorted(src.rglob('*')):
        if p.is_file():copy(p,dst/p.relative_to(src))
def prepare(tree,v):
    index=jread(d/'board-source-hashes.json')
    for k,(old,new) in index.items():
        original=lab/'src/linux-6.18.71'/k
        check((sha(original) if original.exists() else None)==old,k)
        check(sha(d/'tree'/k)==new,k)
    feat=jread(d/'android64-options.json')
    tests=jread(d/'demo-results.json')
    check(feat['satisfied_base_y']==225 and feat['base_enabled']==239,feat)
    check(tests['script']==sha(d/'demo/run_board_selftest.py')==sha(here/'run_board_selftest.py'),'runner')
    check(tests['fixtures']==sha(d/'demo/samples.json') and len(tests['observations'])==4,'fixtures')
    check(sha(d/'recipe/board-check.json')==sha(d/'board-check.json'),'replay manifest')
    check(sha(d/'recipe/board.patch')==sha(d/'board.patch'),'patch')
    check(sha(src_linux)=='d11c81147c62c5e79497a5b21c53e157cc76ffca768b677f52d8433664896536','source')
    folder(d/'recipe',tree/'recipe')
    folder(d/'demo',tree/'demo')
    folder(d/'brightness',tree/'optional-r112-source')
    copy_files(d,tree/'verification',('android-common-inputs.json','android64-options.json','demo-results.json',
        'ctc-data.h','panel-data.json','results.arm64','results.host','mock.config'))
    copy_files(here,tree/'tools',('ctc_board64.py','rev11_panel.py','android64_config.py','build_board64.sh',
        'ctc-steps.h','panel-samsung-ctc-rev11.c','ctc-rev11-drivers.dtsi','ctc_iio_mock.c','check_panel.c',
        'check_board64.py','rebuild_board64.py','brightness_review.py','virt_check.c','virt_net_check.h',
        'virt_iio.h','virt_hal.h','virt_hal.c','virt_quota.h','qemu_console.py','CtcRuntime.java','run_virt.sh'))
    copy(lab/'los19/kernel/configs/s/android-5.10/android-base.config',tree/'verification/android-S-base.config')
    copy(d/'tree/COPYING',tree/'licenses/linux-COPYING')
    copy(d/'tree/LICENSES/preferred/GPL-2.0',tree/'licenses/GPL-2.0')
    copy(d/'tree/LICENSES/exceptions/Linux-syscall-note',tree/'licenses/Linux-syscall-note')
    report=jread(d/'board-check.json')
    check(sha(d/'demo/Image.gz')==report['image']['gzip_sha256'],'image')
    check(sha(d/'demo/sensor-test-only.gz')==report['separate_test_image']['sha256'],'mock')
    check(sha(d/'results.arm64')==sha(d/'results.host'),'panel output')
    for log in ('h64-r11-rev11','h64-r11-oem'):
        rows=summary_lines(lab/('logs/'+log+'.log'),r'^(GUEST |NATIVE |ANDROID read_only|ro.system.build.version.sdk=|BIONIC_|CAMERA_DAEMON_LINKER_LIST |RESULT )')
        check('BIONIC_SUMMARY ok=12 total=12' in rows and 'CAMERA_DAEMON_LINKER_LIST failed=0' in rows and 'RESULT PASS' in rows,log)
        write(tree/'verification'/(log+'.txt'),'\n'.join(rows)+'\n')
    if v:
        replay=jread(d/('outcome'+v+'.json'))
        check(replay['pass'] and replay['patch_sha256']==sha(d/'recipe/board.patch') and replay['files_checked']==len(index),'rebuild')
        jsave(tree/'verification/rebuild.json',replay)
    copy(here/'board_notes.md',tree/'README.md')
def main():
    v=sys.argv[1] if len(sys.argv)>1 else ''
    if v:check(re.fullmatch('[0-9]{2}',v),'label')
    with tempfile.TemporaryDirectory(dir=lab) as tmp:
        tree=Path(tmp)/'board'
        stage=Path(tmp)/'stage'
        prepare(tree,v)
        pack(tree,stage/name)
        if not v:return
        lines=(tree/'README.md').read_text()
        write(stage/'实验报告.md',lines+'\n\n## 附件校验\n\n['+name+']('+name+') 的 SHA-256 为 \x60'+sha(stage/name)+'\x60。\n')
        for p in ('recipe/board-check.json','verification/rebuild.json','verification/demo-results.json',
                  'verification/android64-options.json','optional-r112-source/brightness.json'):
            copy(tree/p,stage/'Verification'/Path(p).name)
        if '--publish' in sys.argv:publish(stage,'Board64')
if __name__=='__main__':main()

