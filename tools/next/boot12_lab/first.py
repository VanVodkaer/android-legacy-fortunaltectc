"""Replay CTC 12L first-stage init link under a new directory. No Android tree modifications."""
import os,sys,shlex,subprocess as sp,difflib,re,shutil,json
from pathlib import Path
from disks import check,sha,env,W,D,demo
sd=env("SD")
src=sd/'system/core/init'
here=Path(__file__).resolve().parent
hash_init='634c9e739563ffb9778b5b9efbe499797565084160a10dff8ff9d7d7ce650640'
def run(dest,*cmd,more=None):
    cfg=os.environ.copy()
    if more:cfg.update(more)
    with (dest/'compile.log').open('a') as log:
        print(shlex.join([str(c) for c in cmd]),file=log,flush=True)
        sp.run(cmd,cwd=sd,stdout=log,stderr=sp.STDOUT,env=cfg,check=True)
def edit(s,b,a):
    check(s.count(b)==1,b[:42])
    return s.replace(b,a)
def build(n,mode):
    profile=mode
    if profile in ('media_vm','media_board'):
        mode='clean_vm' if profile=='media_vm' else 'clean_board'
    base_profile=mode
    if mode in ('limited','managed','fixed_vm','board_preview','fixed_board','clean_vm','clean_board'):mode='partition'
    check(re.fullmatch(r'\d{2}',n) and mode in ('relink','recompile','guest','labeled','recovery','dtlab','partition'),'build mode')
    target=W/('init'+n)
    target.mkdir()
    recipe=W/'recipe.txt'
    check(sha(recipe)=='55ceb36c5e6a044a875680592933ea5019be3b0556bd5d65044df71fbe8584a0','12L recipe')
    cc,ld,strip=[shlex.split(shlex.split(s)[2]) for s in recipe.read_text().splitlines()]
    check(cc[0]=='PWD=/proc/self/cwd' and cc[1]==ld[0] and cc[-6:-4]==['-MD','-MF'] and
          cc[-3]=='-o' and ld[5]=='-o' and '-static' in ld and strip[5::2][:3]==['-i','-o','-d'],'command format')
    main=sd/cc[-1]
    check(main==src/'first_stage_mount.cpp' and sha(main)=='4eef3e554bab62bcc76ca5b3f65f99926d2259dd0313f143696e55c44878817b','first stage')
    if mode!='relink':
        original=main.read_text()
        fn=main
        if mode!='recompile':
            data=edit(original,'namespace android {','#include "trial.h"\n\nnamespace android {')
            data=edit(data,'    if (!InitRequiredDevices(std::move(devices))) {',
                '''    devices.insert({"loop5","loop6","loop7","vda"});
    if (!InitRequiredDevices(std::move(devices))) {''')
            data=edit(data,'    UseDsuIfPresent();','''    UseDsuIfPresent();
    if (!ctc_trial::prepare(fstab_)) {
        LOG(ERROR) << "CTC_TRIAL stop preflight";
        return false;
    }''')
            if mode in ('recovery','dtlab','partition'):
                data=edit(data,'#include "trial.h"','#include "reboot_utils.h"\n#include "trial.h"')
                data=edit(data,'bool DoFirstStageMount(bool create_devices) {',
                    '''bool DoFirstStageMount(bool create_devices) {
    SetFatalRebootTarget(std::string("recovery"));
    LOG(INFO) << "CTC_TRIAL early failure target recovery";''')
            if mode=='partition':
                if base_profile in ('fixed_vm','fixed_board','clean_vm','clean_board'):
                    # This fixed GPT has neither super nor virtual A/B. A dynamic table
                    # is a different product, so stop without mapping it or any snapshots.
                    begin=data.index('bool FirstStageMount::CreateLogicalPartitions() {')
                    end=data.index('bool FirstStageMount::CreateSnapshotPartitions(',begin)
                    old=data[begin:end]
                    check('if (!IsDmLinearEnabled())' in old and 'SnapshotManager::' in old and
                          old.rstrip().endswith('super_path_);\n}'),'logical path')
                    data=edit(data,old,'''bool FirstStageMount::CreateLogicalPartitions() {
    if (!IsDmLinearEnabled()) return true;
    LOG(ERROR) << "CTC_TRIAL refuse unexpected logical partition";
    return false;
}

''')
                data=edit(data,'    devices.insert({"loop5","loop6","loop7","vda"});','    ctc_disk::needed(devices);')
                data=edit(data,'    if (!InitRequiredDevices(std::move(devices))) {',
                    '''    if (!InitRequiredDevices(std::move(devices))) {
        LOG(ERROR)<<"CTC_TRIAL refuse partition-nodes errno="<<errno;''')
            if mode in ('labeled','recovery','dtlab','partition'):
                data=edit(data,'    if (!MountPartitions()) return false;','''    if (!MountPartitions()) return false;
    if (!ctc_trial::retire()) return false;''')
            (target/'init.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),data.splitlines(True),
                'a/system/core/init/first_stage_mount.cpp','b/system/core/init/first_stage_mount.cpp')))
            fn=target/main.name
            fn.write_text(data)
            if mode in ('dtlab','partition'):
                trial=(here/'trial.h').read_text()
                trial=edit(trial,'    if(fs.size()!=3)return stop("fstab-size");',
                    '''    if(fs.size()!=3)return stop("fstab-size");
    if(fs[0].mount_point!="/cache" || fs[2].mount_point!="/system")
        return stop("dt-order");
    std::swap(fs[0],fs[2]);
    LOG(INFO)<<"CTC_TRIAL DT cache,data,system";''')
                trial=edit(trial,'e.blk_device!=(i?slots[i].loop:outer)','e.blk_device!=slots[i].loop')
                trial=edit(trial,'    fs[0].blk_device=slots[0].loop;','    // All mount targets already come from the DT.')
                if mode=='partition':
                    from partition_vm import header
                    (target/'layout.inc').write_text(header())
                    shutil.copyfile(here/'guard.h',target/'guard.h')
                    trial=edit(trial,'#include "expected.h"','#include "expected.h"\n#include "guard.h"')
                    trial=edit(trial,'outer[]="/dev/block/vda"','outer[]="/dev/block/vda27"')
                    trial=edit(trial,'size!=4294967296ULL','size!=5823774720ULL')
                    trial=edit(trial,'    unique_fd device(open(outer,','    if(!ctc_disk::verify())return stop("geometry");\n    unique_fd device(open(outer,')
                if base_profile in ('board_preview','fixed_board','clean_board'):
                    from board_profile import board_variant
                    trial=board_variant(trial,target,here,edit)
                if profile in ('media_vm','media_board'):
                    # Shared storage parent, outside every Android user directory.
                    # The one test child and all its files remain private to root.
                    trial=edit(trial,'"/dev/ctc12-host/nativetest"','"/dev/ctc12-host/media"')
                    trial=edit(trial,'parent.st_uid||','parent.st_uid!=1023||')
                    trial=edit(trial,'parent.st_gid||(parent.st_mode&07777)!=0700',
                                     'parent.st_gid!=1023||(parent.st_mode&07777)!=0770')
                    check('ds.st_uid||ds.st_gid||' in trial and '(ds.st_mode&07777)!=0700' in trial
                          and 's.st_uid==0 && s.st_gid==0 && (s.st_mode&07777)==0600' in trial,'private children')
                (target/'trial.h').write_text(trial)
            else:
                shutil.copyfile(here/'trial.h',target/'trial.h')
            plan=D/('layout02' if mode in ('labeled','recovery','dtlab','partition') else 'layout01')
            if profile=='limited':
                plan=D/'layout03'
                check('a008609b322fd5f1d9b0ee5da6afae3a2edf000873f95c00c087fc93836cdc12' in (plan/'expected.h').read_text(),'480s layout')
            if profile in ('managed','fixed_vm'):
                plan=D/'layout04'
                check('f3ec4f987b4353748ca571bf23175bf4b52c23e5b0f29500eabc05fae68390d9' in (plan/'expected.h').read_text(),'managed layout')
            if profile=='board_preview':
                plan=D/'board-preview02'
                check('2a4c8a4ae94d8cf3adca028d3ecbe9eed937abc053d30db5520be926d51416ab' in (plan/'expected.h').read_text(),'board plan')
            if profile=='fixed_board':
                plan=D/'board-preview03'
                check('fea6fe968bfb7dcc7386d5240457b96358e315a43933362856f8d92890140064' in (plan/'expected.h').read_text(),'guarded board plan')
            if base_profile=='clean_vm':
                plan=D/'layout05'
                check('77691be8de69219eb1b777f3312dec611e96de1548ad01718d3f3c1f38b86949' in (plan/'expected.h').read_text(),'graceful plan')
            if base_profile=='clean_board':
                plan=D/'board-preview04'
                check('6afb25868eafe5f9934d15008a52bbdaccc1b3895673b845268c72ad42a8e037' in (plan/'expected.h').read_text(),'graceful board plan')
            shutil.copyfile(plan/'expected.h',target/'expected.h')
        out=target/'first_stage_mount.o'
        include=[] if fn==main else ['-iquote','system/core/init']
        run(target,cc[1],*cc[2:-6],*include,'-MD','-MF',target/'stage.d','-o',out,fn.relative_to(sd) if fn==main else fn,more={'PWD':'/proc/self/cwd'})
        ld[ld.index(cc[-2])]=out
    linked=target/'linked'
    ld[6]=linked
    run(target,*ld)
    strip[6]=linked
    strip[8]=target/'init'
    strip[10]=target/'init.strip.d'
    run(target,*strip[4:],more=dict(s.split('=',1) for s in strip[:4]))
    init=target/'init'
    check(init.read_bytes()[:5]==b'\x7fELF\x01' and init.stat().st_size<4*1024**2,'ELF32')
    txt=sp.check_output(['readelf','-lW',init],text=True)
    check('INTERP' not in txt and 'GNU_STACK' in txt and 'GNU_RELRO' in txt and ' RWE ' not in txt,'link mode')
    rec=dict(mode=mode,sha256=sha(init),size=init.stat().st_size,linked=sha(linked),original=sha(env('P12')/'ramdisk/init'))
    if profile!=mode:rec['profile']=profile
    print(rec['mode'],rec['sha256'],rec['size'])
    (target/'build.json').write_text(json.dumps(rec,indent=2)+'\n')
    check(rec['original']==hash_init,'original init hash')
    if mode in ('relink','recompile'):check(rec['sha256']==hash_init,'baseline changed')
if __name__=='__main__':build(*sys.argv[1:])
