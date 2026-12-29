"""Verify the AArch64 lab build by reading its own DTB, object files and command transcripts."""
import hashlib,json,os,re,struct,sys,subprocess as sp
from pathlib import Path
lab=Path(os.environ['LAB'])
d=lab/'mainline-rev11'
tree=d/'tree'
out=d/'out'
boot=out/'arch/arm64/boot'
dtb=boot/'dts/qcom/msm8916-samsung-fortunaltectc.dtb'
def sha(b):return hashlib.sha256(b).hexdigest()
def dt(n,k,t='x'):
    s=sp.check_output(['fdtget','-t',t,dtb,n,k],text=True).strip()
    if t=='s':return s
    return [int(i,16) for i in s.split()]
def link(n):return dt(n,'phandle')[0]
def s(n,k):return dt(n,k,'s')
def verify_log(log):
    data=json.loads((d/'panel-data.json').read_text())
    rows=log.read_text(errors='replace').splitlines()
    evidence={}
    for group in ('on','off'):
        b=bytearray()
        total=0
        for l in rows:
            m=re.fullmatch(rf'{group} ([0-9a-f]{{2}}) (\d+) ([0-9a-f]+)',l)
            if not m:continue
            payload=bytes.fromhex(m[3])
            b.extend(struct.pack('>5BH',int(m[1],16),1,0,0,int(m[2]),len(payload)))
            b.extend(payload);total+=1
        assert len(b)==data[group]['byte_count'] and sha(b)==data[group]['sha256']
        evidence[group]={'records':total,'bytes':len(b),'repacked_sha256':sha(b)}
    curve=[]
    for l in rows:
        m=re.fullmatch(r'brightness (\d+) (\d+)',l)
        if m:
            assert int(m[1])==len(curve)
            curve.append(int(m[2]))
    assert curve==data['brightness']
    assert 'PANEL_SEQUENCE_OK on=26 off=2 errors=28 brightness=256' in rows
    evidence['monotone_256']=curve==sorted(curve) and len(curve)==256
    evidence['error_stop_cases']=28
    evidence['curve_sha256']=sha(bytes(curve))
    return evidence
def main():
    result={'scope':'offline arm64 only; no physical panel, sensors or bootloader tested'}
    assert dt('/','qcom,board-id')==[0xce08ff01,11] and dt('/','qcom,msm-id')==[206,0]
    assert dt('/memory@80000000','reg')==[0,0x80000000,0,0x20000000,0,0xa0000000,0,0x20000000]
    io=link('/soc@0/pinctrl@1000000')
    mdss='/soc@0/display-subsystem@1a00000'
    dsi=mdss+'/dsi@1a98000'
    panel=dsi+'/panel@0'
    assert all(s(p,'status')=='okay' for p in [mdss,dsi,mdss+'/phy@1a98300'])
    assert s(panel,'compatible')=='samsung,fortunaltectc-hx8389c'
    assert dt(panel,'reset-gpios')==[io,25,1] and dt(panel,'enable-gpios')==[io,102,0]
    assert dt(panel,'backlight-enable-gpios')==[io,98,0]
    ldo='/remoteproc/smd-edge/rpm-requests/regulators/l'
    assert dt(panel,'vddio-supply')==[link(ldo+'6')]
    outgoing=dsi+'/ports/port@1/endpoint'
    incoming=panel+'/port/endpoint'
    assert dt(outgoing,'remote-endpoint')==[link(incoming)]
    assert dt(incoming,'remote-endpoint')==[link(outgoing)]
    assert dt(outgoing,'data-lanes')==[0,1]
    result['display']={'compatible':s(panel,'compatible'),'endpoint_pair':True,'lcd_enable':102,
        'reset':25,'backlight':98,'vddio':'pm8916_l6','lanes':[0,1],'pixel_clock_hz':574*976*60}
    st='/soc@0/i2c@78b6000/accelerometer@1d'
    assert s(st,'compatible')=='st,k2hh' and s(st,'status')=='okay'
    assert dt(st,'reg')==[29] and dt(st,'interrupts-extended')==[io,115,4]
    assert dt(st,'vdd-supply')==[link(ldo+'17')] and dt(st,'vddio-supply')==[link(ldo+'5')]
    assert s(st,'mount-matrix').split()==['-1','0','0','0','1','0','0','0','1']
    assert all(s(n,'status')=='okay' for n in (st.rsplit('/',1)[0],'/soc@0/i2c@78b9000'))
    ac=(tree/'drivers/iio/accel/st_accel_core.c').read_text()
    chip=ac[ac.rindex('.wai = 0x41,',0,ac.index('[2] = K2HH_ACCEL_DEV_NAME,')):].split('.bootime =',1)[0]
    for item in ['.addr = 0x20','.mask = 0x70','.addr = 0x23','.mask = 0x30','IIO_G_TO_M_S_2(61)',
                 'IIO_G_TO_M_S_2(122)','IIO_G_TO_M_S_2(244)']:assert item in chip,item
    result['accelerometer']={'compatible':s(st,'compatible'),'who_am_i':'0x41','IRQ':115,
        'reg':'0x1d','vdd':'pm8916_l17','vddio':'pm8916_l5','matrix':s(st,'mount-matrix').split(),
        'raw_micro_g_per_lsb':[61,122,244]}
    touch='/soc@0/i2c@78b9000/touchscreen@20'
    assert s(touch,'compatible')=='zinitix,bt541' and dt(touch,'reg')==[32]
    assert dt(touch,'interrupts-extended')==[io,13,2]
    assert dt(touch,'touchscreen-size-x')==[540] and dt(touch,'touchscreen-size-y')==[960]
    result['touch']={'compatible':s(touch,'compatible'),'IRQ':13,'reg':'0x20','size':[540,960]}
    result['dtb_sha256']=sha(dtb.read_bytes())
    result['host']=verify_log(d/'results.host')
    result['arm64_user']=verify_log(d/'results.arm64')
    assert result['host']==result['arm64_user']
    objects=['drivers/gpu/drm/panel/panel-samsung-ctc-rev11.o','drivers/iio/accel/st_accel_core.o','drivers/iio/accel/st_accel_i2c.o']
    result['objects']={}
    for name in objects:
        b=(out/name).read_bytes()
        assert b[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',b,18)[0]==183
        result['objects'][name]=sha(b)
    if '--objects' in sys.argv:
        print('Partial verification: DTB, AArch64 objects, host and ARM64 command sink passed')
        return
    import gzip
    image=(boot/'Image').read_bytes()
    gz=(boot/'Image.gz').read_bytes()
    assert image[56:60]==b'ARM\x64' and gzip.decompress(gz)==image
    assert b'CTC_I2C_MOCK' not in image
    mock=(d/'mock-Image.gz').read_bytes()
    assert b'CTC_I2C_MOCK' in gzip.decompress(mock)
    mock_log=(lab/'logs/rev11-kernel-mock.log').read_text(errors='replace').splitlines()
    expect=['CTC_I2C_MOCK ID=0x41 accepted, ID=0x34 rejected, invalid writes=0',
            'IIO_K2HH samples=16384,-8192,4096 scales=0.000598 0.001196 0.002392',
            'IIO_K2HH raw=3 scale=3 rate=100 PASS','RESULT PASS']
    assert all(l in mock_log for l in expect)
    result['separate_test_image']={'sha256':sha(mock),'signals':expect}
    for rule in ('CONFIG_NETFILTER_XT_MATCH_QUOTA2=y','CONFIG_NETFILTER_XT_MATCH_QUOTA2_LOG=y'):
        assert rule in (out/'.config').read_text().splitlines()
    for string in ['samsung,fortunaltectc-hx8389c','st,k2hh','zinitix,bt541','ctc-rev11-lab']:
        assert string.encode() in image,string
    result['image']={'size':len(image),'sha256':sha(image),'gzip_size':len(gz),'gzip_sha256':sha(gz),'config_sha256':sha((out/'.config').read_bytes())}
    for n in ['arm32','arm64']:
        log=d/('virt-'+n+'-java/console.log')
        assert verify_log(log)==result['host']
        text=log.read_text(errors='replace')
        lines=[l for l in text.splitlines() if l.startswith(('GUEST ','NATIVE ','ANDROID read_only','ANDROID_ART ','REGISTERED ','PANEL_SEQUENCE_OK','QUOTA2 ','RESULT '))]
        for ip,size in [('ipv4',31),('ipv6',51)]:
            assert f'QUOTA2 arch={n[3:]} {ip} before=8192 after={8192-size} diff={size} removed=1' in lines
        assert 'CTC_I2C_MOCK' not in text
        assert 'RESULT PASS' in lines and text.count('REGISTERED /sys/bus/')==3
        assert len([l for l in lines if l.startswith('REGISTERED ') and l.endswith('=1')])==3
        assert 'bits='+n[3:]+' result=2096128 PASS' in text
        result[n]=lines
    (d/'board-check.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS DT, matching OEM sequences, monotone brightness, ARM64 objects and kernel, two QEMU runs')
if __name__=='__main__':main()

