"""R11.4 Lite HW1 的 MSM8916 VIDC 会话优先级控制。只在新的独立源码目录中操作。"""
import difflib,sys,hashlib,json,os,shutil,subprocess as sp, tempfile
from pathlib import Path
ctrl=Path('include/uapi/linux/v4l2-controls.h')
vid=Path('drivers/media/platform/msm/vidc/msm_vdec.c')
hfi=vid.with_name('hfi_packetization.c')
expected={ctrl:'1044e552231684fab85f7f95874f54b9266138a6d6eed02cb5e8290878abf047',
          vid:'98052ad2fbbe0b5f1b2e9da09c2603bdb3cade71cc80d18db9d87c1d1ad0dd06',
          hfi:'64468bfc0446f360d4de94c24ac9ab99b0ce4b79950aa45178c7cd0318983d5d'}
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def check(value,message):
    if not value:raise ValueError(message)
def once(text,old,new):
    check(text.count(old)==1,old)
    return text.replace(old,new)
uapi=r'''/* CAF VIDC userspace ABI. Lower control numbers are unchanged. */
#define V4L2_CID_MPEG_VIDC_VIDEO_PRIORITY \
		(V4L2_CID_MPEG_MSM_VIDC_BASE + 73)

enum v4l2_mpeg_vidc_video_priority {
	V4L2_MPEG_VIDC_VIDEO_PRIORITY_REALTIME_ENABLE = 0,
	V4L2_MPEG_VIDC_VIDEO_PRIORITY_REALTIME_DISABLE = 1,
};

'''
setting='''	{
		.id = V4L2_CID_MPEG_VIDC_VIDEO_PRIORITY,
		.name = "Session Priority",
		.type = V4L2_CTRL_TYPE_INTEGER,
		.minimum = V4L2_MPEG_VIDC_VIDEO_PRIORITY_REALTIME_ENABLE,
		.maximum = V4L2_MPEG_VIDC_VIDEO_PRIORITY_REALTIME_DISABLE,
		.default_value = V4L2_MPEG_VIDC_VIDEO_PRIORITY_REALTIME_DISABLE,
		.step = 1,
	},
'''
body='''	case V4L2_CID_MPEG_VIDC_VIDEO_PRIORITY:
		/* ABI: 0 means realtime. The existing HFI packet expects a
		 * positive enable flag. Convert here, leaving all other HFI
		 * users and the encoder unchanged.
		 */
		property_id = HAL_CONFIG_REALTIME;
		hal_property.enable =
			ctrl->val == V4L2_MPEG_VIDC_VIDEO_PRIORITY_REALTIME_ENABLE;
		pdata = &hal_property;
		break;
'''
def test(base):
    u=(base/ctrl).read_text()
    v=(base/vid).read_text()
    raw=(base/hfi).read_text()
    check(uapi in u and setting in v and body in v,'applied')
    check('#define V4L2_CTRL_CLASS_MPEG' in u and '(V4L2_CTRL_CLASS_MPEG | 0x2000)' in u,'control class')
    check('hfi->enable = ((struct hfi_enable *) pdata)->enable;' in raw.split('case HAL_CONFIG_REALTIME:')[1].split('break;')[0],'packet encoding')
    check(v.count('V4L2_CID_MPEG_VIDC_VIDEO_PRIORITY')==2,'single dispatch')
    # Extract the actual declarations and case body. Exercise both states
    # through a tiny mock of the old HFI property interface.
    src=r'''#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <linux/ioctl.h>
#define V4L2_CTRL_CLASS_MPEG 0x00990000
#define V4L2_CID_MPEG_MSM_VIDC_BASE (V4L2_CTRL_CLASS_MPEG | 0x2000)
#define V4L2_CTRL_TYPE_INTEGER 1
enum {HAL_CONFIG_REALTIME=83};
struct v4l2_control {uint32_t id;int value;};
struct config {int id;const char *name;int type;int minimum;int maximum;int default_value;int step;};
''' +uapi+'static const struct config entry[]={\n'+setting+'''};\n'''+r'''
static int run(uint32_t id,int value) {
    struct {uint32_t id;int val;} state={id,value},*ctrl=&state;
    struct {uint32_t enable;} hal_property={5};
    const void *pdata=0;
    int property_id=0;
    if(value<entry->minimum||value>entry->maximum)return -1;
    switch(ctrl->id) {
''' +body+r'''    default:return -2;
    }
    assert(property_id==HAL_CONFIG_REALTIME && pdata==&hal_property);
    return hal_property.enable;
}
int main(void){
    _Static_assert(_IOWR('V',28,struct v4l2_control)==0xc008561cU,"VIDIOC_S_CTRL");
    _Static_assert(V4L2_CID_MPEG_VIDC_VIDEO_PRIORITY==0x00992049,"session priority");
    assert(entry->minimum==0 && entry->maximum==1 && entry->step==1 && entry->default_value==1);
    assert(run(0x00992049,0)==1 && run(0x00992049,1)==0);
    assert(run(0x00992049,-1)<0 && run(0x00992049,2)<0);
    assert(run(0x00992048,1)==-2 && run(0x0099204a,0)==-2);
    return 0;
}
'''
    with tempfile.TemporaryDirectory() as td:
        testbin=Path(td)/'check'
        sp.run(['gcc','-x','c','-std=c11','-O2','-Wall','-Werror','-','-o',testbin],input=src.encode(),check=True)
        sp.run([testbin],check=True)
    return {'id':'0x00992049','request':'0xc008561c','abi_to_hfi':[1,0],
            'range':[0,1],'default':1,'mock':True,'tested_values':[-1,0,1,2]}
def build(source,out,save):
    source=Path(source).resolve(strict=True);out=Path(out).resolve();save=Path(save).resolve()
    check(not out.exists() and not out.is_relative_to(source),'fresh destination')
    save.mkdir(parents=True,exist_ok=True)
    check(not (save/'vidc-priority.patch').exists(),'preserve old patch')
    check(all(sha(source/n)==v for n,v in expected.items()),'source versions')
    sp.run(['cp','-a','--reflink=auto',source,out],check=True)
    text={}
    tag='/*  Camera class control IDs */'
    text[ctrl]=once((out/ctrl).read_text(),tag,uapi+tag)
    group='};\n\n#define NUM_CTRLS ARRAY_SIZE(msm_vdec_ctrls)'
    v=once((out/vid).read_text(),group,setting+group)
    tail='\tdefault:\n\t\tbreak;\n\t}\n\n\tif (!rc && property_id) {'
    text[vid]=once(v,tail,body+tail)
    patch=''
    for n,data in text.items():
        check((out/n).resolve()==out/n and (out/n).is_file(),n)
        patch+=''.join(difflib.unified_diff((source/n).read_text().splitlines(True),data.splitlines(True),'a/'+n.as_posix(),'b/'+n.as_posix(),n=4))
        (out/n).write_text(data)
    (save/'vidc-priority.patch').write_text(patch)
    verification=test(out)
    verification['before']={str(n):d for n,d in expected.items()}
    verification['after']={str(n):sha(out/n) for n in expected}
    verification['patch']=sha(save/'vidc-priority.patch')
    (save/'vidc-priority.json').write_text(json.dumps(verification,sort_keys=True,indent=2)+'\n')
    print('PASS control registration, ABI and HFI polarity. Firmware needs device testing.')
if __name__=='__main__':build(*sys.argv[1:])
