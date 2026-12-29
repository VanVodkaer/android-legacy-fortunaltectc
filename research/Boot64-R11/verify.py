"""Offline cross-check of SM-G5309W R11a and the recorded device test.
Requires the original project directories alongside Boot64-R11. No device,
network, installation, compilation, mount operation or partition access.
"""
from pathlib import Path
import sys, hashlib, json, struct, gzip, lzma, tarfile, zipfile, runpy
from datetime import datetime
HERE=Path(__file__).resolve().parent
LAB=HERE.parent
ROOT=LAB.parent
SRC=HERE/'Source'
REV="e9c8b21735c13dd7ace808b1e35451638f0a0c6d"
HW="fabe14a51a5015a38bf718f9900e5aedfcf85b727449de829c82b1d8ba257106"
FB="9639e32a71cd5aeed3fcfb20ad868ac69651b0caac120b1d28daeffcb591fb5b"
LIVE="7b5b4b097c862ef2887a0d016662b9c7b1113be85437ec81950afdc18d2d4616"
CODE="fdcd83fb0c1c06398c9ef8c70426d8c15cba37215e936943c2eadc3f136b42fe"
RES="r11a.legacy.unavailable"
def check(a,what):
    if not a:raise ValueError(what)
def sha(b):return hashlib.sha256(b).hexdigest()
def data(n):return json.loads((HERE/n).read_bytes())
def verify_manifest():
    sums=HERE/'SHA256SUMS.txt'
    check(not sums.is_symlink() and sums.is_file(),'清单')
    raw=sums.read_text('utf-8').splitlines()
    items={s:h for h,s in (l.split('  ',1) for l in raw)}
    check(len(items)==len(raw) and len(items)>18,'文件列表')
    actual={}
    for p in HERE.rglob('*'):
        check(not p.is_symlink() and p.resolve().is_relative_to(HERE),'文件位置')
        if p.is_file() and p!=sums:
            check(p.suffix.lower() not in {'.img','.ko','.zip','.apk','.ext4','.mbn','.exe','.pyc'},'不应保留的试机文件')
            actual[p.relative_to(HERE).as_posix()]=sha(p.read_bytes())
    check(items==actual,'文件清单有变化')
    return len(items)
def source_integrity(build,pre):
    src=SRC/'lk2nd-23.1-msm8916-source.tar.xz'
    info=data('Source/source.json')
    check(sha(src.read_bytes())==info['xz_sha256']==build['snapshot']=='94e35081192c104d9591593d475ac502a7a9feac1abcce99643f526caf0c380c','源码快照')
    check(info['commit']==build['source']==REV and sha(lzma.decompress(src.read_bytes()))==info['tar_sha256'],'上游来源')
    with tarfile.open(src,mode='r:xz') as t:
        check(t.pax_headers['comment']==REV and len(t.getmembers())==info['entries']==1182,'归档版本')
        for n in t.getnames():
            check('..' not in Path(n).parts and not n.startswith(('/','lib/openssl/','lk2nd/certs/')),'归档范围')
        for n,h in pre['components'].items():
            check(sha(t.extractfile(n).read())==h,'手机检查程序输入 '+n)
        for n in ('platform/msm_shared/scm.c','platform/msm_shared/include/scm.h'):
            check(sha(t.extractfile(n).read())==build['stage']['source_sha256'][n],n)
        for n,r in [('LICENSE','LICENSE-LK.txt'),('lk2nd/LICENSE','LICENSE-lk2nd.txt'),('lk2nd/COPYING-GPL','COPYING-GPL.txt')]:
            check(t.extractfile(n).read()==(SRC/r).read_bytes(),'授权文本')
    c=(SRC/'RecoveryStage/recovery.h').read_bytes()
    check(sha(c)==build['stage']['source_sha256']['app/aboot/ctc_r11.h'],'机型门槛')
    m=data('label-checks.json')
    check(sha(c[c.index(b'const char *ctc_boot_abi_label(void);'):])==m['label_source_sha256'],'状态标记来源')
    check(m['mode']=='offline fixtures only' and m['checked_single_query'] and len(m['cases'])==12,'标记测试')
    expected={(k,s,v) for k in ('armv8','legacy') for s,v in [(0,0),(0,1),(0,2),(-2,0),(-5,1),(0,4294967295)]}
    for item in m['cases']:
        prefix,kind,state=item['label'].split('.')
        a,b=item['rc'],item['response']
        check(prefix=='r11a' and (kind,a,b) in expected,'重复或不全的标记输入')
        expected.remove((kind,a,b))
        check(state==('unknown' if a or b not in (0,1) else 'available' if b else 'unavailable'),'返回值解释')
    check(not expected and sum(i['label']==RES for i in m['cases'])==1,'唯一返回分支')
def android_image(build,pre,decode):
    packed=(HERE/'Offline/R11a-recovery-only.bin.xz').read_bytes()
    image=lzma.decompress(packed)
    s=build['stage']
    check(sha(packed)=='29c5f2a5db5a89f1435e8da15d66b19fab79149fb6c8cfd30b4616d005930541','研究件压缩内容')
    check(len(image)==s['image_bytes']==184336 and sha(image)==s['image_sha256']==CODE,'真机引导')
    header=struct.unpack_from('<8s10I',image)
    check(header==(b'ANDROID!',175336,0x80008000,1,0x82000000,0,0x80f00000,0x81e00000,2048,4096,0),'v0 头部')
    check(image[64:576].rstrip(b'\0')==b'lk2nd' and image[-16:]==b'SEANDROIDENFORCE','头尾')
    k=image[2048:2048+header[1]]
    ramoff=2048+((header[1]+2047)//2048)*2048
    check(len(k)==s['lk_bytes'] and sha(k)==s['lk_sha256'] and
          not any(image[2048+len(k):ramoff+2048]),'程序与填充')
    q=image[ramoff+2048:-16]
    check(sha(q)==s['qcdt_sha256']==build['reference']['qcdt_sha256'],'QCDT 哈希')
    # Legacy Android image ID, in addition to the SHA-256 digest checked above.
    check(hashlib.sha1(b''.join(v+struct.pack('<I',len(v)) for v in (k,b'\0',b'',q))).digest()==image[576:596],'启动头 ID')
    check(struct.unpack_from('<9I',q)==(0x54444351,2,1,206,0xce08ff01,11,0,2048,2048),'单板选择器')
    tree=q[2048:2048+struct.unpack_from('>I',q,2052)[0]]
    dt=decode(tree)
    check(sha(tree)==pre['control'] and dt['/']['qcom,board-id']==struct.pack('>II',0xce08ff01,11),'Rev11 配置')
    node='/lk2nd/fortunaltectc'
    check(dt[node]['compatible']==b'samsung,fortunaltectc\0' and dt[node]['lk2nd,match-bootloader']==b'G5309WKEU1AOI1\0','固件匹配')
    check(node+'/panel/qcom,mdss_dsi_hx8389c_qhd_video' in dt and 'lk2nd,match-panel' in dt[node],'屏幕匹配')
    check(b'ctc,stage-r11\0' in k and RES.encode()+b'\0' in k and RES.encode() not in tree,'回传字段仅来自程序')
    check(s['fastboot_table_bytes']==0 and s['panic_reboot'] is False and
          {'boot_linux_from_mmc','ctc_boot_abi_label','is_scm_call_available','scm_call','mmc_read'}<=set(s['present']) and
          {'cmd_flash','fastboot_init','mmc_erase_card','mmc_write','reboot_device','scm_elexec_call'}<=set(s['absent']),'链接审计记录')
    check('TARGET_BUILD_VARIANT=user' in s['flags'] and build['phone_tests_rebuilt'],'复建条件')
    return image
def parents(t,img,decode):
    proof=t['package_proof']
    packages=ROOT/'SM-G5309W-R11.4-Lite-HW1/Packages'
    jar=next(packages.glob('*-Android11-*.zip'))
    with zipfile.ZipFile(jar) as z:old=z.read('boot.img')
    with tarfile.open(next((ROOT/'SM-G5309W-TWRP-FB1').rglob('*.tar.md5'))) as r:
        fb=r.extractfile('recovery.img').read()
    check(len(old)==6512656 and sha(old)==proof['hw1_image']=='1e5f0b3ab787936d43b7d952a78f6c714a91693edf069e8964850429dc7291d6','正式 HW1')
    check(len(fb)==12806160 and sha(fb)==proof['fb1']=='5dae41ee7ecd3838fab280219dc22c2832a924552285de26bb081a6f8d920779','原有 TWRP')
    check(sha(fb[:2048])=='96875ab1cafc32a322445eb314ad3a5c1997077d7d0b967d2023f327a0ba8433','FB1 首部')
    check(len(img)==proof['extent'] and proof['trial']['after']==proof['return']['before']==sha(img) and
          proof['return']['after']==proof['trial']['before']==sha(old[:len(img)]),'回退片段')
    tail=old[len(img):];tmp=img+tail
    check(sha(tail)==proof['hw1_unchanged_tail'] and sha(tmp)==proof['staged_image'] and old[:len(img)]+tmp[len(img):]==old,'整包还原')
    check(proof['trial']['checks']==proof['return']['checks']==20,'往返测试')
    check(t['events']['dry_run']['system']==proof['system']=='b1f67c95a1eb0cbcd5b544968aee13326dfa2974990e764f4e0c27fd38772c42','系统只读核对记录')
    phone=data('handset.json')
    for src in (fb,old):
        q=src[-157712:-16]
        check(struct.unpack_from('<9I',q)==(0x54444351,2,1,206,0xce08ff01,11,0,2048,155648),'QCDT 适配')
        tree=decode(q[2048:2048+struct.unpack_from('>I',q,2052)[0]])
        for name,h in phone['properties'].items():
            node,prop=name.rsplit('/',1)
            check(sha(tree[node or '/'][prop])==h,'实机属性 '+name)
    check(phone['current']==phone['chosen'] and phone['loader']==t['loader']=='G5309WKEU1AOI1' and
          phone['product']==t['board']=='SM-G5309W' and phone['machine']=='armv7l','手机对照')
    return old
def preflight(old,pre):
    mod=data('module.json')
    r=data('query-result.json')
    check(sha((SRC/'ctc_boot_caps.c').read_bytes())==mod['source'] and
          mod['module_sha']==r['module_sha'] and mod['match_to_hw1_exported_symbols']==8 and
          mod['kernel']==sha(old[2048:2048+struct.unpack_from('<I',old,8)[0]]),'受阻的模块尝试')
    check(r['query_executed'] is False and r['arm64_service'] is None and r['log_no_tzapp_handle'] and
          not r['retained_module'] and not r['retained_upload'] and r['tainted_after']==r['tainted_before']==0 and
          r['previous_boot_digest']==r['after_boot_digest']==HW,'模块没有给出固件信息')
    gz=(LAB/'Native64-12L-Core/BoardOnly/kernel-aarch64.gz').read_bytes()
    check(sha(gz)==pre['r9_gzip']=='a2d1f18299f80953e844e5c326bdb7ed6d9e7599269c69618f2e9bca53db4e17','ARM64 压缩内核')
    raw=gzip.decompress(gz)
    check(len(raw)==17898384 and raw[56:60]==b'ARM\x64' and struct.unpack_from('<Q',raw,8)[0]==0x80000,'ARM64 内核头')
    check(sha((SRC/'handset_check.c').read_bytes())==pre['source'] and sha(old[2048:2112])==pre['hw1_input'] and
          pre['mode']=='userspace' and not pre['kernel_execution'],'普通进程预检')
    a,b=data('native-01.json'),data('native-02.json')
    check(a['recorded']<b['recorded'],'两轮测试时间')
    for item in (a,b):
        check(item['phone'] and item['success'] and item['all_bytes_match'] and item['trial_file_removed'] and
            item['process_uid']==2000 and item['test_program']==pre['probe_sha256'] and
            item['result']=='CTC_LK_23 model=SM-G5309W methods=2 matches=1 generic=0 rejected=20 bytes=17898384 gzip=7451435' and
            not (item['root'] or item['new_kernel_ran'] or item['loader_flash'] or item['register_writes']) and
            len(raw)==item['bytes_returned'] and sha(raw)==item['full_unpacked_sha'],'实机匹配和内核逐字节检查记录')
    item=data('fb1-01.json')
    check(item['build']['inputs']['guard_test.c']==sha((SRC/'RecoveryStage/guard_test.c').read_bytes()) and
          item['build']['inputs']['recovery.h']==sha((SRC/'RecoveryStage/recovery.h').read_bytes()) and
          item['FB1_container_sha256']==FB and item['boot_sha256']==HW and item['handset'] and item['temp_removed'] and
          not item['loader_executed'] and not item['service_called'] and item['process_uid']==2000 and
          item['output']=='CTC_R11A uid=2000 match=1 fb1=1 rejected=31 changed=9 chosen=1 bytes=12806160','实机防误用检查记录')
def roundtrip(t):
    ev=t['events'];a=t['result']
    check(t['second_stage_booted'] and t['allowed_test_boot_count']==1 and t['distinct_boot_sessions']==4 and
          t['preserved_boot_bytes']+t['package_proof']['extent']==t['boot_partition_bytes']==13*1024*1024,'实机测试边界')
    check(a['mode']=='legacy' and a['return_status_from_label']==a['available_from_label']==0 and
          a['normal_os_restored'] and a['property']==RES and a['extra_cmdline_word']=='lk2nd' and
          not a['real_handoff_attempted'] and not a['native_arm64_kernel_started'] and not a['positive_control_on_device'],'能力结论')
    check(ev['baseline_fb1']['label']==ev['stage_verified']['label']=='absent' and
          ev['stage_usb']['label']==ev['read_result']['label']==ev['hw1_restored']['label']==RES,'标记出现时间')
    check(ev['hw1_to_recovery']['initial']==ev['baseline_fb1']['boot']==ev['hw1_restored']['boot']==
          ev['request_hw1']['boot']==ev['hw1_after']['boot']==HW and
          ev['stage_verified']['boot']==ev['one_boot']['trial']==ev['read_result']['boot']==LIVE,'整分区回读记录')
    check(ev['hw1_to_recovery']['fb']==FB and all(ev[k]['recovery']==FB for k in
         ('baseline_fb1','stage_verified','read_result','hw1_restored','hw1_after')),'Recovery 完整分区')
    check(not ev['baseline_fb1']['command_clear'] and ev['test_request_api']['passed']==4 and
          ev['consume_reboot_request']['suffix_unchanged'] and ev['consume_reboot_request']['clear'] and
          all(ev[k]['command_clear'] for k in ('stage_verified','read_result','hw1_restored','request_hw1','hw1_after')) and
          t['preboot_request']['active_2048_sha256']==sha(b'boot-recovery'.ljust(2048,b'\0')) and
          t['preboot_request']['empty_2048_sha256']==sha(bytes(2048)),'本轮指令已清除')
    keys=['hw1_to_recovery','baseline_fb1','dry_run','test_request_api','consume_reboot_request','start_install',
          'stage_verified','one_boot','stage_usb','read_result','start_return','hw1_restored','request_hw1','framework_ready','hw1_after']
    order=[datetime.fromisoformat(ev[key][{'one_boot':'sent','framework_ready':'framework_at'}.get(key,'at')]) for key in keys]
    check(all(a<b for a,b in zip(order,order[1:])) and
          abs((order[8]-order[7]).total_seconds()-ev['stage_usb']['observed_elapsed_rounded_s'])<=1 and
          abs((order[13]-order[12]).total_seconds()-ev['framework_ready']['framework_elapsed'])<=1,'时间线')
    os=ev['hw1_after']
    check(os['android']=='11' and os['version']=='3.10.28-g5309w-r' and os['magisk']=='31.1' and os['boot_complete'] and
          os['abi']=='armeabi-v7a,armeabi' and os['zygote']=='zygote32' and os['kernel']=='armv7l' and
          ev['request_hw1']['temp_absent'] and os['stage_absent'] and not os['temporary_uploads'],'恢复后的环境')
    check(t['android_sample']=='Status/phone-idle16.json','样本位置')
    sample=(LAB/t['android_sample']).read_bytes()
    check(sha(sample)==t['sample_sha256'],'回退样本')
    snapshot=json.loads(sample)
    for field,n in [('binder',39),('hal',21),('profile',15)]:
        check(len(snapshot[field])==n and all(v is True for v in snapshot[field].values()),field)
    check(order[13]<datetime.fromisoformat(snapshot['time'])<order[14] and
          snapshot['platform']['kernel_arch']=='armv7l' and snapshot['platform']['boot_completed']=='1','重启后样本')
    later=json.loads((LAB/'Status/phone-idle17.json').read_bytes())
    elapsed=(datetime.fromisoformat(later['time'])-datetime.fromisoformat(snapshot['time'])).total_seconds()
    check(550<elapsed<620 and abs(later['uptime_seconds']-snapshot['uptime_seconds']-elapsed)<12,
          '十分钟复查时长')
    check(all(later[k]==snapshot[k] for k in ('platform','binder','hal','profile')) and
          all(later[k] is True for k in ('probe_absent','screen_asleep','cameras_idle')),'十分钟复查')
def main():
    count=verify_manifest()
    parser=LAB/'ARM64-Startup/verify.py'
    check(sha(parser.read_bytes())=='03d347d47f2c28383476a495ae192b9b3fabad543d888e2449adc282667394f9','设备树解析器')
    decode=runpy.run_path(str(parser))['decode']
    b=data('build.json');pr=data('preflight.json');t=data('trial.json')
    source_integrity(b,pr)
    img=android_image(b,pr,decode)
    old=parents(t,img,decode)
    preflight(old,pr)
    roundtrip(t)
    print('离线核验通过，共',count,'个文件。HW1、FB1、两轮解压记录、实机识别与启动记录均一致。')
    print(f'R11a 已在手机启动，返回 {RES}。未执行 64 位交接，已恢复 Android 11 HW1。')
if __name__=='__main__':
    try:main()
    except Exception as err:sys.exit('未通过核验，'+str(err))
