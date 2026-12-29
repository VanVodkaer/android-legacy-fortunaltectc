"""Reproducibly layer R11 camera compatibility over the verified R11 kernel."""
from pathlib import Path
import os,shutil,hashlib
T=Path(os.environ['TOP'])
here=Path(__file__).resolve().parent
src=T/"kernel28r"
dest=T/"kernel11b"
if not dest.exists():shutil.copytree(src,dest,symlinks=True)
assert dest.resolve() != src.resolve()
rel="drivers/media/platform/msm/camera_v2/isp/"
dst=dest/rel
s=(src/rel/'msm_isp_util.c').read_text()
anchor='static long msm_isp_ioctl_unlocked(struct v4l2_subdev *sd,'
assert s.count(anchor)==1
s=s.replace(anchor,'#include "ctc_isp56.h"\n\n'+anchor)
anchor="\tcase VIDIOC_MSM_ISP_INPUT_CFG:\n"
assert s.count(anchor)==1
s=s.replace(anchor,"""\
	case CTC_ISP_INPUT_CFG56: {
		struct msm_vfe_input_cfg native;
		rc = ctc_isp_expand56(cmd, arg, &native);
		if (rc)
			break;
		mutex_lock(&vfe_dev->core_mutex);
		rc = msm_isp_cfg_input(vfe_dev, &native);
		mutex_unlock(&vfe_dev->core_mutex);
		break;
	}
"""+anchor)
s=s.replace('"%s: Invalid ISP command\\n", __func__','"%s: Invalid ISP command 0x%x\\n", __func__, cmd')
def write(p,b):
    if not p.exists() or p.read_bytes()!=b:p.write_bytes(b)
write(dst/'ctc_isp56.h',(here/'ctc_isp56.h').read_bytes())
write(dst/'msm_isp_util.c',s.encode())
v=(src/rel/'msm_isp40.c').read_text()
if os.environ.get("ISP_VARIANT","a") in ("b","c","d"):
    # The fortuna HAL does not emit VIDIOC_MSM_ISP_REG_UPDATE_CMD.
    # Re-arm every PIX frame as in camera_v2_fortuna. Keep the existing
    # epoch IRQ, stream range checks and API for the other VFE revisions.
    start=v.index("\tif (vfe_dev->axi_data.stream_update ||",v.index("static void msm_vfe40_process_reg_update("))
    end=v.index("\treturn;\n}",start)
    assert 'msm_isp_update_framedrop_reg(vfe_dev)' in v[start:end]
    v=v[:start]+"""\
	msm_isp_update_framedrop_reg(vfe_dev);
	msm_isp_update_error_frame_count(vfe_dev);
	/* MSM8916 Fortuna applies configuration on every frame, even
	 * when the HAL has no stream create/destroy requests pending. */
	if (input_src)
		vfe_dev->hw_info->vfe_ops.core_ops.reg_update(vfe_dev, input_src);
"""+v[end:]
write(dst/'msm_isp40.c',v.encode())
ax=(src/rel/'msm_isp_axi_util.c').read_text()
if os.environ.get("ISP_TRACE","0")=="1":
    a="\tframedrop_period = msm_isp_get_framedrop_period(\n"
    assert a in ax
    ax=ax.replace(a,"""\
	pr_info("ctc-cam stream %u src %u skip %u init %u burst %u divert %u\\n",
		stream_cfg_cmd->stream_id, stream_cfg_cmd->stream_src,
		stream_cfg_cmd->frame_skip_pattern, stream_cfg_cmd->init_frame_drop,
		stream_cfg_cmd->burst_count, stream_cfg_cmd->buf_divert);
"""+a,1)
    a="\t\tcase UPDATE_STREAM_FRAMEDROP_PATTERN: {"
    assert a in ax
    ax=ax.replace(a,a+"""
			pr_info_ratelimited("ctc-cam update %u skip %u\\n",
				stream_info->stream_id, update_info->skip_pattern);""",1)
write(dst/'msm_isp_axi_util.c',ax.encode())
isp_api=Path("include/media/msmb_isp.h")
api=(src/isp_api).read_text()
camera=Path("drivers/media/platform/msm/camera_v2/camera/camera.c")
cam=(src/camera).read_text()
if os.environ.get("ISP_VARIANT","a") in ("c","d"):
    # The sensor's pre-metering stream uses SKIP_ALL = 10, not 17.
    # Select the exact Fortuna ABI; the seven generic entries are not
    # handled by the 8916 hardware's framedrop-period implementation.
    begin=api.index("\tEVERY_9FRAME,")
    end=api.index("\tEVERY_16FRAME,",begin)
    assert api[begin:end]=="".join("\tEVERY_%dFRAME,\n"%n for n in range(9,16))
    api=api[:begin]+api[end:]
    ref=(T/"kernel18/drivers/media/platform/msm/camera_v2_fortuna/include/media/msmb_isp.h").read_text()
    def enum(b):
        begin=b.index("enum msm_vfe_frame_skip_pattern {")
        return b[begin:b.index("};",begin)+2]
    assert enum(api)==enum(ref)
    # Preserve the success path. Only roll back an explicitly rejected
    # STREAMON, not a timeout where the hardware state remains unknown.
    a=cam.index("static int camera_v4l2_streamon(")
    b=cam.index("\n}",a)
    f=cam[a:b]
    assert f.count("camera_pack_event(filep,")==1 and f.count("camera_check_event_status(&event);")==1
    f=f.replace("camera_pack_event(filep,","if (rc < 0)\n\t\treturn rc;\n\tcamera_pack_event(filep,")
    f=f.replace("rc = camera_check_event_status(&event);","""rc = camera_check_event_status(&event);
	if (rc < 0)
		vb2_streamoff(&sp->vb2_q, buf_type);""")
    cam=cam[:a]+f+cam[b:]
write(dest/isp_api,api.encode())
write(dest/camera,cam.encode())
sensor=Path("drivers/sensors/k2hh.c")
k=(src/sensor).read_text()
if os.environ.get("ISP_VARIANT","a")=="d":
    def edit(old,new):
        global k
        assert k.count(old)==1,old
        k=k.replace(old,new)
    # This board samples at 16384 counts/g. The CTC R HAL takes 8192 counts/g
    # with a boot-time timestamp split across REL_DIAL and REL_MISC.
    # Keep the hardware range, raw values and factory calibration untouched.
    edit("static void k2hh_work_func(struct work_struct *work)\n{",
         "static void k2hh_work_func(struct work_struct *work)\n{\n\tstruct timespec now;\n\tu64 ns;")
    for axis in 'xyz':
        a='input_report_rel(data->input, REL_'+axis.upper()+', data->accdata.'+axis
        edit(a+');',a+' / 2);')
    edit('\tinput_report_rel(data->input, REL_X, data->accdata.x / 2);',
         """	/* Convert only the Android input ABI. Keep calibration in 2g units. */
	BUILD_BUG_ON(MAX_ACCEL_1G != 16384);
	get_monotonic_boottime(&now);
	ns = timespec_to_ns(&now);
	input_report_rel(data->input, REL_X, data->accdata.x / 2);""")
    edit('\tinput_report_rel(data->input, REL_Z, data->accdata.z / 2);',
         """	input_report_rel(data->input, REL_Z, data->accdata.z / 2);
	input_report_rel(data->input, REL_DIAL, (int)(ns >> 32));
	input_report_rel(data->input, REL_MISC, (int)ns);""")
    edit('\tinput_set_capability(dev, EV_REL, REL_Z);',
         """	input_set_capability(dev, EV_REL, REL_Z);
	input_set_capability(dev, EV_REL, REL_DIAL);
	input_set_capability(dev, EV_REL, REL_MISC);""")
    # Android calls setDelay before enable. Defer the ODR I2C access until powered.
    edit("\tdata->poll_delay = ns_to_ktime(delay);\n\tk2hh_set_odr(data);\n\n\tif (atomic_read(&data->enable) == ON) {",
         "\tdata->poll_delay = ns_to_ktime(delay);\n\n\tif (atomic_read(&data->enable) == ON) {\n\t\tk2hh_set_odr(data);")
    edit("\t\t\tk2hh_set_range(data, K2HH_RANGE_2G);\n\n\t\t\tk2hh_set_mode",
         "\t\t\tk2hh_set_range(data, K2HH_RANGE_2G);\n\t\t\tk2hh_set_odr(data);\n\n\t\t\tk2hh_set_mode")
write(dest/sensor,k.encode())
print('R11 camera source',hashlib.sha256(s.encode()).hexdigest())
