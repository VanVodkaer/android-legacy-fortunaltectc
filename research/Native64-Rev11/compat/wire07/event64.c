#include "drivers/input/input-compat.c"
const unsigned int ctc_layout[] __attribute__((used,section(".ctc_layout"))) = {
  (unsigned int)(sizeof(struct input_event_compat)),
};
#define CTC_TEST_EVENT 1

/* These copies operate between local C objects only. No user address spaces. */
#undef copy_to_user
#undef copy_from_user
#undef copy_in_user
#undef put_user
#undef get_user
#define copy_to_user(dst,src,n) (memcpy((dst),(src),(n)),0)
#define copy_from_user(dst,src,n) (memcpy((dst),(src),(n)),0)
#define copy_in_user(dst,src,n) (memcpy((dst),(src),(n)),0)
#define put_user(v,p) ((*(p)=(v)),0)
#define get_user(v,p) (((v)=*(p)),0)
#undef INPUT_COMPAT_TEST
#define INPUT_COMPAT_TEST 1
#undef COMPAT_USE_64BIT_TIME
#define COMPAT_USE_64BIT_TIME 0

int ctc_input_event_to_user(char __user *buffer,
			const struct input_event *event)
{
	if (INPUT_COMPAT_TEST && !COMPAT_USE_64BIT_TIME) {
		struct input_event_compat compat_event;

		compat_event.time.tv_sec = event->time.tv_sec;
		compat_event.time.tv_usec = event->time.tv_usec;
		compat_event.type = event->type;
		compat_event.code = event->code;
		compat_event.value = event->value;

		if (copy_to_user(buffer, &compat_event,
				 sizeof(struct input_event_compat)))
			return -EFAULT;

	} else {
		if (copy_to_user(buffer, event, sizeof(struct input_event)))
			return -EFAULT;
	}

	return 0;
}

int ctc_input_event_from_user(const char __user *buffer,
			  struct input_event *event)
{
	if (INPUT_COMPAT_TEST && !COMPAT_USE_64BIT_TIME) {
		struct input_event_compat compat_event;

		if (copy_from_user(&compat_event, buffer,
				   sizeof(struct input_event_compat)))
			return -EFAULT;

		event->time.tv_sec = compat_event.time.tv_sec;
		event->time.tv_usec = compat_event.time.tv_usec;
		event->type = compat_event.type;
		event->code = compat_event.code;
		event->value = compat_event.value;

	} else {
		if (copy_from_user(event, buffer, sizeof(struct input_event)))
			return -EFAULT;
	}

	return 0;
}

/* SPDX-License-Identifier: GPL-2.0-only */
/* Static, freestanding test of five wire formats. Synthetic records only.
 * The translation functions are included from the measured translation units.
 * Their user memory operands refer exclusively to in-process structures here.
 */
#define RECORDS 256
static unsigned int step(unsigned int n) { return (n+43)*127; }
static void emit(unsigned char **out, const void *p, unsigned int length)
{
	memcpy(*out,p,length);
	*out+=length;
}
#if defined(CTC_TEST_FB)
static int record(unsigned int i, unsigned char **out)
{
	struct fb_fix_screeninfo in;
	unsigned int n=step(i);
	memset(&in,0,sizeof(in));
	memcpy(&in.id,"CTC display",11);
	in.smem_len=(960+i)*544*4;
	in.type=FB_TYPE_PACKED_PIXELS;
	in.type_aux=0;in.visual=FB_VISUAL_TRUECOLOR;
	in.ypanstep=i&1;in.line_length=544*4;
	in.accel=FB_ACCEL_NONE;
	in.capabilities=i&1?FB_CAP_FOURCC:0;
	/* Use two distinct synthetic values to track the reserved slots. */
	in.reserved[0]=n&0xffff;in.reserved[1]=(n+1)&0xffff;
#ifdef CONFIG_ARM64
	{
		struct fb_fix_screeninfo32 wire;
		memset(&wire,0,sizeof(wire));
		if (ctc_do_fscreeninfo_to_user(&in,&wire))return -1;
		emit(out,&wire,sizeof(wire));
	}
#else
	emit(out,&in,sizeof(in));
#endif
	return 0;
}
#elif defined(CTC_TEST_EVENT)
static int record(unsigned int i, unsigned char **out)
{
	struct input_event in;
	unsigned int n=step(i);
	memset(&in,0,sizeof(in));
	in.time.tv_sec=1798310000+i;
	in.time.tv_usec=n;
	in.value=(int)i-128;
	switch (i%8) {
	case 0:in.type=EV_REL;in.code=REL_X;break;
	case 1:in.type=EV_REL;in.code=REL_Y;break;
	case 2:in.type=EV_REL;in.code=REL_Z;break;
	case 3:in.type=EV_ABS;in.code=ABS_DISTANCE;in.value=(i>>3)&1;break;
	case 4:in.type=EV_ABS;in.code=ABS_MT_POSITION_X;in.value=i*2;break;
	case 5:in.type=EV_ABS;in.code=ABS_MT_POSITION_Y;in.value=i*3;break;
	case 6:in.type=EV_KEY;in.code=BTN_TOUCH;in.value=(i>>3)&1;break;
	default:in.type=EV_SYN;in.code=SYN_REPORT;in.value=0;break;
	}
#ifdef CONFIG_ARM64
	{
		struct input_event_compat wire;
		struct input_event back;
		memset(&back,0,sizeof(back));memset(&wire,0,sizeof(wire));
		if(ctc_input_event_to_user((char *)&wire,&in))return -2;
		if(ctc_input_event_from_user((char *)&wire,&back))return -3;
		if(memcmp(&in,&back,sizeof(in)))return -4;
		emit(out,&wire,sizeof(wire));
	}
#else
	emit(out,&in,sizeof(in));
#endif
	return 0;
}
#elif defined(CTC_TEST_ION)
static int record(unsigned int i,unsigned char **out)
{
#ifdef CONFIG_ARM64
	struct compat_ion_allocation_data a;
	struct ion_allocation_data b;
#else
	struct ion_allocation_data a;
#endif
	memset(&a,0,sizeof(a));
	a.len=4096*(i+1);a.align=4096;a.heap_mask=1U<<(i&3);a.flags=i&1;a.handle=0;
#ifdef CONFIG_ARM64
	memset(&b,0,sizeof(b));
	if(ctc_compat_get_ion_allocation_data(&a,&b))return -5;
	if(b.len!=a.len || b.align!=a.align || b.heap_mask!=a.heap_mask ||
	   b.flags!=a.flags || b.handle!=a.handle)return -6;
	b.handle=i+1;
	if(ctc_compat_put_ion_allocation_data(&a,&b))return -7;
#else
	a.handle=i+1;
#endif
	emit(out,&a,sizeof(a));
	return 0;
}
#elif defined(CTC_TEST_CODEC)
static int record(unsigned int i,unsigned char **out)
{
	unsigned int j;
#ifdef CONFIG_ARM64
	struct v4l2_plane32 a;
	struct v4l2_plane b;
#else
	struct v4l2_plane a;
#endif
	enum v4l2_memory mem=(i%4==0)?V4L2_MEMORY_MMAP:((i%4==1)?V4L2_MEMORY_DMABUF:V4L2_MEMORY_USERPTR);
	memset(&a,0,sizeof(a));
	a.length=1280*720*3/2;a.bytesused=4096+i;
	a.data_offset=i&15;
	for(j=0;j<ARRAY_SIZE(a.reserved);j++)a.reserved[j]=step(i)+j;
	if(mem==V4L2_MEMORY_MMAP)a.m.mem_offset=i*4096;
	else if(mem==V4L2_MEMORY_DMABUF)a.m.fd=3+i;
	else a.m.userptr=0x4000000UL+i*4096UL; /* scalar token, never dereferenced */
#ifdef CONFIG_ARM64
	memset(&b,0,sizeof(b));
	if(ctc_get_v4l2_plane32(&b,&a,mem))return -8;
	if(b.length!=a.length || b.bytesused!=a.bytesused || b.data_offset!=a.data_offset ||
	   memcmp(a.reserved,b.reserved,sizeof(a.reserved)))return -9;
	if(mem==V4L2_MEMORY_USERPTR && b.m.userptr!=a.m.userptr)return -10;
	if(mem==V4L2_MEMORY_DMABUF && b.m.fd!=a.m.fd)return -11;
	if(mem==V4L2_MEMORY_MMAP && b.m.mem_offset!=a.m.mem_offset)return -12;
	b.bytesused+=1024;b.data_offset+=1;b.reserved[0]+=1;
	if(mem==V4L2_MEMORY_MMAP)b.m.mem_offset+=4096;
	if(mem==V4L2_MEMORY_DMABUF)b.m.fd+=1;
	if(ctc_put_v4l2_plane32(&b,&a,mem))return -13;
#else
	a.bytesused+=1024;a.data_offset+=1;a.reserved[0]+=1;
	if(mem==V4L2_MEMORY_MMAP)a.m.mem_offset+=4096;
	if(mem==V4L2_MEMORY_DMABUF)a.m.fd+=1;
#endif
	emit(out,&a,sizeof(a));
	return 0;
}
#elif defined(CTC_TEST_MIXER)
static int record(unsigned int i,unsigned char **out)
{
	struct snd_ctl_elem_value v;
	int n=step(i),type,count=2;
	memset(&v,0,sizeof(v));
	switch(i%4){
	case 0:
		type=SNDRV_CTL_ELEM_TYPE_BOOLEAN;
		v.value.integer.value[0]=(i>>2)&1;
		v.value.integer.value[1]=!v.value.integer.value[0];break;
	case 1:
		type=SNDRV_CTL_ELEM_TYPE_INTEGER;
		v.value.integer.value[0]=-n;v.value.integer.value[1]=n;break;
	case 2:
		type=SNDRV_CTL_ELEM_TYPE_INTEGER64;
		v.value.integer64.value[0]=((s64)n)<<32;
		v.value.integer64.value[1]=-v.value.integer64.value[0];break;
	default:
		type=SNDRV_CTL_ELEM_TYPE_ENUMERATED;
		v.value.enumerated.item[0]=(i>>2)&3;
		v.value.enumerated.item[1]=(i>>4)&3;break;
	}
#ifdef CONFIG_ARM64
	{
		struct snd_ctl_elem_value32 wire;
		memset(&wire,0,sizeof(wire));
		if(ctc_copy_ctl_value_to_user(&wire,&v,type,count))return -14;
		emit(out,&wire,sizeof(wire));
	}
#else
	(void)type;(void)count;
	emit(out,&v,sizeof(v));
#endif
	return 0;
}
#endif
int ctc_vectors(unsigned char *output)
{
	unsigned int i;
	unsigned char *cursor=output;
	for(i=0;i<RECORDS;i++){
		int r=record(i,&cursor);
		if(r)return r;
	}
	return cursor-output;
}
