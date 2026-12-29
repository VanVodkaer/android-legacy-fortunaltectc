"""ARM tests of the CTC camera power-state checks using no hardware."""
import os,subprocess
from pathlib import Path
from bootimage import require

top=Path(os.environ["TOP"])
base=top/"kernel28r/drivers/media/platform/msm/camera_v2/sensor"
cci=(base/"cci/msm_cci.c").read_text()
up=(base/"io/msm_camera_dt_util.c").read_text()
start=cci.index("static int32_t msm_cci_config(")
end=cci.index("\n}",start)+2
fn=cci[start:end]
require("if (rc >= 0)\n\t\trc = -EINVAL;" in up and
        "power_setting->seq_val >= ctrl->num_vreg" in up and
        "pd->seq_val >= ctrl->num_vreg" in up,"missing camera startup checks")
require(cci.count("cci_dev->ref_count--;")==1,"double put on error")
require("mutex_lock(&ctc_cci_lock);" in cci and "mutex_unlock(&ctc_cci_lock);" in cci,"power state lock")
source=r'''
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <errno.h>
#define ENOIOCTLCMD 515
#define CDBG(...) ((void)0)
#define pr_err(...) ((void)0)
enum {MSM_CCI_INIT,MSM_CCI_RELEASE,MSM_CCI_I2C_READ,MSM_CCI_I2C_WRITE,MSM_CCI_I2C_WRITE_BURST,MSM_CCI_GPIO_WRITE};
enum {CCI_STATE_DISABLED,CCI_STATE_ENABLED};
struct cci_device {int cci_state;uint8_t ref_count;};
struct msm_camera_cci_ctrl {int cmd,status;};
struct v4l2_subdev {struct cci_device *dev;};
#define v4l2_get_subdevdata(sd) ((sd)->dev)
static int accessed;
#define msm_cci_init(sd,ctrl) (++accessed,0)
#define msm_cci_release(sd) (++accessed,0)
#define msm_cci_i2c_read_bytes(sd,ctrl) (++accessed,0)
#define msm_cci_i2c_write(sd,ctrl,b) (++accessed,0)
''' + fn + r'''
int main(void) {
    int n=0;
    struct cci_device dev={0};
    struct v4l2_subdev sd={&dev};
    struct msm_camera_cci_ctrl ctrl={0};
    for(int state=0;state<2;state++)
      for(int refs=0;refs<=255;refs++)
        for(int cmd=MSM_CCI_INIT;cmd<=MSM_CCI_GPIO_WRITE;cmd++){
          dev.cci_state=state;dev.ref_count=refs;ctrl.cmd=cmd;ctrl.status=999;
          accessed=0;
          int rc=msm_cci_config(&sd,&ctrl);
          int expected=cmd==MSM_CCI_INIT?((!!refs!=state)?-EIO:(refs==255?-EBUSY:0)):
                       (state==CCI_STATE_ENABLED && refs>0?0:-ENODEV);
          if(rc!=expected || ctrl.status!=expected ||
             accessed!=(expected==0 && cmd!=MSM_CCI_GPIO_WRITE))return 1;
          n++;
        }
    if(msm_cci_config(&sd,NULL)!=-EINVAL)return 2;
    sd.dev=NULL;if(msm_cci_config(&sd,&ctrl)!=-EINVAL)return 3;
    printf("PASS %d ARM CCI state transitions and null inputs. Hardware not accessed.\n",n+2);
    return 0;
}
'''
target=top/"build/ctc-camera-test"
subprocess.run(["arm-linux-gnueabi-gcc","--sysroot="+str(top/"cross"),"-std=gnu11",
    "-O2","-static","-marm","-march=armv7-a","-Werror","-Wall","-Wextra",
    "-x","c","-","-o",target],text=True,input=source,check=True)
subprocess.run(["qemu-arm-static",target],check=True)
api=top/"kernel28r/include/media/msmb_camera.h"
msm=(base.parent/"msm.c").read_text()
start=msm.index("event.type = event_data->v4l2_event_type;")
snippet=msm[start:msm.index("v4l2_event_queue(session->event_q.vdev,",start)].rstrip()
require(msm.count(snippet)==2 and "struct v4l2_event event = { 0 };" in msm,
        "notification and acknowledgement handling")
source=r'''
#include <stdio.h>
#include <string.h>
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
#include <time.h>
#include <sys/time.h>
#define __user
#include "msm_cam_sensor.h"
#include "msmb_isp.h"
#include "msmb_camera.h"
_Static_assert(sizeof(struct msm_sensor_info_t)==92,"sensor information");
_Static_assert(sizeof(struct sensorb_cfg_data)==100,"sensor HAL message size");
_Static_assert(offsetof(struct sensorb_cfg_data, flicker_type)==4,"Samsung flicker field");
_Static_assert(offsetof(struct sensorb_cfg_data, cfg)==8,"sensor union");
_Static_assert(VIDIOC_MSM_SENSOR_CFG==0xc06456c1U,"sensor config ioctl");
_Static_assert(VIDIOC_MSM_CSIPHY_IO_CFG==0xc00856c4U,"CSI PHY ioctl");
_Static_assert(VIDIOC_MSM_CSID_IO_CFG==0xc00856c5U,"CSI decoder ioctl");
_Static_assert(sizeof(struct msm_vfe_cfg_cmd2)==16,"ISP command");
_Static_assert(offsetof(struct msm_vfe_cfg_cmd2,frame_id)==4,"ISP frame id");
_Static_assert(sizeof(struct msm_v4l2_event_data)==64, "camera ABI");
_Static_assert(sizeof(((struct v4l2_event *)0)->u.data)==64, "V4L2 data");
_Static_assert(_IOC_SIZE(MSM_CAM_V4L2_IOCTL_CMD_ACK)==64,"ack");
_Static_assert(_IOC_SIZE(MSM_CAM_V4L2_IOCTL_NOTIFY)==64,"notify");
_Static_assert(offsetof(struct msm_v4l2_event_data, v4l2_event_type)==36,"type");
_Static_assert(offsetof(struct msm_v4l2_event_data, v4l2_event_id)==40,"id");
int main(void) {
    for (int i=0;i<256;i++) {
        struct msm_v4l2_event_data msg;
        struct msm_v4l2_event_data *event_data=&msg;
        struct v4l2_event event={0};
        memset(&msg,i,sizeof(msg));
        msg.v4l2_event_type=MSM_CAMERA_V4L2_EVENT_TYPE;
        msg.v4l2_event_id=MSM_CAMERA_NEW_SESSION+i;
''' +snippet+r'''
        if(event.type!=msg.v4l2_event_type || event.id!=msg.v4l2_event_id ||
            memcmp(event.u.data, &msg, sizeof(msg)) || event.pending || event.sequence)
            return 1;
    }
    printf("PASS ARM32 sensor, CSI, ISP, acknowledgement layout and 256 event transfers.\n");
    return 0;
}
'''
target=top/"build/ctc-camera-event"
subprocess.run(["arm-linux-gnueabi-gcc","--sysroot="+str(top/"cross"),"-std=gnu11",
    "-iquote",str(api.parent),"-O2","-static","-marm","-march=armv7-a","-Werror","-Wall","-Wextra",
    "-x","c","-","-o",target],text=True,input=source,check=True)
subprocess.run(["qemu-arm-static",target],check=True)
