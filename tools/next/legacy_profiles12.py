"""Keep the shipped 3.10.28 control hierarchy and 12L task profiles in sync.
The standard 12L configurations remain the default for all other boards.
"""
from legacy_process12 import old
from ctc_source import lab,root,save,export
from pathlib import Path
import json,sys,re,hashlib
service='system/core/init/service_utils.cpp'
profiles='system/core/libprocessgroup/profiles/'
rc='system/core/rootdir/'
board='device/samsung/fortunaltectc/BoardConfig.mk'
staged=lab/'compat32'
# Child limits in us. A limit is not a CPU reservation. Preserve the original
# kernel's 950000/1000000 global cap and the ordinary scheduling time slice.
rt_budget={'foreground':250000,'top-app':180000,'system':110000,'system-background':80000,
           'background':20000,'rt':100000,'camera-daemon':60000}
def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def make_profiles():
    source=old(profiles+'task_profiles.json')
    assert digest(source)=='26e67594d42ebd4bcd38cf48c7aaa3d11e49b21cced823028cc9cde98f9c5b94'
    data=json.loads(source)
    mapping={'restricted':'background'}
    actions=[]
    for p in data['Profiles']:
        name=p['Name']
        if name.startswith('Vr'):continue
        if len(p['Actions'])!=1:continue
        action=p['Actions'][0]
        args=action['Params']
        if action['Name']=='JoinCgroup' and args['Controller'] in ('cpu','cpuset'):
            args['Controller']='cpu'
            args['Path']=mapping.get(args['Path'],args['Path'])
            if name in ['SFMainPolicy','SFRenderEnginePolicy']:args['Path']='foreground'
        elif action['Name']!='SetTimerSlack':continue
        actions.append(p)
    sets={p['Name']:p['Actions'] for p in actions}
    aliases=[]
    for item in data['AggregateProfiles']:
        names=[]
        for p in item['Profiles']:
            if p in sets:
                if not any(sets[n]==sets[p] for n in names):names.append(p)
            else:assert p.endswith('IoPriority'),p
        assert names
        aliases.append(dict(Name=item['Name'],Profiles=names))
    # Unsupported freezer, memory, UClamp and blkio operations are absent,
    # not successful empty profiles. Do not fabricate cgroup paths.
    for name in ('ProcessCapacityHigh','HighPerformance','MaxPerformance','ServiceCapacityLow',
                 'CameraServiceCapacity','ServiceCapacityRestricted','RealtimePerformance'):
        assert name in sets,name
    return json.dumps(dict(Attributes=[],Profiles=actions,AggregateProfiles=aliases),indent=2)+'\n'
def make_init():
    source=old(rc+'init.rc')
    assert digest(source)=='0067ebdf12497f330406d0a014414901eb6ae49d19be06e3bc211dc906d7e899'
    blocked=r'/dev/(?:cpuset|blkio|stune|memcg)(?:\s|/|$)|cpu\.uclamp\.'
    kept=[];count=0
    for idx,s in enumerate(source.splitlines(),1):
        if any(a<=idx<=b for a,b in ((32,38),(130,159),(217,218),(228,264),(362,432))):
            if s.lstrip().startswith('#') or not s.strip():continue
            assert re.search(blocked,s) and s.split()[0] in ('chown','chmod','write','mkdir','copy'),(idx,s)
            count+=1;continue
        assert not re.search(blocked,s),(idx,s)
        kept.append(s)
    assert count==119,count
    output='\n'.join(kept)+'\n'
    output=output.replace('# cpuctl hierarchy for devices using utilclamp',
                          '# G5309W: v1 CPU scheduling. No UClamp, cpuset, memcg or blkio.')
    anchor='    restorecon_recursive /mnt\n'
    assert output.count(anchor)==1 and sum(rt_budget.values())==800000
    limits='    # 3.10 RT_GROUP_SCHED creates child groups with a zero RT ceiling.\n'
    limits+='    # Child limits total 800000 us within the 950000 us global ceiling.\n'
    for n,v in rt_budget.items():
        assert '    mkdir /dev/cpuctl/'+n+'\n' in output.split(anchor)[0]
        limits+='    write /dev/cpuctl/'+n+'/cpu.rt_runtime_us '+str(v)+'\n'
    output=output.replace(anchor,limits+'\n'+anchor)
    return re.sub(r'\n\n\n+',r'\n\n',output)
def init_helper():
    base=old(service)
    anchor='''    } else {
        LOG(ERROR) << "cpuset cgroup controller is not mounted!";
    }
    std::string pid_str'''
    assert base.count(anchor)==1
    new='''    } else if (GetProperty("ro.ctc.board", "") == "G5309W-A12L-AOI1" &&
               GetProperty("ro.product.device", "") == "fortunaltectc") {
        // The Samsung kernel has CPU shares on four identical A53 cores.
        // Translate only the two existing legacy service classes. Leave
        // arbitrary writepid paths alone, and fail on a missing hierarchy.
        std::string cpu, acct;
        if (!CgroupGetControllerPath("cpu", &cpu) || cpu != "/dev/cpuctl" ||
            !CgroupGetControllerPath("cpuacct", &acct) || acct != "/acct") {
            return Error() << "Expected 3.10 scheduler and accounting groups";
        }
        for (auto& file : *files) {
            if (file == "/dev/cpuset/foreground/tasks") {
                file = cpu + "/foreground/tasks";
            } else if (file == "/dev/cpuset/system-background/tasks") {
                file = cpu + "/system-background/tasks";
            }
        }
'''+anchor
    return base.replace(anchor,new)
def select(base,name,suffix,replacement):
    anchor='prebuilt_etc {\n    name: "'+name+'",\n    src: "'+name+'",'
    assert base.count(anchor)==1
    template='''soong_config_module_type {
    name: "ctc_xxx_etc",
    module_type: "prebuilt_etc",
    config_namespace: "ctc_g5309w",
    bool_variables: ["v1_profiles"],
    properties: ["src"],
}

ctc_xxx_etc {
    name: "NNN",
    soong_config_variables: {
        v1_profiles: {
            src: "RRR",
            conditions_default: { src: "NNN" },
        },
    },'''
    return base.replace(anchor,template.replace('xxx',suffix).replace('NNN',name).replace('RRR',replacement))
def stage():
    p=make_profiles();r=make_init()
    for cfg in ['sid32/board-fixed/config','arm32/config.virt']:
        content=(lab/cfg).read_text()
        for sym in ['RT_GROUP_SCHED','CGROUP_CPUACCT','FAIR_GROUP_SCHED','ANDROID_LOW_MEMORY_KILLER']:
            assert '\nCONFIG_'+sym+'=y\n' in content,sym
        for sym in ['CPUSETS','MEMCG','BLK_CGROUP','CFS_BANDWIDTH']:
            assert '\nCONFIG_'+sym+'=y\n' not in content,sym
    for item in json.loads(p)['Profiles']:
        for a in item['Actions']:
            if a['Name']=='JoinCgroup':
                sub=a['Params']['Path']
                assert not sub or '\n    mkdir /dev/cpuctl/'+sub+'\n' in r,sub
    b=(root/board).read_text().split('\n# Select the 3.10.28 profiles')[0]
    assert 'ctc_g5309w' not in b and 'TARGET_KERNEL_VARIANT_CONFIG' in b and len(b)>2100
    b+='''
# Select the 3.10.28 profiles only on fortunaltectc.
SOONG_CONFIG_NAMESPACES += ctc_g5309w
SOONG_CONFIG_ctc_g5309w += v1_profiles
SOONG_CONFIG_ctc_g5309w_v1_profiles := true
'''
    files={service:init_helper(),board:b,
        rc+'init.ctc.rc':r,profiles+'task_profiles.ctc.json':p,
        rc+'Android.bp':select(old(rc+'Android.bp'),'init.rc','root','init.ctc.rc'),
        profiles+'Android.bp':select(old(profiles+'Android.bp'),'task_profiles.json','profiles','task_profiles.ctc.json')}
    for n,s in files.items():
        path=(staged/('source' if n==service else 'profiles'))/n
        path.parent.mkdir(exist_ok=True,parents=True)
        if not path.exists() or path.read_text()!=s:path.write_text(s)
    return files
if __name__=='__main__':
    files=stage()
    if '--apply' in sys.argv:
        for n,s in files.items():
            dest=root/n
            assert not dest.exists() or dest.read_text()==s or (n==board and s.startswith(dest.read_text())) or (n!=board and dest.read_text()==old(n)),n
            save(n,s)
        export()
    print('Samsung v1 scheduling profiles:',len(json.loads(files[profiles+'task_profiles.ctc.json'])['Profiles']),'device entries')

