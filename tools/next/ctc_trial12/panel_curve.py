# SPDX-License-Identifier: Apache-2.0
"""Reproduce the Android 12L C3.2 brightness curve check on the build host. No device I/O."""
from pathlib import Path
import hashlib, json, os, re, lzma, struct, subprocess as sp, sys, tempfile, zipfile
def check(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def matrix(zip_path,lab,out):
    check(os.getuid()!=0 and not out.exists() and out.resolve()==out,'new output folder')
    out.mkdir(mode=0o700)
    t=lab/'los19'
    light=t/'device/samsung/msm8916-common/light'
    svc=(light/'service.cpp').read_text()
    hal=(light/'Light.cpp').read_text()
    framework=(t/'frameworks/base/services/core/java/com/android/server/lights/LightsService.java').read_text()
    node='/sys/class/leds/lcd-backlight/'
    check(all(node+p in svc for p in ('brightness','max_brightness')) and 'uint32_t lcdMaxBrightness = 255;' in svc,'sysfs')
    check('color = 0xff000000 | (color << 16) | (color << 8) | color;' in framework,'framework gray value')
    check('DEFAULT_MAX_BRIGHTNESS = 255' in hal and 'if (mLcdBacklight.second != DEFAULT_MAX_BRIGHTNESS)' in hal,'scaling')
    with zip_path.open('rb') as f:
        check(hashlib.file_digest(f,'sha256').hexdigest()=='523294a9615f8aa2999a89fbf8b5da567fb2fb11fdc60ad24c6341a5bf0de666','C3')
    with zipfile.ZipFile(zip_path) as z:
        boot=z.read('boot.img')
        check(sha(boot)=='b8a6c993d0b52aa111c28e3d9046e170a8885d3e28900cc0e1f092b893c4aa64','release boot')
        numbers=struct.unpack_from('<10I',boot,8)
        kernel=boot[2048:2048+numbers[0]]
        check(sha(kernel)=='5b1215d3dedd46f994d40f74471d9e2a2a7285fba4a95083600abd445dff01bb','kernel')
        p=2048+sum((numbers[j]+2047)//2048*2048 for j in [0,2,4])
        dt=boot[p+2048:p+numbers[8]]
        check(sha(dt)=='73bd0f427dc8c937460ddbc4495eb1762d5a5c56c5b0b2d4466e53b6d87fb34b','Rev11')
        dts=sp.check_output(['dtc','-q','-q','-q','-I','dtb','-O','dts','-'],input=dt).decode()
        check(dts.count('qcom,mdss-dsi-panel-name =')==1 and '"HX8389C qhd video mode dsi panel"' in dts and
              'qcom,mdss-dsi-bl-pmic-control-type = "bl_ctrl_dcs";' in dts and 'qcom,mdss-dsi-bl-max-level = <0xff>;' in dts,'DCS')
        with tempfile.TemporaryDirectory(dir=out) as folder:
            path=Path(folder)/'system.img'
            import shutil
            with z.open('system.img') as src,path.open('xb') as f:shutil.copyfileobj(src,f,1024*1024)
            def file(rel):
                return sp.check_output(['debugfs','-R','cat /system/vendor/'+rel,path],stderr=sp.DEVNULL)
            names=['bin/hw/android.hardware.light@2.0-service.msm8916','etc/init/android.hardware.light@2.0-service.msm8916.rc','lib/hw/hwcomposer.msm8916.so','lib/hw/gralloc.msm8916.so']
            hashes={n:sha(file(n)) for n in names}
            check(all((node+p).encode() in file(names[0]) for p in ('brightness','max_brightness')),'binary paths')
    image=lzma.LZMADecompressor().decompress(kernel[kernel.rfind(b'\xfd7zXZ\x00'):],max_length=24*1024**2)
    check(sha(image)=='fe5049b8a23705e52c87ecf649782677ea22fda3b644c7f66b84818a61234d72','actual uncompressed C3 kernel')
    raw=(lab.parent/'kernel115/drivers/video/msm/mdss/mdss_hx8389c_qHD_dsi_panel.c').read_bytes()
    check(sha(raw)=='9542a76f0f76b8cd168f2de4f069b9783303a5350100455ee8a4c650ae06bcdd','panel input')
    overlay=lab/'ctc12r2/archive01/kernel-r2/brightness.patch'
    with tempfile.TemporaryDirectory(dir=out) as folder:
        path=Path(folder)/'panel.c'
        path.write_bytes(raw)
        sp.run(['patch','-s','--batch','--fuzz=0','-i',overlay,path],cwd=folder,check=True)
        fixed=path.read_bytes()
    check(sha(fixed)=='a6683c536e3a7743ac162f184051d98c8d2db5e79e3ecd88d8f30e40e3742007','applied panel patch')
    driver=re.search(r'static unsigned char get_brightness_mapped\(int bl_level\)\s*\{.*?return backlightlevel;\s*}',fixed.decode(),re.S)[0]
    rgb=re.search(r'static uint32_t rgbToBrightness\(const LightState& state\) \{(.*?)\n}',hal,re.S)[1].replace('state.color','packed')
    program='#include <stdint.h>\n#include <stdio.h>\nstatic uint32_t gray(uint32_t packed){'+rgb+'\n}\n'+driver+"""
int main(void) {
    for (uint32_t i=0;i<256;++i) {
        uint32_t color=0xff000000u|(i<<16)|(i<<8)|i;
        uint32_t level=gray(color);
        if(level!=i)return 1;
        if(putchar(get_brightness_mapped(level))==EOF)return 2;
    }
    return fflush(stdout)!=0;
}
"""
    (out/'matrix.c').write_text(program)
    for compiler,binname,args in [('gcc','host',[]),('arm-linux-gnueabi-gcc','matrix-arm',['-static','-march=armv7-a'])]:
        sp.run([compiler,'-O2','-std=gnu11','-Wall','-Wextra','-Werror','-s',*args,'matrix.c','-o',binname],cwd=out,check=True)
    result=sp.check_output([out/'host'])
    check(result==sp.check_output(['qemu-arm-static',out/'matrix-arm']),'host / arm arithmetic')
    check(len(result)==256 and result==bytes(sorted(result)) and (result[0],result[1],result[83],result[102],result[224],result[255])==(0,7,68,83,220,255),'DCS table')
    check(image.count(result)==1,'independent lookup in compiled kernel')
    info={'platform':'SM-G5309W Rev11','kernel_table_offset':image.index(result),'kernel_image_sha256':sha(image),'table':list(result),
        'driver_source_after':sha(fixed),'light_source':sha(hal.encode()),'framework_source':sha(framework.encode()),
        'service_source':sha(svc.encode()),'hal_binary_paths':node,'panel':'HX8389C qhd video mode dsi panel',
        'brightness_control':'bl_ctrl_dcs','vendor_files':hashes,'unchanged_rc_vs_HW1':hashes[names[1]]=='eeb18ba2ca8b85b930516820128ed67baf8c90335fe5be5c8a13aab3572d54e3',
        'table_sha256':sha(result),'arm_program_sha256':sha((out/'matrix-arm').read_bytes()),'host_arm_same':True,
        'default_backlight':102,'default_dcs_value':result[102],'physical_display_test_on_C3':False,
        'scope':'Static HAL path, source formulas and kernel table. Does not measure light, DSI traffic, initialization or screen visibility.'}
    (out/'offline.json').write_text(json.dumps(info,ensure_ascii=False,indent=2,sort_keys=True)+'\n')
    print('PASS',len(result),sha(result),image.index(result))
if __name__=='__main__':matrix(*map(Path,sys.argv[1:]))
