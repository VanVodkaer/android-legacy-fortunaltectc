import re, pathlib, struct
a=pathlib.Path("kernel28r.txt").read_text().splitlines()
expected={int(v,16):k[8:] for row in a for k,v in [row.split()] if k.startswith('command_')}
total=0
for elf in sorted(pathlib.Path('.').glob('*.so')):
 data=elf.read_bytes(); print(elf)
 assert data[:6]==b"\x7fELF\x01\x01"
 hdr=struct.unpack_from("<16sHHIIIIIHHHHHH",data,0)
 sections=[struct.unpack_from("<IIIIIIIIII",data,hdr[6]+i*hdr[11]) for i in range(hdr[12])]
 def off(va):
  s=next(v for v in sections if v[1]==1 and v[3]<=va<v[3]+v[5])
  return s[4]+va-s[3]
 lines=pathlib.Path(str(elf)+'.text.txt').read_text().splitlines()
 for i,l in enumerate(lines):
  if '<ioctl@plt>' not in l: continue
  if elf.name=='libmmcamera_interface.so' and not 0x6bc0 <= int(l.split(':')[0],16) < 0x83cc:continue
  addr=None
  for j in reversed(range(i-8,i)):
   m=re.search(r'ldr(?:\.w)?\s+r1, \[pc, #\d+\]\s+; \(?([a-f0-9]+) ',lines[j])
   if m:addr=int(m[1],16);break
  if addr is not None:
   cmd=struct.unpack_from('<I',data,off(addr))[0]
   assert cmd in expected,(elf,hex(addr),hex(cmd))
   total+=1
   print('  call=%s  lit=%04x cmd=%08x %s'%(l.strip().split(':')[0],addr,cmd,expected.get(cmd,'-')))
  else: print('  call=%s unknown'%l.strip().split(':')[0])

assert total==28,total
