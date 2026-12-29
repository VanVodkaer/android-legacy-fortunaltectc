#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Cross-check two local kernel builds. No sysfs, host drivers, device or network access."""
import argparse,hashlib,json,os,shlex,shutil,struct,subprocess as sp
from pathlib import Path
here=Path(__file__).resolve().parent
isp='drivers/media/platform/msm/camera_v2/isp/msm_isp_util'
mdp='drivers/video/msm/mdss/mdss_'
v4='drivers/media/v4l2-core/v4l2-compat-ioctl32'
commands=('VFE_REG_CFG ISP_REQUEST_BUF ISP_ENQUEUE_BUF ISP_RELEASE_BUF ISP_REQUEST_STREAM ISP_CFG_STREAM ISP_RELEASE_STREAM ISP_INPUT_CFG ISP_SET_SRC_STATE ISP_REQUEST_STATS_STREAM ISP_CFG_STATS_STREAM ISP_RELEASE_STATS_STREAM ISP_REG_UPDATE_CMD ISP_UPDATE_STREAM VFE_REG_LIST_CFG ISP_BUF_DONE').split()
def check(v,m):
    if not v:raise RuntimeError(str(m))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def section(b,structname,fields,rename=None):
    name=rename or structname
    b[name]='sizeof(struct '+structname+')'
    for f in fields.split():b[name+'.'+f]='offsetof(struct '+structname+', '+f+')'
def kernel_layouts(part,bits,extended):
    vals={}
    is64=bits==64
    if part=='isp':
        name='msm_isp_event_data'
        section(vals,name+('32' if is64 else ''),'timestamp mono_timestamp input_intf frame_id u u.stats.stats_mask u.stats.stats_buf_idxs u.buf_done.session_id u.buf_done.stream_id u.buf_done.handle u.buf_done.output_format u.buf_done.buf_idx is_skip_pproc',name)
        section(vals,'msm_vfe_input_cfg','d d.pix_cfg.camif_cfg d.pix_cfg.input_mux d.pix_cfg.pixel_pattern d.pix_cfg.input_format input_src input_pix_clk')
        section(vals,'ctc_vfe_input56','camif input_mux pixel_pattern input_format input_src input_pix_clk')
        vals['CTC_ISP_INPUT_CFG56']='CTC_ISP_INPUT_CFG56'
        for n in commands:
            cmd='VIDIOC_MSM_'+n
            vals[cmd]=cmd
        if is64:
            vals['VIDIOC_MSM_VFE_REG_CFG']='VIDIOC_MSM_VFE_REG_CFG_COMPAT'
            if extended:
                vals['VIDIOC_MSM_VFE_REG_LIST_CFG']='CTC_ISP_LIST32'
                vals['VIDIOC_MSM_ISP_ENQUEUE_BUF']='CTC_ISP_ENQUEUE32'
        for name,alias,fields in (
           ('msm_vfe_cfg_cmd2','msm_vfe_cfg_cmd2_32','num_cfg cmd_len frame_id cfg_data cfg_cmd'),
           ('msm_vfe_cfg_cmd_list','ctc_vfe_list32','cfg_cmd next next_size'),
           ('msm_isp_qbuf_info','ctc_isp_qbuf32','handle buf_idx buffer dirty_buf'),
           ('v4l2_buffer','ctc_isp_buf32','index type bytesused flags field timestamp timecode sequence memory m length reserved2 reserved'),
           ('v4l2_plane','ctc_isp_plane32','bytesused length m data_offset reserved')):
            if is64 and not extended:
                if name=='msm_vfe_cfg_cmd2':fields=fields.replace('frame_id','')
                else:alias=name
            section(vals,alias if is64 else name,fields,name)
        if not is64:
            section(vals,'v4l2_event','type u pending sequence timestamp id reserved')
            vals['VIDIOC_DQEVENT']='VIDIOC_DQEVENT'
        vals['native_event']='sizeof(struct msm_isp_event_data)'
        vals['native_buf']='sizeof(struct v4l2_buffer)'
        vals['native_plane']='sizeof(struct v4l2_plane)'
        vals['native_cfg']='sizeof(struct msm_vfe_cfg_cmd2)'
        vals['native_list']='sizeof(struct msm_vfe_cfg_cmd_list)'
        vals['native_queue']='sizeof(struct msm_isp_qbuf_info)'
        vals['native_ptr']='sizeof(void *)'
    if part=='v4':
        section(vals,'v4l2_event32','type u pending sequence timestamp id reserved','v4l2_event')
        vals['VIDIOC_DQEVENT']='VIDIOC_DQEVENT32'
    if part=='mdp':
        suffix='32' if is64 else ''
        section(vals,'mdp_overlay'+suffix,'src src_rect dst_rect z_order is_fg alpha blend_op transp_mask flags pipe_type id priority user_data bg_color horz_deci vert_deci overlay_pp_cfg scale','mdp_overlay')
        section(vals,'mdp_display_commit','flags wait_for_finish var roi')
        overlay='ctc_mdp_overlay'+suffix+'_r'
        commit='ctc_mdp_commit'+suffix+'_r'
        section(vals,overlay,'legacy color_space','overlay_r')
        section(vals,commit,'single right_roi','commit_r')
        for name,n,direc,t in [('OVERLAY_SET',135,'WR',overlay),('OVERLAY_GET',140,'R',overlay),('DISPLAY_COMMIT',164,'W',commit)]:
            cmd='MSMFB_'+name
            vals[cmd]=cmd+(suffix if name!='DISPLAY_COMMIT' else '')
            vals[cmd+'_r']='_IO'+direc+'(MSMFB_IOCTL_MAGIC,'+str(n)+',struct '+t+')'
        vals['native_overlay']='sizeof(struct mdp_overlay)'
    return vals
class Kit:
    def __init__(self,bits,kout,cc,prefix,res):
        self.bits,self.out,self.cc,self.prefix,self.res=bits,kout.resolve(strict=True),Path(cc).absolute(),str(prefix),res
        self.env={**os.environ,'PATH':str(Path(prefix).parent)+':'+str(Path(cc).parent)+':'+os.environ['PATH'],'LC_ALL':'C'}
    def run(self,args,stem):
        with (self.res/(stem+'.log')).open('ab') as log:
            r=sp.run(args,cwd=self.out,env=self.env,stdout=sp.PIPE,stderr=log,timeout=120)
        check(r.returncode==0,(stem,'failed',r.returncode,'see local .log'))
        return r.stdout
    def unit(self,part,extended,extra=''):
        unit={'isp':isp,'mdp':mdp+('compat_utils' if self.bits==64 else 'fb'),'v4':v4}[part]
        return self.measure(unit,part,kernel_layouts(part,self.bits,extended),extra)
    def measure(self,unit,part,vals,extra=''):
        check(part in ('isp','mdp','v4','codec','ion','vidc','msmion','kgsl','pcm','mixer','event','sync','ashmem','k2hh','gp2a','touch','fb','usb','wifi'),'measurement kind')
        rel=Path(unit)
        cmd=(self.out/rel.parent/('.'+rel.name+'.o.cmd')).read_text().splitlines()[0]
        a=shlex.split(cmd.split(' := ',1)[1])
        check(Path(a[0]).resolve()==self.cc.resolve(),('Compiler mismatch',a[0]))
        check(a[-1]=='../tree/'+unit+'.c' and a[-4:-2]==['-c','-o'],a[-4:])
        flags=[s for s in a[1:-4] if not s.startswith('-Wp,-MD,')]
        check(all(x.startswith(('-f','-D','-I','-i','-O','-W','-g','-m','-U','-nostdinc','-pipe','-std=','/','../','include/','arch/','-p','-s')) and not x.startswith(('-fplugin','-include-pch','-specs','-save-temps','-Wp,','-Wa,','-Wl,','-fdump')) for x in flags),[x for x in flags if not x.startswith(('-','/','../'))])
        pref=part+str(self.bits)
        tmp=self.res/(pref+'.c');obj=self.res/(pref+'.o')
        src=(self.out/a[-1]).resolve(strict=True)
        code='#include "'+str(src)+'"\n'
        if part=='isp' and self.bits==64:code+='#include "'+str(src.parent/'ctc_rev11_compat.h')+'"\n'
        code+='const unsigned int ctc_layout[] __attribute__((used,section(".ctc_layout"))) = {\n' + ''.join('  (unsigned int)('+s+'),\n' for s in vals.values())+'};\n'+extra
        tmp.write_text(code)
        self.run([str(self.cc)]+flags+['-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables','-ffunction-sections','-fdata-sections','-g0','-c','-o',str(obj),str(tmp)],pref)
        b=self.res/(pref+'.bin')
        self.run([self.prefix+'objcopy','-j','.ctc_layout','-O','binary',str(obj),str(b)],pref)
        numbers=struct.unpack('<'+'I'*len(vals),b.read_bytes())
        return dict(zip(vals,numbers))
    def execute(self,part):
        pref=part+str(self.bits)
        obj=self.res/(pref+'.o');elf=self.res/(pref+'.elf')
        stub=self.res/('stub'+str(self.bits)+'.o')
        common=['-O2','-fno-builtin','-nostdlib','-ffreestanding','-fno-stack-protector','-fno-unwind-tables','-fno-asynchronous-unwind-tables','-fno-pic']
        arch=['-marm','-march=armv7-a','-msoft-float'] if self.bits==32 else ['-mgeneral-regs-only']
        self.run([str(self.cc)]+common+arch+['-c',str(here/'stub.c'),'-o',str(stub)],pref)
        if part=='mdp':
            selected=self.res/(pref+'.functions.o')
            self.run([self.prefix+'objcopy','-j','.text.ctc_*','-j','.text.__do_compat_ioctl_nr*','-j','.rodata.__do_compat_ioctl_nr*','-j','.ARM.attributes',str(obj),str(selected)],pref)
            obj=selected
        linker=self.prefix+'ld'
        if part in ('fb','ion','codec','event','mixer'):
            linker=str(Path(self.cc).parent/('arm-linux-androideabi-ld.bfd' if self.bits==32 else 'aarch64-linux-android-ld.bfd'))
        self.run([linker,'--gc-sections','-static','-e','_start',str(stub),str(obj),'-o',str(elf)],pref)
        qemu='qemu-'+('arm' if self.bits==32 else 'aarch64')+'-static'
        payload=self.run([qemu,str(elf)],pref)
        check(payload and len(payload)<=1048576,'bad vector size')
        (self.res/(pref+'.vector')).write_bytes(payload)
        return payload
def main():
    top=Path(os.environ.get('TOP','.')).absolute()
    lab=Path(os.environ.get('LAB',top/'lab'))
    p=argparse.ArgumentParser()
    p.add_argument('result',type=Path)
    p.add_argument('--arm-out',type=Path,default=top/'build/r115/primary05/out')
    p.add_argument('--a64-out',type=Path,default=lab/'native64/out04')
    p.add_argument('--arm-prefix',default=str(top/'toolchain/bin/arm-linux-androideabi-'))
    p.add_argument('--a64-prefix',default=str(lab/'arm64/cross-bin/aarch64-linux-androidkernel-'))
    p.add_argument('--arm-cc',default=str(top/'toolchain/bin/arm-linux-androideabi-gcc-4.9.x'))
    p.add_argument('--a64-cc',default=str(lab/'los19/prebuilts/gcc/linux-x86/aarch64/aarch64-linux-android-4.9/bin/real-aarch64-linux-android-gcc'))
    p.add_argument('--before',action='store_true')
    p.add_argument('--run',action='store_true')
    a=p.parse_args()
    dest=a.result.absolute()
    dest.mkdir(parents=True,exist_ok=False)
    res={};vectors={}
    for bits,o,c,f in ((32,a.arm_out,a.arm_cc,a.arm_prefix),(64,a.a64_out,a.a64_cc,a.a64_prefix)):
        kit=Kit(bits,o,c,f,dest)
        vals={}
        for part in (['isp','mdp'] if bits==32 else ['isp','mdp','v4']):
            run=a.run and part!='v4'
            extra=(here/(part+'.c')).read_text() if run else ''
            vals.update(kit.unit(part,not a.before,extra))
            if run:
                v=kit.execute(part)
                if part in vectors:check(vectors[part]==v,part+' output mismatch')
                vectors[part]=v
        res[bits]=vals
    A,B=res.values()
    keys=sorted(k for k in A.keys() | B.keys() if not k.startswith('native_'))
    diffs={k:[A.get(k),B.get(k)] for k in keys if A.get(k)!=B.get(k)}
    pack={'values':res,'compared':len(keys),'equal':len(keys)-len(diffs),'different':diffs,
          'vectors':{k:{'sha256':hashlib.sha256(v).hexdigest(),'bytes':len(v)} for k,v in vectors.items()},
          'configs':{32:sha(a.arm_out/'.config'),64:sha(a.a64_out/'.config')}}
    (dest/'abi.json').write_text(json.dumps(pack,sort_keys=True,indent=2)+'\n')
    print('Field and command matches',pack['equal'],'of',len(keys),'. Vectors:',list(vectors))
    if diffs:print('Differences',', '.join(diffs))
    if not a.before:check(not diffs,'ABI differs')
if __name__=='__main__':main()
