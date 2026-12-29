"""Extract the CTC Rev11 panel recipe from the two original local DT inputs.

Only display commands and timing fields are exported. No memory reads from
hardware and no I/O on a physical device.
"""
from pathlib import Path
import json,os,re,struct,subprocess as sp,hashlib
lab=Path(os.environ['LAB'])
board=lab/'mainline-rev11'
sha=lambda data:hashlib.sha256(data).hexdigest()
def decompile(image):
    return sp.check_output(['dtc','-q','-q','-q','-I','dtb','-O','dts','-'],input=image).decode()
def named(s,key):
    return re.search(r'^\s*'+re.escape(key)+r' = (.*?);',s,re.M)[1]
def array(s,key):
    v=named(s,key)
    if v[0]=='[':return bytes.fromhex(v[1:-1])
    assert v[0]=='<' and v[-1]=='>',v[:100]
    return b''.join(int(n,0).to_bytes(4,'big') for n in v[1:-1].split())
def cells(s,key):
    v=array(s,key)
    return list(struct.unpack('>%dI'%(len(v)//4),v))
def parse(d):
    parts=[]
    while d:
        fmt,last,ch,ack,delay,count=struct.unpack('>5BH',d[:7])
        assert (last,ch,ack)==(1,0,0) and 0<count<=64 and len(d)>=7+count
        tx=d[7:7+count]
        assert fmt in [0x39,0x05] and (fmt!=0x05 or (count==2 and tx[1]==0))
        parts.append({'type':fmt,'delay_ms':delay,'data':tx.hex()})
        d=d[7+count:]
    return parts
def row(values):
    return ', '.join('0x%02x'%i for i in values)
def generate():
    raw=Path(os.environ['WORK'])/'work/kernel/msm8916-sec-fortunactc-r11.dtb'
    oem=raw.read_bytes()
    working=(lab/'los19/device/samsung/fortunaltectc/prebuilt/dt.img').read_bytes()
    assert sha(oem)=='5f0ec201c8e027372cf4eef7edab164f4c939c7b2d97c25f6645c48876862939'
    assert sha(working)=='76f92de7d50d0b707777a232f7f1a4eb0df7eaaee2261b27faf8b21f0fa93baa'
    a,b=decompile(oem),decompile(working[2048:])
    purpose="HX8389C qhd video mode dsi panel"
    p='qcom,mdss-dsi-'
    assert all(named(s,p+'panel-name')=='"'+purpose+'"' for s in (a,b))
    data={'oem_sha256':sha(oem),'r112_qcdt':sha(working),'panel':purpose,'dsi':{}}
    for k in ['panel-width','panel-height','bpp','panel-framerate','h-front-porch','h-back-porch',
      'h-pulse-width','v-front-porch','v-back-porch','v-pulse-width','panel-timings','reset-sequence',
      'on-command-state','off-command-state','traffic-mode']:
        assert named(a,p+k)==named(b,p+k),k
        data['dsi'][k]=named(a,p+k)
    for key in ['lane-0-state','lane-1-state']:
        assert all(p+key+';' in s for s in (a,b))
    assert 'qcom,mdss-force-clk-lane-hs;' in a and 'qcom,mdss-dsi-tx-eot-append;' not in a
    assert cells(a,p+'reset-sequence')==[1,10,0,2,1,80]
    assert [cells(a,p+k)[0] for k in ('panel-width','panel-height','bpp','panel-framerate','h-front-porch',
         'h-back-porch','h-pulse-width','v-front-porch','v-back-porch','v-pulse-width')]==[540,960,24,60,10,10,14,9,5,2]
    for label,k1,k2,number in [
      ('reset','panel-extra-power-gpio2','platform-reset-gpio',25),
      ('lcd_enable','panel-extra-power-gpio1','platform-enable-gpio',102),
      ('backlight_enable','panel-backlight-tft-gpio2','platform-bklight-en-gpio',98)]:
        assert cells(a,'samsung,'+k1)[1]==cells(b,'qcom,'+k2)[1]==number
        data[label]=number
    result=['/* SPDX-License-Identifier: GPL-2.0-only */',
      '/* Generated from the matching CTC Rev11 panel data. Do not edit. */']
    for label in ('on','off'):
        raw=array(a,p+label+'-command')
        assert raw==array(b,p+label+'-command')
        cmds=parse(raw)
        assert len(cmds)==(26 if label=='on' else 2)
        data[label]={'commands':cmds,'byte_count':len(raw),'sha256':sha(raw)}
        result.append('static const struct ctc_step ctc_'+label+'[] = {')
        for item in cmds:
            v=bytes.fromhex(item['data'])
            result.append('\t{ 0x%02x, %d, %d, { %s } },'%(item['type'],item['delay_ms'],len(v),row(v)))
        result.append('};')
    # Preserve the populated R11.2 brightness entries. Its switch sends
    # unlisted inputs 83 and 224 to the default (29); interpolate these two
    # holes only in the new research driver, never edit the archived kernel.
    c=(lab.parent/'kernel11b/drivers/video/msm/mdss/mdss_hx8389c_qHD_dsi_panel.c').read_text()
    func=c.split('unsigned char get_brightness_mapped(int bl_level)',1)[1].split('return backlightlevel;',1)[0]
    lut=[None]*256
    for lo,hi,value in re.findall(r'case\s+(\d+)\s*(?:\.\.\.\s*(\d+))?\s*:\s*backlightlevel\s*=\s*(\d+)',func):
        for i in range(int(lo),int(hi or lo)+1):
            assert lut[i] is None
            lut[i]=int(value)
    assert [i for i,v in enumerate(lut) if v is None]==[83,224]
    assert re.search(r'default:\s*backlightlevel\s*=\s*29',func)
    data['r112_brightness_gaps']={}
    for i in [83,224]:
        lut[i]=(lut[i-1]+lut[i+1]+1)//2
        data['r112_brightness_gaps'][i]={'old_default':29,'new':lut[i]}
    assert None not in lut and list(sorted(lut))==lut and lut[0]==0 and lut[-1]==255,[(i,v) for i,v in enumerate(lut) if i and v<lut[i-1]]
    data['brightness']=lut
    result.append('static const unsigned char ctc_brightness[256] = {')
    for i in range(0,256,16):result.append('\t'+row(lut[i:i+16])+',')
    result.append('};')
    (board/'ctc-data.h').write_text('\n'.join(result)+'\n')
    (board/'panel-data.json').write_text(json.dumps(data,indent=2)+'\n')
    print('Identical OEM/R11.2 commands',[(k,len(data[k]['commands']),data[k]['byte_count']) for k in ('on','off')])
    print('Brightness 256 levels',sha(bytes(lut)),'pixel clock',574*976*60)
if __name__=='__main__':generate()

