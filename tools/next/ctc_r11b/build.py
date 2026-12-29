# SPDX-License-Identifier: BSD-3-Clause
"""Incremental offline build on the verified R11a source export. No USB."""
from pathlib import Path
import argparse, json, os, shutil, struct, sys, tempfile
here = Path(__file__).resolve().parent

def build(base, tree):
    sys.path.insert(0,str(base/'Source'))
    import rebuild as old
    from rebuild import digest, require, run, prepare
    rec=json.loads((base/'build.json').read_bytes())['stage']
    require(rec['image_sha256']==old.STAGE_SHA,'R11a baseline')
    require(os.getuid()!=0 and sys.version_info>=(3,12),'unprivileged user with Python 3.12+')
    os.environ.update(BUILD_NUM='ctc11',SOURCE_DATE_EPOCH='1710000000',LC_ALL='C',TZ='UTC')
    for key in ('LD','CC','OBJCOPY','OBJDUMP','AR','AS','NM','MAKEFLAGS'):
        os.environ.pop(key,None)
    require(run(tree.parent,'arm-none-eabi-gcc','-dumpfullversion').strip()=='13.2.1','compiler')
    d=old.source(tree)
    shutil.copyfile(old.HERE/(old.PROFILE+'.dts'),d/'lk2nd/device/dts/msm8916'/(old.PROFILE+'.dts'))
    prepare.install(d)
    for name,h in rec['source_sha256'].items():
        require(digest((d/name).read_bytes())==h,'source mismatch '+name)
    hp=d/'app/aboot/ctc_r11.h'
    header=hp.read_text().split('/* The Qualcomm boot ABI')
    require(len(header)==2,'R11a control location')
    control=(here/'controls.h').read_text()
    hp.write_text(header[0]+control)
    dt=d/'platform/msm_shared/dev_tree.c'
    dt.write_text(prepare.once(dt.read_text(),'"ctc,stage-r11"','"ctc,stage-r11b"'))
    flags=['TOOLCHAIN_PREFIX=arm-none-eabi-', 'TARGET_BUILD_VARIANT=user',
           'LK2ND_VERSION=23.1-ctc-r11-lab','LK2ND_ADTBS=', 'LK2ND_QCDTBS='+old.PROFILE+'.dtb',
           'MKBOOTIMG_ARGS=--ramdisk_offset=0x02000000 --tags_offset=0x01e00000', *prepare.FLAGS]
    require(flags==rec['flags'],'R11a flag mismatch')
    run(d,'make','-j5',*flags,'lk2nd-msm8916')
    b=d/'build-lk2nd-msm8916'
    img,lk,q=[(b/name).read_bytes() for name in ['lk2nd.img','lk.bin','qcdt.img']]
    require(img[2048:2048+len(lk)]==lk and img[-4112:-16]==q,'contents')
    require(img[:8]==b'ANDROID!' and img[-16:]==b'SEANDROIDENFORCE','container')
    require(struct.unpack_from('<10I',img,8)==(len(lk),0x80008000,1,0x82000000,0,
                0x80f00000,0x81e00000,2048,4096,0),'addresses')
    require(digest(q)==old.QCDT_SHA and len(img)==rec['image_bytes'],'board tree or trial size')
    syms={}
    for line in run(b,'arm-none-eabi-nm','lk').splitlines():
        row=line.split()
        if len(row)==3:syms[row[-1]]=row[0]
    needed=[n for n in old.NEEDED if n!='is_scm_call_available']
    require(all(n in syms for n in needed) and not set(old.ABSENT).intersection(syms),'linked functions')
    require(syms['__fastboot_init_start']==syms['__fastboot_init_end'],'USB command table')
    require(not any(n.startswith(('fastboot_','cmd_oem_','mmc_write')) for n in syms),'stray commands')
    cfg=(b/'config.h').read_text().splitlines()
    require('#define PANIC_REBOOT_MODE NO_REBOOT' in cfg and '#define DISPLAY_SPLASH_SCREEN 0' in cfg,
            'halt and display configuration')
    for text in (b'ctc,stage-r11b\x00', b'r11b.legacy.INMNSNAN\x00', b'r11b.unexpected-abi\x00'):
        require(lk.count(text)==1,'unique provenance marker')
    require(b'r11a.legacy.' not in lk and b'ctc,stage-r11\x00' not in lk,'stale marker')
    return dict(baseline=old.STAGE_SHA, source=old.SNAPSHOT, flags=flags,
        image_bytes=len(img),image_sha256=digest(img),lk_bytes=len(lk),lk_sha256=digest(lk),
        qcdt_sha256=digest(q),present=needed,absent=old.ABSENT,fastboot_table_bytes=0,
        panic_reboot=False,control_sha256=digest(control.encode()),
        source_sha256={n:digest((d/n).read_bytes()) for n in rec['source_sha256']})

def main():
    p=argparse.ArgumentParser()
    p.add_argument('r11a', type=Path)
    with tempfile.TemporaryDirectory(prefix='r11b-') as td:
        rec=build(p.parse_args().r11a.resolve(strict=True),Path(td)/'source')
        if (here/'build.json').exists():
            if json.loads((here/'build.json').read_bytes())!=rec:
                raise ValueError('reproduction mismatch')
        print(json.dumps(rec,indent=2))
if __name__=='__main__':main()
