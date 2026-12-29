# SPDX-License-Identifier: GPL-2.0-only
"""Read the ABI of the two already built video/media interfaces using GCC and objcopy only."""
import sys,json,os
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here))
from abi import check,sha,Kit
def matrix(part,bits):
    compat=bits==64
    values={}
    def struct(name,fields,same=False):
        obj='struct '+name
        if compat and not same:
            if name.startswith('ion_'):obj='struct compat_'+name
            else:obj+='32'
        values[name+'.size']='sizeof('+obj+')'
        for f in fields.split():
            values[name+'.'+f+'.pos']='__builtin_offsetof('+obj+','+f+')'
            values[name+'.'+f+'.bytes']='sizeof((('+obj+'*)0)->'+f+')'
    if part=='ion':
        unit='drivers/staging/android/ion/'+('compat_ion' if compat else 'ion')
        for name in 'ALLOC FREE CUSTOM MAP SHARE IMPORT SYNC'.split():
            k='ION_IOC_'+name
            values[k]=('COMPAT_' if compat and name in ('ALLOC','FREE','CUSTOM') else '')+k
        struct('ion_allocation_data','len align heap_mask flags handle')
        struct('ion_custom_data','cmd arg')
        struct('ion_handle_data','handle')
        struct('ion_fd_data','handle fd',True)
    elif part=='codec':
        unit='drivers/media/v4l2-core/'+('v4l2-compat-ioctl32' if compat else 'v4l2-ioctl')
        changed='G_FMT S_FMT QUERYBUF QBUF DQBUF TRY_FMT PREPARE_BUF DQEVENT G_EXT_CTRLS S_EXT_CTRLS TRY_EXT_CTRLS CREATE_BUFS STREAMON STREAMOFF G_INPUT S_INPUT G_OUTPUT S_OUTPUT'.split()
        for name in changed+'QUERYCAP ENUM_FMT REQBUFS SUBSCRIBE_EVENT UNSUBSCRIBE_EVENT G_CTRL S_CTRL QUERYCTRL G_PARM S_PARM DECODER_CMD ENCODER_CMD'.split():
            k='VIDIOC_'+name
            values[k]=k+('32' if compat and name in changed else '')
        struct('v4l2_format','type fmt fmt.pix fmt.pix_mp fmt.raw_data')
        struct('v4l2_plane','bytesused length m m.mem_offset m.userptr m.fd data_offset reserved')
        struct('v4l2_buffer','index type bytesused flags field timestamp timecode sequence memory m m.offset m.userptr m.planes m.fd length reserved2 reserved')
        struct('v4l2_event','type u u.data pending sequence timestamp id reserved')
        struct('v4l2_ext_control','id size reserved2 value value64 string')
        struct('v4l2_ext_controls','ctrl_class count error_idx reserved controls')
        struct('v4l2_requestbuffers','count type memory reserved',True)
        struct('v4l2_control','id value',True)
        struct('v4l2_event_subscription','type id flags reserved',True)
    else:
        unit='drivers/media/platform/msm/vidc/msm_v4l2_vidc'
        for name in 'V4L2_CID_MPEG_VIDC_VIDEO_PRIORITY V4L2_MPEG_VIDC_VIDEO_PRIORITY_REALTIME_ENABLE V4L2_MPEG_VIDC_VIDEO_PRIORITY_REALTIME_DISABLE V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE V4L2_MEMORY_USERPTR V4L2_MEMORY_DMABUF V4L2_PIX_FMT_H264 V4L2_PIX_FMT_NV12'.split():
            values[name]=name
        struct('v4l2_pix_format_mplane','width height pixelformat field colorspace plane_fmt num_planes',True)
        struct('v4l2_plane_pix_format','sizeimage bytesperline',True)
    return unit,values
def main(dest):
    top=Path(os.environ['TOP'])
    labs=Path(os.environ['LAB'])
    lab=labs/'native64'
    dest=dest.absolute();dest.mkdir()
    kit={}
    for bits,output,cc,pref in [(32,top/'build/r115/primary05/out',top/'toolchain/bin/arm-linux-androideabi-gcc-4.9.x',top/'toolchain/bin/arm-linux-androideabi-'),
        (64,lab/'replica03/out',lab/'cc03/bin/real-aarch64-linux-android-gcc',lab/'cc03/bin/aarch64-linux-androidkernel-')]:
        kit[bits]=Kit(bits,output,cc,pref,dest)
    results={}
    for p in ('ion','codec','vidc'):
        profiles={}
        for bits,m in kit.items():
            unit,keys=matrix(p,bits)
            data=m.measure(unit,p,keys)
            profiles[str(bits)]={'values':data,'driver':unit,'source_sha256':sha(m.out/'../tree'/(unit+'.c')),
                                 'config_sha256':sha(m.out/'.config'),'raw_sha256':sha(dest/(p+str(bits)+'.bin'))}
        left=profiles['32']['values'];right=profiles['64']['values']
        bad={k:[left[k],right[k]] for k in left if left[k]!=right[k]}
        results[p]={'count':len(left),'matching':len(left)-len(bad),'differences':bad,'profiles':profiles}
        print(p,len(left)-len(bad),'/',len(left),str(list(bad.items())[:4]))
    check(results['vidc']['profiles']['32']['values']['V4L2_CID_MPEG_VIDC_VIDEO_PRIORITY']==0x992049,'HW1 control')
    (dest/'report.json').write_text(json.dumps(results,indent=2,sort_keys=True)+'\n')
    check(not any(x['differences'] for x in results.values()),'review')
if __name__=='__main__':main(Path(sys.argv[1]))
