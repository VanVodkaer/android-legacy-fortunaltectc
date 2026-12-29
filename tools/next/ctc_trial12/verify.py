# SPDX-License-Identifier: Apache-2.0
"""Offline package and result checks. Requires Python 3.11+. No device access."""
import hashlib, json, lzma, pathlib, struct, zipfile
top=pathlib.Path(__file__).resolve().parent
def need(v,m):
    if not v:raise ValueError(m)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def record(label):return json.loads((top/'Verification'/(label+'.json')).read_bytes())
def measurements():
    t=record('trial')
    d=t['diagnostics']
    need(not any(t[k] for k in ('physical_screen_confirmed','production_package_phone_test','isolated_adb')),'scope')
    need(t['marker']=='used' and t['boot_request_clear'] and t['removed']['trial_files_absent'],'trial end')
    need(t['boot_slot_before']==t['boot_slot_after']=='fabe14a51a5015a38bf718f9900e5aedfcf85b727449de829c82b1d8ba257106','HW1 recovery')
    need(t['recovery_unchanged']=='9639e32a71cd5aeed3fcfb20ad868ac69651b0caac120b1d28daeffcb591fb5b','FB1 recovery')
    need(d['framework_boot_record'] and 'factory_reset_boot_complete' in d['bootstat'] and d['dropbox']['SYSTEM_BOOT']==1,'Android record')
    need(d['e2fsck_readonly']==0 and d['temporary_journal_replay'] and d['media_acl']['/media/0/Android/obb']['default'],'media')
    need(d['settings']['screen_off_timeout']==30000 and int(t['previous_12L_millis'])==30 and d['settings']['screen_brightness']==102,'display settings')
    need(d['anr_count']==1 and d['platform_counts']['nits_mapping']==6,'known limitations')
    prior=record('restored-hw1')
    for k,c in [('binder',39),('hal',21),('profile',15)]:
        need(len(prior[k])==c and all(v is True for v in prior[k].values()),k)
    panel=record('panel')
    a=panel['sampled_hw1']
    need(a['os']==11 and a['panel']=='INH_534490' and a['physical']=='540x960','panel hardware')
    need([(a[n]['state'],a[n]['backlight']) for n in ('before','awake','after')]==[('OFF',0),('ON',102),('OFF',0)],'HW1 only')
    c=panel['curve_c3']
    v=bytes(c['table'])
    need(not c['physical_display_test_on_C3'] and len(v)==256 and bytes(sorted(v))==v and v[0]==0 and v[102]==83 and v[255]==255,'curve')
    need(digest(v)==panel['checked_on_hw1']['table_sha256']==c['table_sha256']=='fefad0ce8ea7519f672b1542dd6e42376c130689dec8e775e8ec71b5473f6b69','ARM calculation')
    return c
def memory_checks(fs):
    m=fs['memory']
    need(fs['channel']=='12L-C4.3' and m['bytes']==536870912 and m['early'] and not m['flash_backing'],'zRAM mode')
    need(m['swap_device']=='/dev/block/zram0' and m['priority']==32758 and m['max_comp_streams']==-1,'swap driver')
    need(m['page_cluster']==0 and m['swappiness']==100,'declared VM parameters')
    need(m['rc']=='9c4285f0e5631c09c77b3c385b0e78f34ee7ffbf4dde816faf4b15ce6054de75' and m['fstab']=='e0628754946883c7cc8e0cee654ad3a6c0f88a1c731c4e67a1894d140d2c58e4','declared actions')
    home=top/'Verification/Guest'
    profiles={'base':('2fd166becd46709c7e7f8d74dc7a4d9b2c4a384eee16b6d8ad4d11f8462f35e0',0,2,0,0),
        'unsupported':('bcb18d5a8cb17ebb052ba0bde68852c9847ada177fb5a86fa4c1b6811e547755',0,0,1,0),
        'fixed':('dc9f1d85a2f3493e1f07073ebfdaf24f925a19f35615156937e9e04cec337830',524284,0,0,1)}
    if (home/'fixed-rng').is_dir():profiles['fixed-rng']=profiles['fixed']
    for label,expected in profiles.items():
        d=home/label
        r=json.loads((d/'review.json').read_bytes())
        q=json.loads((d/'checked.json').read_bytes())
        need(tuple(r[k] for k in ('guest_sha256','swap_kib','ram_property_rejected','old_node_error','normal_swap'))==expected,label)
        need(q['system']==r['guest_sha256'] and q['serial_sha256']==r['serial_sha256'] and q['display_size']==r['display_size']==[540,960],label)
        need(q['properties']['sys.boot_completed']=='1' and q['properties']['ro.build.version.sdk']=='32' and q['properties']['selinux']==r['selinux']=='Enforcing','guest platform')
        need(r['display_focus'] and not r['setup_complete'] and not r['provisioned'] and r['initial_brightness']==102 and r['idle_timeout']==30000,'fresh settings')
        need(q['fcitx']['pinyin'] and q['fcitx']['preinstalled'] and q['fcitx']['application_bits']==32 and r['verified_pinyin'],'IME')
        need(q['ui_cycle']['density']==[240,252,240] and q['ui_cycle']['clock_visibility_restored'] and q['applications']['org.ctclab.test32']['pointer_bits']==32,'app')
        need(sha(d/'c3-first.txt')==r['first_report_sha256'] and r['guest_ram_mib']==896 and r['verified_app32'],'observed settings')
        for n in ['display.txt','ime.txt','app32.txt','ui-cycle.txt','route.txt','c3-first.txt']:
            need(sha(d/n)==q[n],n)
        if label.startswith('fixed'):
            need(r['priority_logged']==m['priority'] and 0<=r['final_free_kib']<r['final_swap_kib']==524284,'active compression')
            need(not r['sysctl_readback'] and r['init_configuration']==dict(page_cluster=0,swappiness=100,zram_bytes=536870912),'config and observation')
            facts=json.loads((d/'fit.json').read_bytes())
            need(facts['board_system']==fs['system'] and len(facts['pairs'])==24,'24 comparison records')
            h='/system/system_ext/priv-app/TrebuchetQuickStepGo/TrebuchetQuickStepGo.apk'
            delta={h,'/system/bin/init','/system/bin/vold','/system/framework/framework.jar','/system/system_ext/priv-app/SystemUI/SystemUI.apk'}
            need({n for n,p in facts['pairs'].items() if not p['same']}==delta,'explicit historical differences')
            for path,row in facts['pairs'].items():
                if path==h:need((row['board'],row['vm'])==('7095f17de3a060f899617009ceb49ab4f3c67321c0f018e1d978c2f3f11a2702','7a6ebf5dd920bee907db436ac1e7d47a1f6b26c8c5f9816d8f06d81ecbf07052'),'known Go change')
                elif path=='/system/bin/init':need(row['board']==record('driver42')['edits'][0]['new'] and row['vm']==record('driver42')['edits'][0]['old'],'legacy thermal socket descriptors')
                elif path=='/system/bin/vold':need(row['board']==record('driver41')['edits'][0]['new'] and row['vm']==record('driver41')['edits'][0]['old'],'storage service')
                elif path in delta:need(row['board']==next(e['new'] for e in record('driver39')['edits'] if e['file']==path) and row['board']!=row['vm'],path)
                else:need(row['same'] and row['board']==row['vm'] and len(row['board'])==64,path)
            for path,key in [('/system/etc/ctc.zram.fstab','fstab'),('/system/etc/init/ctc-zram.rc','rc'),('/system/vendor/odm/etc/build.prop','property_file')]:
                need(facts['pairs'][path]['board']==m[key],path)
            for name in ('display','keyboard','chinese','weichi','maximum','app32'):
                p=d/(name+'.png')
                need(sha(p)==q[p.name] and struct.unpack('>II',p.read_bytes()[16:24])==(540,960),name)
            need(q['maximum.png']!=q['weichi.png'] and q['keyboard.png']!=q['chinese.png'],'different screens')
    e=home/'timing04'
    obs=json.loads((e/'failure.json').read_bytes())
    need(obs['status']=='failed' and obs['check']=='static UI' and sha(e/'weichi.png')==obs['identical_frame'],'earlier missed frame documented')
    print('PASS historical C3.1 low-RAM reports, 19 matching files, 5 documented differences. No new guest run.')

def board_steps(fs):
    first=record('usb')
    parent=first['system']
    index=14
    for name,rev,count,result in [
        ('driver','3.6',4,'ced5500b3f6f385eee633cf4d9ca9e331b82cac4e62a86ce6d23165a741eecca'),
        ('radio','3.7',2,'0006c18ad42cadf448269dd15a797488f6218e3002bff7172ebd4f15b487e48f'),
        ('driver38','3.8',6,'ed92b3426bea4ae08a7c1e7e737fe966a0520edd9990fd83ea2f9a7343ec2d12'),
        ('driver39','3.9',23,'84415bd75c2a2007634019f891e3fff0eae2f722000b38cb14fbbf7a6c88238c'),
        ('driver40','4.0',4,'ef535dfb917d7005d53d42ed9d1a11d1fe72dc2557c08c2bba93ef3eb55c918c'),
        ('driver41','4.1',2,'5790377196d63106765e3750e2aec1bdb34a91d5d2d810b93a246d6a3d0ed849'),
        ('driver42','4.2',2,'fddfe5608774079806f68cf36578cf8ac1258f0d03fb08343b03d03d5c457468'),
        ('driver43','4.3',174,'ce2124fa6615512506538f31e9bb8121ced950290e0bb024abd295c0cc25eb96')]:
        x=record(name)
        need(x['channel']=='12L-C'+rev and x['parent']==parent and x['system']==result,'lineage '+name)
        need(x['edits']==fs['edits'][index:index+count] and len(x['edits'])==count,'changes '+name)
        parent=result
        index+=count
    need(parent==fs['system'] and index==len(fs['edits']),'full sequence')
    need(record('driver38')['loader_label']=='u:object_r:qti_init_shell_exec:s0','bluetooth loader type')
    need(len(record('radio')['radio']['aliases'])==8,'Rev11 device names')
    meta=record('driver39')
    need(len(meta['boot_compatibility'])==27,'ART inputs')
    manifest=top/'Source/hal1-19.1-binaries.json'
    need(sha(manifest)==meta['binary_manifest']=='940ea8e86e953f42930cc476456feb8814e0e751452b4a9695fc1714d07be167','native manifest')
    config=json.loads((top/'Source/hal1-19.1.json').read_bytes())
    need(sha(top/'Source/hal1-19.1.patch')==config['patch_sha256']=='c2301072282937d96c1da4fe7133ffca2dfaba3d2cd231f08239b24303282a42' and len(config['files'])==64,'HAL port')
    catalog=json.loads(manifest.read_bytes())
    need(len(catalog)==31,'framework, hardware and ART')
    changes={item['file']:item for item in meta['edits']}
    need(sum(1 for f in catalog if '/system/'+f in changes)==19,'changed artifacts')
    for name,checksum in catalog.items():
        path='/system/'+name
        if path in changes:need(changes[path]['new']==checksum,path)
    need(changes['/system/system_ext/priv-app/SystemUI/SystemUI.apk']['new']=='2e87378a50f4308c54ea93ed3034002f18e10c2697689827575702b10b316555','notification bar')
    need(changes['/system/vendor/etc/media_codecs_c2.xml']['new']==sha(top/'Verification/media_codecs_c2.xml'),'Opus catalog')
    elf=record('elf39')
    need(elf['count']==1366 and not elf['affected'] and not elf['unresolved'],'native references')
    end=record('driver40')
    need(end['labels']['exact']==['/data/misc/camera','/data/misc/camera/cam_socket2','/data/misc/camera/cam_socket3'] and end['labels']['label']=='u:object_r:vendor_camera_data_file:s0' and end['labels']['unchanged']==15,'Rev11 cameras')
    need(end['policy']=='bab0c21333346ba8fbf07c4514dfa5535894dc3eec7ddab4fbc7af258b67ea8a' and end['free_bytes']==fs['free_bytes'],'existing policy')
    d=record('delta40')
    need(d['original']==meta['system'] and d['target']==end['system'] and d['archive']=='00c841192f3429ae5c5f3677f3662ac73fa5901f024c26d7575e79cb90946dad','delta matches the full archive')
    need(d['bytes']==45056 and d['blocks']==11 and len(d['ranges'])==7 and len(d['files'])==10 and d['files']['verified update']==0 and d['files']['simulated interrupted write recovery']==44,'system update checks')
    storage=record('driver41')
    need(storage['elf']['added']=='fstatfs@LIBC' and storage['elf']['needed']==31 and storage['policy']==end['policy'],'volume manager ABI')
    need(storage['free_bytes']==end['free_bytes'] and storage['edits'][0]['file']=='/system/bin/vold' and storage['edits'][0]['context']=='u:object_r:vold_exec:s0','volume manager label and space')
    need(storage['edits'][0]['old']==storage['elf']['unmodified_reference']=='88a7256b5d2def09f3a72c91dcaaf28356055f8a0f15ffebff3e121dd696319e' and storage['edits'][0]['new']=='b53533323df10483e0d0d58ef498c3b4f70a31dac7bcedba4b0848819c225eca' and storage['edits'][1]['file']=='/system/build.prop','rev11 storage revision')
    x,y=record('delta41'),record('reverse41')
    need(x['original']==y['target']==end['system'] and x['target']==y['original']==storage['system'] and x['archive']=='4707e74b009b9ac4ed587ac14d2b5eda39134e7cb7fe3cc4684a183044017ea7' and y['archive']==d['archive'],'matched forward and reverse')
    need(x['before']==y['payload'] and y['before']==x['payload'] and x['ranges']==y['ranges']==[[66,1],[44854,187],[45130,1]],'exact revision ranges')
    need(x['bytes']==y['bytes']==774144 and x['blocks']==y['blocks']==189 and x['files']==y['files']==d['files'],'reversible storage update')
    sockets=record('driver42')
    a,b=sockets['edits']
    need(sockets['policy']==end['policy'] and sockets['free_bytes']==end['free_bytes'],'same policy and capacity')
    need(a['context']=='u:object_r:init_exec:s0' and a['file']=='/system/bin/init' and a['mode']=='100755' and a['uid']=='0' and a['gid']=='2000' and b['file']=='/system/build.prop','init mode')
    need(a['old']==sockets['elf']['unmodified_reference']=='88442e1ccc769c7bce91e28d39e6e3c219458fff05bd2886552818aefadbbecc' and a['new']==fs['second_stage']=='048c947f7a3aa4efbb21f85a85a922db5259641ac38b87f18e5c2f3401da2427','second-stage init')
    need(sockets['elf']['needed']==20 and sockets['elf']['new_imports']==0 and sockets['elf']['aliases']==3,'thermal FD alias ABI')
    need(sockets['unchanged']['/system/vendor/bin/thermal-engine']=='7b17b731233113f7b83c3035f25a799df1b4bbc3a10cf3f7e20e1c85e4f03e9a' and sockets['unchanged']['/system/vendor/lib/libthermalclient.so']=='7d9b510633a215d6a8c1fda8f5153c22d171bc86e5a5541b82298f9312704351','vendor code')
    u,v=record('delta42'),record('reverse42')
    need(u['original']==v['target']==storage['system'] and u['target']==v['original']==sockets['system'] and u['archive']==record('full42')['sha256']=='6329028ecaf83c45a568b08a376606c343e60e53ae18a8aaab6b2f860d6a753f' and v['archive']==x['archive'],'matched 4.2 update')
    need(u['before']==v['payload'] and v['before']==u['payload'] and u['ranges']==v['ranges']==[[50,1],[38801,1],[38803,1],[38812,6],[38825,375],[45130,1]],'exact 4.2 ranges')
    need(u['bytes']==v['bytes']==1576960 and u['blocks']==v['blocks']==385 and u['files']==v['files']==x['files'],'verified forward and reverse 4.2')
    fix=record('driver43')
    changes={e['file']:e for e in fix['edits']}
    need(fix['free_bytes']==end['free_bytes'] and fix['policy']==end['policy'] and len(changes)==174,'C4.3 filesystem')
    net=changes['/system/bin/netd']
    need(net['old']=='5aba29dca5a3730274bc9bc6aa112a0fce067677158674ad69249241e6596b55' and net['new']==fs['netd']=='90a2b623a081bb7131eddd5e55eef2ee0accbce4dae76d79de436acc4abaafe7' and net['context']=='u:object_r:netd_exec:s0','netd image')
    need(fix['elf']['added']==['freeifaddrs@LIBC_N','getifaddrs@LIBC_N'] and fix['elf']['needed']==26,'netd ABI')
    need(fix['filter']==fs['launcher_filter']=='org.fcitx.fcitx5.android/org.fcitx.fcitx5.android.ui.main.MainActivity' and changes['/system/product/overlay/TrebuchetOverlay.apk']['new']=='2828611f34cc8cd8c87ddfdf745eb86387c48f008ea4d3bce75a4a4e96b8d0d2','only the launcher component')
    need(fix['unchanged']['/system/bin/init']==fs['second_stage'] and fix['unchanged']['/system/bin/vold']==storage['edits'][0]['new'],'root, thermal and storage')
    ca=fix['ca']
    need(ca==fs['ca'] and sha(top/'Verification/roots.json')==ca['report']=='3c9cda064cbf6bad0e9b17863ea6129f97dfc973ff9bd763c1063d0f68c21647','pinned root inventory')
    roots=record('roots')
    active={v['filename']:v for v in roots['roots'] if v['action']!='removed'}
    need(roots['summary']==dict(added=54,removed=55,kept=66,expired_in_previous=11) and len(roots['roots'])==175 and len(active)==120,'trust store')
    need(digest('\n'.join(sorted(x['sha256_der'] for x in active.values())).encode())==ca['new']=='496ba1023db00ad74f3c1f0b101ac80c1e7d3f71ada385fd16a5101c380ac2fa','CA fingerprint set')
    for k,w in active.items():
        entry=changes['/system/etc/security/cacerts/'+k]
        need(entry['new']==w['sha256_file']==sha(top/'Source/roots43'/k) and entry['context']=='u:object_r:system_security_cacerts_file:s0',k)
    need(len([e for e in changes.values() if e['new'] is None])==50,'retired filenames')
    now,back=record('delta43'),record('reverse43')
    need(now['target']==back['original']==fs['system'] and now['original']==back['target']==sockets['system'],'pair')
    need(now['archive']==record('full')['sha256'] and back['archive']==u['archive'] and now['boot']==back['boot']==record('boot')['manager'],'zip linkage')
    need(now['ranges']==back['ranges']==[[56,1],[87,9],[193,1],[41403,127],[45130,1],[46042,226],[206481,3]],'exact changed blocks')
    need(now['before']==back['payload'] and now['payload']==back['before'] and now['files']==back['files']==v['files'] and now['bytes']==back['bytes']==1507328,'delta tests')
    print('PASS netd route change, 120 system CAs, home overlay and verified update pair')
    print('PASS device files, ART, storage, legacy socket names and hardware dependencies')

def main():
    h=top/'SHA256SUMS.txt'
    entries=set()
    for line in h.read_text(encoding='utf8').splitlines():
        checksum,n=line.split('  ',1)
        p=top/n
        need(p.resolve().is_relative_to(top) and p.resolve()==p and p.is_file() and not p.is_symlink(),'path')
        need(p not in entries and sha(p)==checksum,'file '+n)
        entries.add(p)
    need({f for f in top.rglob('*') if f.is_file() and f!=h}==entries,'unexpected file')
    fs=record('system')
    bs=record('boot')
    curve=measurements()
    memory_checks(fs)
    board_steps(fs)

    usb=record('usb')
    need(usb['parent']=='64e6b0206f17f58fa4724a5daa45a4dcd10a2f687d9210ce0d0f26846144f284' and usb['system']=='92fb82a13462970e81c8b0dbedc8052b5c94b540b7d2e4d60c58d3aa21476fbc' and usb['channel']=='12L-C3.5','USB parent image')
    need(usb['edits']==fs['edits'][12:14] and usb['edits'][1]['file']=='/system/build.prop','USB edits')
    a=usb['edits'][0]
    need(a['file']=='/system/apex/com.android.adbd/bin/adbd' and a['old']=='b2b737374d85e16f30f7780ed11980dedf16434037fb8ddb2d093ad4d1579928' and a['new']=='5381dbc5891954b8d818cbaa38e086463740b836c373f1fcfde0c9e3ff74cf60','ARMv7 adbd')
    need(a['context']=='u:object_r:adbd_exec:s0' and a['mode']=='100755' and a['uid']=='0' and a['gid']=='2000','USB metadata')
    need('libadbd_auth.so' in usb['usb']['deps'] and usb['usb']['interp']==['/system/bin/linker'],'authorization interface')
    need(sha(top/'Source/legacy-review.patch')==usb['usb']['patch']=='e7d8f14e18bbf312777686394c20351575e92fe9edc7a69a83723ef91459b87a','legacy FFS source')
    mdp=fs['display']
    need(mdp['path']=='/sys/devices/soc.0/1a00000.qcom,mdss_mdp/caps' and mdp['only_changed']==[mdp['path']] and mdp['paths_tested']==12,'exact MDP capability filename')
    need(mdp['expected']==mdp['alias']=='u:object_r:sysfs_graphics:s0' and mdp['policy']=='bab0c21333346ba8fbf07c4514dfa5535894dc3eec7ddab4fbc7af258b67ea8a','existing graphics policy')
    need(len(fs['edits'])==231 and fs['edits'][7]['new']==mdp['new_contexts'] and fs['edits'][8]['new']==mdp['rc'],'display metadata')
    q=fs['devices']['quickstep'];b=fs['devices']['power'];u=fs['devices']['home']
    need(b['source']==mdp['new_contexts'] and b['policy']==mdp['policy'] and fs['edits'][9]['new']==b['current']=='b34fb78a9482aae813394d659b27bdb38070ddaba431b0a92b383d307461fd7b','power supply labels')
    need(len(b['files'])==41 and len(b['unaffected'])==16 and len(b['rules'])==4,'power scope')
    need(u['expected']==['com.android.launcher3.Launcher3QuickStepGo'] and len(u['before'])==2 and fs['edits'][10]['new']==u['config'],'one launcher')
    need(q['original']==fs['edits'][11]['old']=='7a6ebf5dd920bee907db436ac1e7d47a1f6b26c8c5f9816d8f06d81ecbf07052' and fs['edits'][11]['new']==q['current']=='7095f17de3a060f899617009ceb49ab4f3c67321c0f018e1d978c2f3f11a2702','Go APK')
    need(q['resources_identical'] and q['method']=='checkSettings()V' and len(q['changed'])==1 and q['classes']==5671 and q['signer']=='a40da80a59d170caa950cf15c18c454d47a39b26989d8b640ecd745ba71bf5dc','Go fix scope')
    need(sha(top/'Apps/Magisk-v31.1.apk')==bs['manager_apk']=='89cefac0a318afa39fb3880c45c87b036c05bc1ebf02a7a715b7f8d7c26ac6e7','manager app')
    need(fs['system']=='ce2124fa6615512506538f31e9bb8121ced950290e0bb024abd295c0cc25eb96' and fs['size_bytes']==1468006400,'system')
    need(bs['kernel']=='5b1215d3dedd46f994d40f74471d9e2a2a7285fba4a95083600abd445dff01bb' and bs['ordinary_init'] and bs['roundtrip'],'kernel and ramdisk')
    need(fs['props']['properties']['ro.zygote']==['zygote32'] and fs['props']['properties']['ro.build.version.sdk']==['32'] and not fs['boot_timeout'],'product')
    for kind,wanted in [('full','d6f2ef7d66d89a110ea996251c550b7e1de769ed5a1491161b041da25e0d3815'),
                        ('NoRoot','c2ac383bd310712dc0fc264008ab4df86420fc47e3230f0c592e9c9f95677d62'),
                        ('Magisk311','ec1c4ca8f06e237b11c43fe760ff79e1206107f472a43ca3b6ea5eed75ae54c1')]:
        r=record(kind)
        full=kind=='full'
        path=top/('Packages' if full else 'BootOptions')/r['zip']
        need(path in entries and r['sha256']==wanted==sha(path) and r['tests']==(38 if full else 20),'tested output')
        with zipfile.ZipFile(path) as z:
            apk='META-INF/com/google/android/update-binary'
            names={apk,'META-INF/com/google/android/updater-script','boot.img'}|({'system.img'} if full else set())
            need(len(names)==len(z.namelist()) and set(z.namelist())==names,'package contents')
            need(digest(z.read(apk))==r['installer'],'installer')
            b=z.read('boot.img')
            need(digest(b)==r['boot']==bs['plain' if kind=='NoRoot' else 'manager'],'boot')
            need(b[:8]==b'ANDROID!' and b.endswith(b'SEANDROIDENFORCE') and len(b)<13631488,'format')
            f=struct.unpack_from('<10I',b,8)
            need(f[1]==0x80008000 and f[3]==0x82000000 and f[4]==0 and f[6]==0x81e00000 and f[7]==2048 and f[9]>>25==12,'addresses')
            need(digest(b[2048:2048+f[0]])==bs['kernel'],'kernel contents')
            dt=2048+sum(((f[i]+2047)//2048)*2048 for i in [0,2,4])
            need(digest(b[dt:dt+f[8]])==bs['qcdt'],'DT and board')
            if full:
                kernel=b[2048:2048+f[0]]
                pos=kernel.rfind(b'\xfd7zXZ\0')
                need(pos==13980,'XZ payload')
                x=lzma.LZMADecompressor(memlimit=67108864)
                raw=x.decompress(kernel[pos:],max_length=24*1024**2)
                need(x.eof and digest(raw)==curve['kernel_image_sha256']=='fe5049b8a23705e52c87ecf649782677ea22fda3b644c7f66b84818a61234d72','uncompressed kernel')
                table=bytes(curve['table'])
                need(raw.count(table)==1 and raw.index(table)==curve['kernel_table_offset']==12689208,'DCS table in kernel')
                need(z.getinfo('system.img').file_size==fs['size_bytes'],'exact system size')
                with z.open('system.img') as stream:need(hashlib.file_digest(stream,'sha256').hexdigest()==fs['system'],'system member')
            else:need(r['previous']==bs['manager' if kind=='NoRoot' else 'plain'],'boot pair')
        print('PASS',path.name,flush=True)
    live=record('device42')
    need(live['channel']=='12L-C4.2' and live['system']==record('driver42')['system'] and live['package']==record('full42')['sha256'],'live measurements refer to full package')
    need(live['write_bytes']==record('delta42')['bytes'] and live['partition_readback'] and live['boot_preserved'] and live['kept_app_data'],'recorded install path')
    need(live['arch']=='armv7l' and live['sdk']==32 and live['binder']==39 and live['hardware']==21,'device identity and registrations')
    need(live['boot']['ordinary']['new_session'] and live['camera']['preview_frames']==400 and live['camera']['invalid']==0 and live['home_steps']==24,'phone evidence')
    need(live['disk_ok'] and live['pinyin_ok'] and live['thermal_sockets']==3 and live['display_wake'] and live['playback_frames']==240,'phone tests')
    live=record('device')
    need(live['channel']==fs['channel'] and live['system']==fs['system'] and live['package']==record('full')['sha256'],'C4.3 live image')
    need(live['write_bytes']==record('delta43')['bytes'] and all(live[k] for k in ('partition_readback','boot_preserved','recovery_unchanged','kept_app_data')),'C4.3 installation')
    need(live['arch']=='armv7l' and live['sdk']==32 and live['selinux']=='Enforcing' and live['rev']==11,'production device')
    need(live['launcher']['hidden'] and live['launcher']['settings_opened'] and live['launcher']['ime_active'],'Fcitx configuration')
    w=live['wifi']
    need(w['http']=='http://connect.rom.miui.com/generate_204' and w['https']=='https://connect.rom.miui.com/generate_204','connectivity probes')
    need(len(w['tests'])>=2 and w['reconnect'],'reconnection')
    for v in w['tests']:
        need(v['route'] and v['validated'] and v['ca']==fs['ca']['new'] and v['codes']==[204,204,204,204,200,200],'real app validation')
    print('Verified',len(entries),'files and C4.3 device records. C4.2 data kept separately. No device contacted.')
if __name__=='__main__':main()
