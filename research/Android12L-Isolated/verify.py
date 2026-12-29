"""Read-only verification of the two boot records and paired storage controls. No ADB, VMs or phone."""
from pathlib import Path
from datetime import datetime
import json,hashlib
HOME=Path(__file__).resolve().parent
A,B,C=(HOME/n for n in ('Evidence','Second','Storage'))
HW='1e5f0b3ab787936d43b7d952a78f6c714a91693edf069e8964850429dc7291d6'
FULL='fabe14a51a5015a38bf718f9900e5aedfcf85b727449de829c82b1d8ba257106'
def check(v,label):
    if not v:raise ValueError(label)
def get(folder,name):return json.loads((folder/(name+'.json')).read_bytes())
def files():
    manifest=HOME/'SHA256SUMS.txt'
    rows=[s.split('  ',1) for s in manifest.read_text('utf8').splitlines()]
    expected={n:h for h,n in rows}
    actual={f.relative_to(HOME).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in HOME.rglob('*')
            if f.is_file() and f!=manifest}
    check(len(rows)==len(actual) and actual==expected,'digest set')
    check(all(Path(n).suffix in {'.html','.patch','.json','.py'} for n in actual),'no images or installers')
def trial(d,index,interval):
    pf=get(d,'preflight');out=pf['from_hw1'];back=pf['to_hw1'];rt=pf['roundtrip']
    check(pf['pair']==index and not pf['phone'] and not pf['power_cut_atomic'],'preflight scope')
    check(out['checks']==back['checks']==20 and rt['checks']==6 and pf['tests']==46,'round trip preflight')
    check(out['system']==back['system'] and out['recovery']==back['recovery'] and
          out['before']==back['after']==HW and rt['preserved_suffix']==30720 and rt['boot_bytes']==13<<20 and
          rt['system_unchanged'] and rt['full_boot_equal'],'partition extents')
    t=get(d,'timeline');clock=datetime.fromisoformat
    start=clock(t['reboot_away']);end=clock(t['trial'][-1]['time'])
    check(t['trial'][-1]['state']=='TWRP FB1' and (end-start).total_seconds()==interval and
          end<clock(t['reboot_return'])<clock(t['hw1'][-1]['time']) and
          t['hw1'][-1]['state'].startswith('SDK 30 complete running armv7l'),'timeline')
    vols=get(d,'volumes');v=vols['volumes']
    check(vols['marker']=='used' and v['system.ext4']['identical_superblock'] and
          all(v[k+'.ext4']['mounts']==1 for k in ['cache','data']),'trial media')
    go,home,done=[get(d,n) for n in ['trial','return','cleanup']]
    for info,step in [(go,'away'),(home,'return')]:
        check(info['phase']==step and info['readback_verified'] and info['tail_verified'] and info['backup_recovery_same'],'readback')
    check(go['boot_digest']!=FULL and home['boot_digest']==done['boot']==FULL and done['test_dir_removed']
          and done['after_kib']>done['before_kib'],'HW1 recovery')
    print('通过。试机 '+index+'，观察到返回 TWRP 用时 '+str(interval)+' 秒，已核实 HW1 回读及启动记录。')
    return out,back
def events():
    a,first=trial(A,'04',558)
    b,second=trial(B,'05',557)
    check(a['system']==b['system'] and a['recovery']==b['recovery'],'same HW1 and recovery')
    audio=get(A,'audio');fault=get(A,'crash-counts');pair=get(A,'pair');mod=get(B,'board')
    check(fault['tombstones']==9 and set(fault['counts'].values())=={9} and
          len(fault['watchdogs'])==3 and all(w['audio_policy'] and w['system_server'] for w in fault['watchdogs']),'audio failure')
    libs=audio['libraries'];proof=pair['verified']
    check(fault['board_audio_sha256']==libs[0]['sha256'] and libs[1]['sha256']==libs[2]['sha256']!=libs[0]['sha256'] and
          audio['missing_ready_cycles']==1000 and audio['mocked_mixer_cases']==12 and not audio['observed_android_sound'],'audio fixtures')
    check(pair['runs']==2 and pair['mount_negative_cases']==14 and pair['matched'] and
          pair['boot_before']==a['after'] and proof['boot']['sha256']==b['after']==mod['boot'] and
          mod['trial_extent']==second['before'] and proof['system']==mod['system'] and
          mod['cpu_bits']==32 and mod['readonly']==['/firmware','/firmware-modem'] and
          any(row['new']==libs[1]['sha256'] for row in proof['edits']),'paired boot records')
    status=get(B,'fallback');req=get(B,'request')
    check(status['removed'] and status['boot_success'] and status['package_sha256']==second['package'],'fallback')
    check(req['fixtures']==10 and req['request']=='boot-recovery' and req['adjacent_bytes']==13626368 and
          all(req[k] for k in ('cleared','rest_unchanged','boot_unchanged','original_only')),'single recovery request')
    meta=get(B,'stage-evidence');c=get(B,'counters');tr=get(B,'trace-flags');tm=get(B,'timeline')
    check(c['tombstones']==0 and c['dropbox_tags']['system_server_crash']==1 and c['dropbox_tags']['system_app_crash']==1 and
          meta['trigger']=='sys.boot_completed=1' and meta['first_boot_seconds']==197 and meta['server_crashed_after_seconds']==1 and
          meta['matching_no_encryption_record'] and not meta['real_audio_confirmed'] and not meta['display_confirmed'],'incomplete first boot')
    check(not tm['confirmed_home'] and tr['screen_observed']=='black' and tr['first_launch_settings']['adb_enabled']=='0' and
          not meta['adb_seen'] and not meta['board_ext4_posix_acl'] and not meta['board_sdcardfs'] and
          not meta['paths']['media/0'] and not meta['paths']['user_de/0'],'boot limitations')
    print('通过。音频对照、Recovery 请求、首次启动标记和存储异常记录相符。')
def storage():
    board=get(C,'board');fit=get(C,'fit');virt=get(C,'control');micro=get(C,'micro')
    base=get(B,'board');ev=get(B,'stage-evidence');r=micro['results']
    check(board['config_delta']=={k:['n','y'] for k in ('CONFIG_EXT4_FS_POSIX_ACL','CONFIG_FS_POSIX_ACL')} and
          board['old_kernel']==base['kernel'] and board['new_kernel']==fit['new_kernel'] and
          board['new_size']-board['old_size']==fit['kernel_delta']==176 and len(board['drivers'])==8 and
          board['dispatch_checked']==19 and not board['phone'],'board profile')
    check(fit['old']==base['boot'] and fit['identical_builds']==2 and fit['unchanged_cmdline'] and
          fit['unchanged_dt']==get(A,'pair')['verified']['boot']['dt'] and fit['size']==base['boot_size']==6481936 and
          not any(fit[k] for k in ('installer','stored_image','phone_tested')),'offline scope')
    check(virt['config_delta']=={micro['variable']:['y','n']} and micro['virtual'] and not micro['board_tested'],'control kernel')
    inp=get(C,'guest-inputs');log=get(C,'guest-console-counts')
    check(inp['shared']==ev['device_software'] and len(inp['shared'])==3,'common Android components')
    for mode,enabled in [('on',True),('off',False)]:
        s=r[mode];vm=get(C,'guest-'+mode);con=log[mode]
        check(s==r[mode+'_again'] and s['fsck'] and s['kernel']==vm['kernel']==virt['old_kernel' if enabled else 'new_kernel'],'paired controls')
        check(vm['virtual'] and vm['framework_boot'] and vm['system_unchanged'] and not vm['panic'] and vm['fsck']==0 and
              all(vm['paths'][p] is enabled for p in ['/media/0','/media/0/Android','/user_de/0']) and
              vm['default_acl'] is enabled and vm['probe'] is enabled and vm['enabled'] is enabled,'Android storage')
        check(con['folder_acl_error']==vm['media_acl_error']==(0 if enabled else 2) and
              all(vm['tags'].get(k,0)==(0 if enabled else 1) for k in ['system_app_crash','system_server_crash']),'crashes')
        if enabled:
            check('STORAGE_TEST clean remount OK' in s['observed'] and any('1000 updates' in x for x in s['observed']) and
                  con['fatal_system']==vm['control_returncode']==0 and vm['screen_bytes']==49434,'positive')
        else:
            check('STORAGE_TEST acl=-1 errno=95' in s['observed'] and vm['control_returncode']!=0 and con['fatal_system']==4 and
                  get(C,'guest-negative-stop')['after_controlled_reproduction'],'controlled negative')
    disp=get(C,'display')
    check(disp['compiled_resource_table'] and disp['installed']==disp['linked']['old'] and
          disp['installed']['def_screen_off_timeout']==30 and disp['minimum_ms']==10000 and
          disp['linked']['new']==dict(disp['installed'],def_screen_off_timeout=30000) and
          not any(disp[k] for k in ('package_changed','phone_changed','backlight_curve_changed')),'screen timeout')
    print('通过。板级编译记录、4 轮基础测试、2 轮虚拟系统对照与息屏资源修正均已核对。')
if __name__=='__main__':
    files();events();storage()
    print('只核对存档，未访问手机或运行新试机。')
