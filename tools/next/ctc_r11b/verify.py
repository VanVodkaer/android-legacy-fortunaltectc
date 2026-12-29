# SPDX-License-Identifier: BSD-3-Clause
"""Offline verification of the station records and restricted R11b source."""
from pathlib import Path
import hashlib,json,datetime
here=Path(__file__).resolve().parent
def need(v,s):
    if not v:raise ValueError(s)
def read(n):
    return json.loads((here/n).read_bytes())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
s=read('session.json')
r=read('Source/build.json')
p=read('control-fixture.json')
a=read('hw1-board.json')
need(s['device']=='SM-G5309W' and s['firmware']=='G5309WKEU1AOI1','target')
need(r['image_bytes']==s['extent']==184336 and r['image_sha256']==s['prefix_hash']=='2e638abf184c95ac7fc9f5d8c03c49c397682fd5589627ad7eb4371fc90a6b73','matched stage')
need(r['fastboot_table_bytes']==0 and not r['panic_reboot'] and {'scm_elexec_call','mmc_write','mmc_erase_card','cmd_flash'}<=set(r['absent']),'build controls')
need(sha(here/'Source/controls.h')==r['control_sha256'],'source')
need(s['initial']['boot']==s['restored']['boot']==s['return_verified']['boot']==s['android']['hw1_before_boot']=='fabe14a51a5015a38bf718f9900e5aedfcf85b727449de829c82b1d8ba257106','HW1 after return')
need(s['staged']['boot']==s['observed']['boot']=='988f8c5674dae0c9913767d10c3fe78ea8df25049dbc79666aa35f2e65e4cecc','full trial readback')
for k in ['initial','staged','observed','return_verified','restored']:
    need(s[k]['command_clear'] and s[k]['recovery']=='9639e32a71cd5aeed3fcfb20ad868ac69651b0caac120b1d28daeffcb591fb5b','FB1 and request field')
need(s['initial']['label']=='absent' and s['staged']['label']=='absent' and s['result']==s['observed']['label']=='r11b.legacy.I1M1SNA0','fresh marker')
need([s['control_self'],s['control_mc'],s['control_single'],s['arm64_advertised']]==[1,1,None,0] and not s['transition_attempted'],'interpretation')
need(s['android']['boot_complete'] and s['android']['stage_absent'] and s['android']['kernel']=='armv7l','final OS')
need(s['tests']=={'trial':20,'return':20} and s['initial_hardware_dry_run'],'preflight')
need(p['uid']==2000 and 'runs=1296 error=1256 no_control=12 target=28' in p['output'] and not p['firmware_calls'] and p['removed'],'fixture')
need('Adreno (TM) 306' in a['gpu'] and a['devices']['5-0020']['driver']=='bt541_ts_device','device checks')
for line in (here/'SHA256SUMS.txt').read_text().splitlines():
    h,n=line.split('  ',1)
    f=here/n
    need(f.resolve().is_relative_to(here) and f.is_file() and not f.is_symlink() and sha(f)==h,n)
print('PASS  R11b / 1,1,skip,0 / original HW1 and FB1 verified')
