# SPDX-License-Identifier: Apache-2.0
"""Read fixed device-tree fields using an already authorized Android Debug Bridge. No root or writes."""
import subprocess as sp,re,hashlib,datetime,json,sys
from pathlib import Path
def ck(q,why):
 if not q:raise ValueError(why)
def sh(script):
 query=sp.run(['adb.exe','-d','shell',script],capture_output=True,timeout=50)
 ck(query.returncode==0,'Android shell or cable unavailable')
 return query.stdout.decode('utf8').replace('\r','').strip()
def read():
 # Public driver binding metadata only. USB peripherals and interfaces are excluded.
 android=sh('id -u;getprop ro.product.model;getprop ro.bootloader;getprop ro.build.version.release;getprop sys.boot_completed;uname -m;cat /sys/devices/system/cpu/online').splitlines()
 ck(android==['2000','SM-G5309W','G5309WKEU1AOI1','11','1','armv7l','0-3'],'Only the verified HW1 baseline')
 info=sh("""for bus in i2c spi spmi platform slimbus; do
  for d in /sys/bus/$bus/devices/*; do
    [ -L "$d/driver" ] && [ -r "$d/uevent" ] || continue
    echo CTC_ROW=$bus
    grep -E '^(DRIVER|OF_FULLNAME|OF_COMPATIBLE_[0-9]+)=' "$d/uevent"
  done
 done
 echo CTC_END""")
 ck(info.endswith('CTC_END'),'truncated sysfs')
 rows=[]
 for record in info[:-7].split('CTC_ROW=')[1:]:
  bus,*raw=record.strip().splitlines()
  kv=dict(i.split('=',1) for i in raw if '=' in i)
  atoms=[v for k,v in kv.items() if k.startswith('OF_COMPATIBLE_')]
  if not ('DRIVER' in kv and 'OF_FULLNAME' in kv and atoms):continue
  node=kv['OF_FULLNAME']
  ck(bus in ['i2c','spi','spmi','platform','slimbus'] and node.startswith('/') and all(len(v)<240 and v.isascii() and v.isprintable() and not any(c in v for c in '<>\\"') for v in kv.values()),'static identifiers only')
  rows.append({'bus':bus,'node':node,'bound':kv['DRIVER'],'ids':atoms})
 ck(len(rows)>=40 and len(rows)<550,'incomplete rows')
 return sorted(rows,key=lambda q:(q['node'],q['bound'],q['bus']))
def main(out):
 first=read()
 ck(first==read(),'inconsistent samples')
 data={'device':'SM-G5309W Rev11 G5309WKEU1AOI1','scope':'Android 11 HW1 public driver bindings read twice under uid 2000','at':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec='seconds'),'rows':first}
 with out.open('x',encoding='utf8',newline='\n') as f:json.dump(data,f,indent=2,ensure_ascii=False,sort_keys=True);f.write('\n')
 from collections import Counter
 print(len(first),Counter(x['bus'] for x in first))
if __name__=='__main__':main(Path(sys.argv[1]))
