#!/usr/bin/env python3
"""Check the optional source-only R11.2 brightness fix, without editing the kernel."""
from pathlib import Path
import hashlib,json,re,subprocess as sp,os,sys,difflib,tempfile
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    src,data,dest=map(Path,sys.argv[1:])
    name='drivers/video/msm/mdss/mdss_hx8389c_qHD_dsi_panel.c'
    path=src/name
    orig=path.read_bytes().decode()
    fixed=orig
    for first,idx,val in ((225,224,220),(84,83,68)):
        anchor=next(line for line in fixed.splitlines(True) if line.startswith(f'\tcase {first} ...'))
        assert fixed.count(anchor)==1
        fixed=fixed.replace(anchor,anchor+f'\tcase {idx} : backlightlevel = {val} ; break;\n')
    diff=''.join(difflib.unified_diff(orig.splitlines(True),fixed.splitlines(True),'a/'+name,'b/'+name))
    dest.mkdir(exist_ok=True,parents=True)
    (dest/'brightness-3.10-source-only.patch').write_text(diff)
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        (d/name).parent.mkdir(parents=True)
        (d/name).write_text(orig)
        sp.run(['patch','-s','--batch','-p1','--fuzz=0'],input=diff.encode(),cwd=d,check=True)
        assert (d/name).read_bytes()==fixed.encode()
        def function(source,which):
            t=re.search(r'static unsigned char get_brightness_mapped\(int bl_level\)\s*\{.*?return backlightlevel;\s*}',source,flags=re.S)
            assert t
            return t[0].replace('get_brightness_mapped',which)
        (d/'compare.c').write_text('#include <stdio.h>\n'+function(orig,'old_map')+'\n'+function(fixed,'new_map')+'''
int main(void) {
    int i;
    for (i=0;i<256;++i) printf("%d %d %d\\n",i,old_map(i),new_map(i));
    return 0;
}
''')
        opts=['-std=gnu99','-O2','-Wall','-Wextra','-Werror','compare.c','-o','test']
        sp.run(['gcc',*opts],cwd=d,check=True)
        rows=sp.check_output(['./test'],cwd=d)
        env=os.environ
        flags=['--sysroot='+env['TOP']+'/cross'] if env.get('TOP') else []
        sp.run(['arm-linux-gnueabi-gcc',*flags,'-march=armv7-a','-mfloat-abi=soft','-marm','-static',*opts],cwd=d,check=True)
        assert rows==sp.check_output(['qemu-arm-static','-cpu','cortex-a15','./test'],cwd=d)
        items=[list(map(int,line.split())) for line in rows.splitlines()]
        changes=[x for x in items if x[1]!=x[2]]
        assert changes==[[83,29,68],[224,29,220]]
        assert [i[0] for i in items]==list(range(256))
        assert [i[2] for i in items]==json.loads(data.read_text())['brightness']
        assert [i[2] for i in items]==sorted(i[2] for i in items)
        assert path.read_bytes()==orig.encode()
        (dest/'brightness-host-armv7.txt').write_bytes(b'index original candidate\n'+rows)
        report={'file':name,'original':sha(orig.encode()),'candidate':sha(fixed.encode()),'changed':changes,
                'tested_levels':len(items),'monotone':True,'identical_results':['gcc x86_64','qemu-arm cortex-a15'],
                'no_device_writes':True,'matches_rev11_64bit_table':True}
        (dest/'brightness.json').write_text(json.dumps(report,indent=2)+'\n')
        print('Brightness C test passed',changes)
if __name__=='__main__':main()

