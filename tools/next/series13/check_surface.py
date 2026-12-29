"""Run the identical Mesa sizing and mapping functions in standalone host/ARM tests."""
from policy import ok,sha,work
from pathlib import Path
import os,sys,subprocess as sp,json
src=Path(__file__).parent
def test(dest):
    ok(not dest.exists() and dest.parent==work and dest.resolve()==dest and os.getuid()!=0,'new test')
    dest.mkdir()
    original=(src/'ctc_surface.c').read_text()
    body=original[:original.index('#include "pipe/')]+'''
#include <stdbool.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
struct sw_displaytarget;
struct sw_winsys;
#define PIPE_MAP_WRITE 2
'''+original[original.index('struct ctc_target {'):original.index('static bool ctc_supported')]+original[original.index('static bool ctc_layout'):original.index('static struct sw_displaytarget *ctc_new')]+original[original.index('static void *ctc_access'):original.index('static void ctc_unmap')]+original[original.index('static void ctc_free'):original.index('static void ctc_destroy')]
    test=dest/'isolated.c'
    test.write_text(body+(src/'surface_test.c').read_text())
    results={}
    for tag,cc,run in [('host',['gcc','-fsanitize=address,undefined','-fno-omit-frame-pointer'],[]),
          ('arm64',['aarch64-linux-gnu-gcc','-static','--sysroot='+os.environ['LHOST']],['qemu-aarch64-static','-cpu','cortex-a53']),
          ('arm32',['arm-linux-gnueabi-gcc','-static','--sysroot='+os.environ['TOP']+'/cross','-march=armv7-a'],['qemu-arm-static','-cpu','cortex-a15'])]:
        out=dest/tag
        sp.run([*cc,'-O2','-g0','-Werror=implicit-function-declaration',test,'-o',out],check=True)
        r=sp.run([*run,out],capture_output=True,text=True,timeout=30)
        print(tag,r.returncode,r.stdout.strip()[:113],r.stderr.strip()[:321])
        ok(r.returncode==0 and not r.stderr and 'PASS' in r.stdout,'surface tests '+tag)
        results[tag]=dict(report=r.stdout.strip(),sha256=sha(out))
    (dest/'results.json').write_text(json.dumps(dict(source=sha(src/'ctc_surface.c'),test=sha(test),runs=results),indent=2)+'\n')
if __name__=='__main__':test(work/('surface-test'+sys.argv[1]))

