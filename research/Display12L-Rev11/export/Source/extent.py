#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Prepare a strictly pinned system-only update for the Rev11 ROM."""
from pathlib import Path
import os,sys,tempfile,hashlib,itertools,json,shutil,subprocess as sp
me=Path(__file__).resolve().parent
sys.path.insert(0,str(me.parent/'ctc_trial12'))
import package as pkg
def h(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def sha(s):return hashlib.sha256(s).hexdigest()
def build(base,final,firmware,report,out):
 a,b=h(base),h(final)
 assert not out.exists() and out.resolve()==out and os.getuid()!=0 and __debug__
 assert a in pkg.PRODUCTS and b in pkg.PRODUCTS and a!=b
 assert base.stat().st_size==final.stat().st_size==pkg.SYSTEM and h(firmware)==pkg.ROOTBOOT
 v=json.loads(report.read_bytes())
 assert v['system']==b and v['boot']==pkg.ROOTBOOT and v['tests']==38
 src=Path(os.environ['WP'])/'SM-G5309W-R11.4-Lite-HW1/Source/HW1/full/update.c'
 assert h(src)=='49f8409296857559f3ec4d7d8f409d35ecfb60e6bdb6ab01838536d97eaa8c36'
 out.mkdir(mode=0o700)
 blocks=[]
 with base.open('rb') as x,final.open('rb') as y:
  for j in range(pkg.SYSTEM//1048576):
   s=x.read(1048576);t=y.read(1048576)
   if s!=t:blocks.extend(j*256+i for i in range(256) if s[i*4096:i*4096+4096]!=t[i*4096:i*4096+4096])
 assert 0<len(blocks)<=4096
 runs=[]
 for _,g in itertools.groupby(blocks,key=lambda f,n=itertools.count():f-next(n)):
  q=list(g);runs.append((q[0],len(q)))
 assert 0<len(runs)<192 and not any(v[0]==0 for v in runs)
 def content(p):
  with p.open('rb') as f:
   v=bytearray()
   for i,c in runs:f.seek(i*4096);v+=f.read(c*4096)
   assert len(v)==len(blocks)*4096
   return bytes(v)
 new,prev=content(final),content(base)
 hdr='#define SYSTEM_SHA256 "'+b+'"\n#define BOOT_SHA256 "'+pkg.ROOTBOOT+'"\n#define BOOT_IMAGE_LEN '+str(firmware.stat().st_size)+'ULL\n'
 hdr+='#define CTC_RANGES '+','.join('{%d,%d}'%r for r in runs)+'\n#define CTC_LENGTH '+str(len(new))+'\n'
 for n,digest in [('OLD_HASH',a),('OLD_BLOCKS_HASH',sha(prev)),('NEW_BLOCKS_HASH',sha(new))]:hdr+='#define '+n+' "'+digest+'"\n'
 code=src.read_text().split('static void transfer(')[0]+(me/'extent.inc').read_text()
 binary=pkg.pkg.compile_updater(out,code,hdr)
 assert b'CTC_FIXTURE' not in binary and b'CTC_AFTER_VERIFIED' in binary and a.encode() in binary and b.encode() in binary
 (out/'checked-update').write_bytes(binary)
 (out/'blocks.bin').write_bytes(new)
 result=dict(original=a,target=b,archive=v['sha256'],ranges=runs,blocks=len(blocks),bytes=len(new),payload=sha(new),runner=sha(binary),before=sha(prev),boot=v['boot'],files={})
 print(result,flush=True)
 with tempfile.TemporaryDirectory(dir=out) as tmp:
  w=Path(tmp);lab=pkg.tests.Lab(tmp)
  with lab.dev['boot'].open('r+b') as f:f.write(firmware.read_bytes())
  lab.remember()
  exe=out/'updater/host/install-fixture';arm=out/'updater/arm/install-fixture'
  def run(label,expected,options='--update',mode='host',fault=False):
   cmd=([exe] if mode=='host' else ['qemu-arm-static',arm] if mode=='arm' else ['qemu-arm-static',out/'updater/arm/install-release'])+[options]
   env=dict(os.environ)
   if fault:env['CTC_FIXTURE_PARTIAL_WRITE']='1'
   t=sp.run(cmd,cwd=w,capture_output=True,env=env,timeout=180)
   assert t.returncode==expected,(label,t.returncode,t.stdout[-248:],t.stderr[-100:])
   print(label,'OK',expected,flush=True)
   lab.unchanged(except_for=['system'] if fault or expected==0 else [])
   result['files'][label]=expected
  run('incorrect option',2,'--other','arm')
  run('no device outside TWRP',11,mode='release')
  run('absent input',41,mode='arm')
  p=w/'blocks.bin';p.write_bytes(new[:-1]+bytes([new[-1]^1]))
  run('incorrect input hash',34,mode='arm')
  p.write_bytes(new)
  lab.set("sys/class/power_supply/battery/capacity","12\n")
  run('battery low',20,mode='arm')
  lab.set("sys/class/power_supply/battery/capacity","85\n")
  lab.set('proc/self/mountinfo',pkg.tests.FILES['proc/self/mountinfo']+'22 12 179:24 / /system_root ro - ext4 /dev/block/mmcblk0p24 ro\n')
  run('system mounted',23,mode='arm')
  lab.set('proc/self/mountinfo',pkg.tests.FILES['proc/self/mountinfo'])
  run('different source',42)
  shutil.copyfile(base,lab.dev['system']);lab.remember()
  run('simulated interrupted write recovery',44,fault=True)
  assert h(lab.dev['system'])==a;lab.remember()
  run('verified update',0)
  assert h(lab.dev['system'])==b;lab.remember()
  sp.run(['e2fsck','-fn',lab.dev['system']],check=True,stdout=sp.DEVNULL)
  run('second application rejected',42)
 (out/'report.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
if __name__=='__main__':build(*[Path(x).absolute() for x in sys.argv[1:]])
