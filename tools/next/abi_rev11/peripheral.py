# SPDX-License-Identifier: GPL-2.0-only
"""Compile wire layout measurements against the original 3.10 driver translation units, offline."""
import sys,json,os
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from abi import check,sha,Kit
from media import matrix as media_matrix
def matrix(part,bits,io1=False):
    if part in ('ion','codec','vidc'):return media_matrix(part,bits)
    compat=bits==64
    values={}
    def struct(name,fields,suffix='32'):
        obj='struct '+name
        if compat:
            if suffix.startswith('+'): obj='struct '+suffix[1:]
            else:obj+=suffix
        values[name+'.size']='sizeof('+obj+')'
        for f in fields.split():
            values[name+'.'+f+'.pos']='__builtin_offsetof('+obj+','+f+')'
            values[name+'.'+f+'.bytes']='sizeof((('+obj+'*)0)->'+f+')'
    def const(prefix,names='',suffix='',before=''):
        for n in names.split():
            k=prefix+n
            values[k]=before+k+suffix if compat else k
    if part=='msmion':
        unit='drivers/staging/android/ion/msm/'+('compat_msm_ion' if compat else 'msm_ion')
        const('ION_IOC_','CLEAN_CACHES INV_CACHES CLEAN_INV_CACHES PREFETCH DRAIN',before='COMPAT_')
        struct('ion_flush_data','handle fd vaddr offset length','+compat_ion_flush_data')
        struct('ion_prefetch_data','heap_id len','+compat_ion_prefetch_data')
    elif part=='kgsl':
        unit='drivers/gpu/msm/kgsl'+('_compat' if compat else '')
        const('IOCTL_KGSL_','DEVICE_GETPROPERTY SETPROPERTY SUBMIT_COMMANDS RINGBUFFER_ISSUEIBCMDS CMDSTREAM_FREEMEMONTIMESTAMP CMDSTREAM_FREEMEMONTIMESTAMP_CTXTID MAP_USER_MEM SHAREDMEM_FLUSH_CACHE SHAREDMEM_FREE GPUMEM_ALLOC CFF_SYNCMEM TIMESTAMP_EVENT GPUMEM_ALLOC_ID GPUMEM_GET_INFO GPUMEM_SYNC_CACHE GPUMEM_SYNC_CACHE_BULK PERFCOUNTER_QUERY PERFCOUNTER_READ','_COMPAT')
        const('IOCTL_KGSL_','DEVICE_WAITTIMESTAMP_CTXTID DRAWCTXT_CREATE DRAWCTXT_DESTROY CMDSTREAM_READTIMESTAMP_CTXTID GPUMEM_FREE_ID')
        for l in (
            'ibdesc gpuaddr __pad sizedwords ctrl',
            'cmd_syncpoint type priv size',
            'devinfo device_id chip_id mmu_enabled gmem_gpubaseaddr gpu_id gmem_sizebytes',
            'shadowprop gpuaddr size flags',
            'device_constraint type context_id data size',
            'device_getproperty type value sizebytes',
            'submit_commands context_id flags cmdlist numcmds synclist numsyncs timestamp __pad',
            'ringbuffer_issueibcmds drawctxt_id ibdesc_addr numibs timestamp flags',
            'cmdstream_freememontimestamp gpuaddr type timestamp',
            'cmdstream_freememontimestamp_ctxtid context_id gpuaddr type timestamp',
            'map_user_mem fd gpuaddr len offset hostptr memtype flags',
            'sharedmem_free gpuaddr',
            'gpumem_alloc gpuaddr size flags',
            'cff_syncmem gpuaddr len __pad',
            'timestamp_event type timestamp context_id priv len',
            'gpumem_alloc_id id flags size mmapsize gpuaddr __pad',
            'gpumem_get_info gpuaddr id flags size mmapsize useraddr __pad',
            'gpumem_sync_cache gpuaddr id op offset length',
            'gpumem_sync_cache_bulk id_list count op __pad',
            'perfcounter_query groupid countables count max_counters __pad',
            'perfcounter_read reads count __pad'):
            key,fields=l.split(' ',1)
            struct('kgsl_'+key,fields,'_compat')
    elif part=='pcm':
        unit='sound/core/pcm_native'
        const('SNDRV_PCM_IOCTL_','HW_REFINE HW_PARAMS SW_PARAMS STATUS DELAY CHANNEL_INFO REWIND FORWARD WRITEI_FRAMES READI_FRAMES WRITEN_FRAMES READN_FRAMES SYNC_PTR','32')
        const('SNDRV_PCM_IOCTL_','INFO PREPARE RESET START DROP DRAIN PAUSE RESUME XRUN HW_FREE')
        struct('snd_pcm_hw_params','flags masks mres intervals ires rmask cmask info msbits rate_num rate_den fifo_size reserved')
        struct('snd_pcm_sw_params','tstamp_mode period_step sleep_min avail_min xfer_align start_threshold stop_threshold silence_threshold silence_size boundary reserved')
        struct('snd_pcm_channel_info','channel offset first step')
        struct('snd_pcm_status','state trigger_tstamp tstamp appl_ptr hw_ptr delay avail avail_max overrange suspended_state audio_tstamp reserved')
        struct('snd_xferi','result buf frames')
        struct('snd_xfern','result bufs frames')
        struct('snd_pcm_mmap_status','state hw_ptr tstamp suspended_state audio_tstamp')
        struct('snd_pcm_mmap_control','appl_ptr avail_min')
        struct('snd_pcm_sync_ptr','flags s s.status c c.control')
    elif part=='mixer':
        unit='sound/core/control'
        const('SNDRV_CTL_IOCTL_ELEM_','LIST INFO READ WRITE ADD REPLACE','32')
        const('SNDRV_CTL_IOCTL_','CARD_INFO ELEM_LOCK ELEM_UNLOCK ELEM_REMOVE SUBSCRIBE_EVENTS')
        struct('snd_ctl_elem_id','numid iface device subdevice name index','')
        struct('snd_ctl_elem_list','offset space used count pids reserved')
        struct('snd_ctl_elem_info','id type access count owner value value.integer value.integer64 value.enumerated reserved')
        struct('snd_ctl_elem_value','id value reserved')
        if io1:
            struct('snd_ctl_elem_info','dimen dimen.d dimen.d_ptr')
            struct('snd_ctl_elem_value','tstamp tstamp.tv_sec tstamp.tv_nsec')
    elif part=='event':
        unit='drivers/input/input-compat'
        const('EV','IOCGVERSION IOCGID IOCGRAB IOCGREP IOCSREP')
        const('','EV_KEY EV_ABS EV_REL EV_SYN SYN_REPORT SYN_DROPPED BTN_TOUCH ABS_MT_POSITION_X ABS_MT_POSITION_Y ABS_MT_TRACKING_ID KEY_HOME KEY_VOLUMEDOWN KEY_VOLUMEUP KEY_POWER')
        struct('input_id','bustype vendor product version','')
        struct('input_absinfo','value minimum maximum fuzz flat resolution','')
        struct('input_event','time time.tv_sec time.tv_usec type code value','_compat')
    elif part in ('k2hh','gp2a'):
        unit='drivers/sensors/'+('k2hh' if part=='k2hh' else 'gp2a002')
        const('','EV_REL REL_X REL_Y REL_Z REL_DIAL REL_MISC SYN_REPORT' if part=='k2hh' else 'EV_ABS ABS_DISTANCE SYN_REPORT')
    elif part=='touch':
        unit='drivers/input/touchscreen/zinitix/zinitix_bt541_ts'
        const('','EV_ABS SYN_REPORT BTN_TOUCH ABS_MT_POSITION_X ABS_MT_POSITION_Y ABS_MT_TRACKING_ID ABS_MT_WIDTH_MAJOR ABS_MT_WIDTH_MINOR ABS_MT_PRESSURE ABS_MT_TOUCH_MAJOR ABS_MT_TOUCH_MINOR TOUCH_POINT_MODE KEY_BACK')
    elif part=='sync':
        unit='drivers/staging/android/sync'
        const('SYNC_IOC_','WAIT MERGE FENCE_INFO')
        struct('sync_merge_data','fd2 name fence','')
        struct('sync_pt_info','len obj_name driver_name status timestamp_ns driver_data','')
        struct('sync_fence_info_data','len name status pt_info','')
    elif part=='ashmem':
        unit='drivers/staging/android/ashmem'
        const('ASHMEM_','SET_NAME GET_NAME GET_SIZE GET_PROT_MASK PIN UNPIN GET_PIN_STATUS CACHE_FLUSH_RANGE CACHE_CLEAN_RANGE CACHE_INV_RANGE')
        const('ASHMEM_','SET_SIZE SET_PROT_MASK',before='COMPAT_')
        struct('ashmem_pin','offset len','')
    elif part=='usb':
        unit='drivers/usb/core/devio'
        const('USBDEVFS_','CONTROL BULK SUBMITURB REAPURB REAPURBNDELAY DISCSIGNAL IOCTL','32')
        const('USBDEVFS_','CLAIMINTERFACE RELEASEINTERFACE SETINTERFACE SETCONFIGURATION GETDRIVER GET_CAPABILITIES')
        struct('usbdevfs_ctrltransfer','bRequestType bRequest wValue wIndex wLength timeout data')
        struct('usbdevfs_bulktransfer','ep len timeout data')
        struct('usbdevfs_disconnectsignal','signr context')
        struct('usbdevfs_urb','type endpoint status flags buffer buffer_length actual_length start_frame number_of_packets error_count signr usercontext iso_frame_desc')
        struct('usbdevfs_ioctl','ifno ioctl_code data')
    elif part=='wifi':
        unit='drivers/net/wireless/wcnss/wcnss_wlan'
        struct('smd_msg_hdr','msg_type msg_len','')
        struct('wcnss_version','hdr major minor version revision','')
        struct('nvbin_dnld_req_params','frag_number msg_flags nvbin_buffer_size','')
        struct('nvbin_dnld_req_msg','hdr dnld_req_params','')
        struct('cal_data_params','total_size frag_number msg_flags frag_size','')
        struct('cal_data_msg','hdr cal_params','')
        struct('vbatt_level','curr_volt threshold','')
        struct('vbatt_message','hdr vbatt','')
    elif part=='fb':
        unit='drivers/video/fbmem'
        const('FBIO','GET_FSCREENINFO GET_VSCREENINFO PUT_VSCREENINFO PAN_DISPLAY GETCMAP PUTCMAP BLANK')
        struct('fb_var_screeninfo','xres yres xres_virtual yres_virtual xoffset yoffset bits_per_pixel grayscale red green blue transp nonstd activate height width accel_flags pixclock left_margin right_margin upper_margin lower_margin hsync_len vsync_len sync vmode rotate colorspace reserved','')
        struct('fb_fix_screeninfo','id smem_start smem_len type type_aux visual xpanstep ypanstep ywrapstep line_length mmio_start mmio_len accel reserved')
        if io1:struct('fb_fix_screeninfo','capabilities')
        struct('fb_cmap','start len red green blue transp')
    else:raise ValueError(part)
    return unit,values
def main(dest,out64='replica03/out',cross='cc03',io1=False):
    top=Path(os.environ['TOP']); labs=Path(os.environ['LAB']);lab=labs/'native64'
    dest=dest.absolute();dest.mkdir()
    kit={}
    for bits,output,cc,pref in [(32,top/'build/r115/primary05/out',top/'toolchain/bin/arm-linux-androideabi-gcc-4.9.x',top/'toolchain/bin/arm-linux-androideabi-'),
        (64,lab/out64,lab/cross/'bin/real-aarch64-linux-android-gcc',lab/cross/'bin/aarch64-linux-androidkernel-')]:
        kit[bits]=Kit(bits,output,cc,pref,dest)
    results={}
    for p in ('ion','codec','vidc','msmion','kgsl','pcm','mixer','event','k2hh','gp2a','touch','sync','ashmem','usb','wifi','fb'):
        profiles={}
        for bits,m in kit.items():
            unit,keys=matrix(p,bits,io1)
            data=m.measure(unit,p,keys)
            profiles[str(bits)]={'values':data,'driver':unit,'source_sha256':sha(m.out/'../tree'/(unit+'.c')),
                                'config_sha256':sha(m.out/'.config'),'raw_sha256':sha(dest/(p+str(bits)+'.bin'))}
        left=profiles['32']['values'];right=profiles['64']['values']
        check(left.keys()==right.keys(),p)
        bad={k:[left[k],right[k]] for k in left if left[k]!=right[k]}
        results[p]={'count':len(left),'matching':len(left)-len(bad),'differences':bad,'profiles':profiles}
        print(p,len(left)-len(bad),'/',len(left),str(list(bad.items())[:4]))
    check(results['vidc']['profiles']['32']['values']['V4L2_CID_MPEG_VIDC_VIDEO_PRIORITY']==0x992049,'HW1 control')
    (dest/'report.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
    bad=sum(len(x['differences']) for x in results.values())
    print('Matching',sum(x['matching'] for x in results.values()),'differences',bad)
    if io1:check(not bad,'review')
    else:
        expected={a+'.reserved.'+b for a in ('snd_ctl_elem_info','snd_ctl_elem_value','fb_fix_screeninfo') for b in ('pos','bytes')}
        check({k for x in results.values() for k in x['differences']}==expected,'baseline changed')
if __name__=='__main__':
    if len(sys.argv)==4:main(Path(sys.argv[1]),sys.argv[2],sys.argv[3],True)
    else:main(Path(sys.argv[1]))
