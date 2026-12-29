"""Check the real ARM shared library and the local host-side boundary tests."""
from sdk import *
import fix, startup, tempfile, gzip

def part(data,start,stop):
    i=data.index(start)
    return data[i:data.index(stop,i)]

def fixture(tree,out):
    read=lambda name:(tree/ROOT/name).read_text()
    h=read('msm8916/hw_info.c')
    u=read('audio_extn/utils.c')
    a=read('audio_hw.c')
    p=read('msm8916/platform.c')
    main=a[a.index('static int adev_open(const hw_module_t *module, const char *name,'):]
    body={
        'HWINFO':part(h,'struct hardware_info {','void hw_info_append_hw_type('),
        'SCAN':part(u,'#define MAX_SND_CARD 8','    return -1;\n}')+'    return -1;\n}',
        'PLATFORM':part(p[p.index('void *platform_init('):],'    snd_card_num = audio_extn_utils_get_snd_card_num();','    update_codec_type(snd_card_name);'),
        'LOCK':part(main,'    int init_result = pthread_mutex_init','    adev->device.common.tag'),
        'COUNTERS':part(main,'    adev->snd_dev_ref_cnt = calloc','    voice_init(adev);'),
        'OPEN':part(main,'    adev->platform = platform_init(adev);','    if (access(VISUALIZER_LIBRARY_PATH'),
    }
    data=(HERE/'fixtures.c').read_text()
    for name,code in body.items():
        data=fix.edit(data,'/* SRC:'+name+' */',code)
    check('/* SRC:' not in data,'fixture incomplete')
    (out/'checks.c').write_text(data)
    subprocess.run(['gcc','-std=gnu11','-Wall','-Wextra','-Werror','-O1','-pthread','-no-pie',
                    '-o','checks','checks.c'],cwd=out,check=True)
    return subprocess.check_output([out/'checks'],cwd=out,text=True,timeout=15).strip()

def abi(p):
    shared=subprocess.check_output(['readelf','-dW',p],text=True)
    headers=subprocess.check_output(['readelf','-lW',p],text=True)
    symbols=subprocess.check_output(['readelf','--dyn-syms','-W',p],text=True)
    exported=sorted(l.split()[7] for l in symbols.splitlines() if len(l.split())>=8 and
                    l.split()[4] in ('WEAK','GLOBAL') and l.split()[6]!='UND')
    check('HMI' in exported and 'GNU_RELRO' in headers and ' RWE ' not in headers,'HAL ELF protections')
    check('TEXTREL' not in shared and 'BIND_NOW' in shared,'ELF relocation')
    check(p.read_bytes()[:5]==b'\x7fELF\x01' and p.read_bytes()[18:20]==b'\x28\x00','ARMv7 ELF')
    return dict(needed=re.findall(r'Shared library: \[([^]]+)\]',shared),
                soname=re.findall(r'Library soname: \[([^]]+)\]',shared),
                exported=exported)

def check_mounts(before,base):
    fs=fix.firmware(before,base)
    cases=[
        before, fs+fs.splitlines(True)[-1],fs.replace(b'ro,shortname',b'rw,shortname',1),
        fs.replace(b'/firmware-modem',b'/firmware'), fs.replace(b'by-name/modem',b'by-name/efs'),
        fs.replace(b'by-name/apnhlos',b'by-name/persist'),fs.replace(b'loop5',b'mmcblk0p25'),
        fs.replace(b'loop6',b'mmcblk0p27'), fs.replace(b'loop7',b'loop6'),
        fs.replace(b'ro,barrier=1',b'rw,barrier=1'),fs.replace(b'noload',b'discard'),
        fs.replace(b'3370',b'0000'),fs.replace(b' wait\n',b' wait,check\n'),
        fs+b'/dev/block/mmcblk0p1 /efs ext4 rw wait\n']
    for i,item in enumerate(cases):
        try:
            fix.validate_mounts(item)
        except ValueError:
            continue
        raise ValueError('unexpectedly accepted negative case '+str(i))
    return fs,len(cases)

def run(src,kit,where,dest):
    check(os.getuid()!=0 and not dest.exists(),'ordinary user and new result directory')
    dest.mkdir()
    with tempfile.TemporaryDirectory(dir=where,prefix='cpu-audio-') as td:
        scratch=Path(td)
        results=[]
        for label in ['control','corrected','repeat']:
            build=scratch/label
            rules=stage(src,kit,build,fix.KIT)
            if label!='control':
                delta=fix.adjust(build)
                if label=='corrected':
                    (dest/'audio-hal.patch').write_text(delta)
                    print(fixture(build,scratch),flush=True)
                else:
                    check((dest/'audio-hal.patch').read_text()==delta,'source patch')
            lib=compile_hal(build,rules)
            data=abi(lib)
            if label=='control':
                check(sha(lib)==DIAGNOSED,'baseline SHA')
                ref=data
            else:
                check(ref==data and sha(lib)!=DIAGNOSED,'HAL interface differs')
                check('DT_NEEDED' not in data['exported'],'exports')
                if label=='corrected':
                    shutil.copyfile(lib,dest/SONAME)
                else:
                    check(sha(dest/SONAME)==sha(lib),'reproducible HAL')
            entry=dict(profile=label,sha256=sha(lib),bytes=lib.stat().st_size)
            print(entry,flush=True)
            results.append(entry)
        out=dict(libraries=results,dependencies=data['needed'],exports=len(data['exported']),
                 export_fingerprint=digest(json.dumps(data['exported']).encode()),
                 soname=data['soname'],mocked_mixer_cases=12,missing_ready_cycles=1000,
                 observed_android_sound=False,release=False)
        (dest/'audio.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    check(not scratch.exists(),'scratch residue')

if __name__=='__main__':
    run(*[Path(n).resolve() for n in sys.argv[1:]])
