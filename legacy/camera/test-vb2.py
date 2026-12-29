import os, pathlib, subprocess, re
base=pathlib.Path.home()/'g5309w'
work=base/'build/review-ctc-cpp'
os.chdir(work)
os.environ['TMPDIR']=str(work)
os.environ['PATH']=str(base/'cross/usr/bin')+':'+os.environ['PATH']
os.environ['LD_LIBRARY_PATH']=str(base/'cross/usr/lib/x86_64-linux-gnu')
src=base/'kernel28r/drivers/media'
cam=src/'platform/msm/camera_v2'
c=(cam/'camera/camera.c').read_text()
v=(src/'v4l2-core/videobuf2-core.c').read_text()
m=(cam/'msm_vb2/msm_vb2.c').read_text()
def get(s, sig):
    i=s.index('\n'+sig+'(')+1
    j=s.index('\n}',i)+2
    return s[i:j]+'\n'
s=r'''
#include <stdio.h>
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
#include <errno.h>
#include <assert.h>
#include <time.h>
#include <sys/time.h>
#include <string.h>
#include <stdlib.h>
#define __user
#include "msmb_camera.h"
_Static_assert(sizeof(struct timeval)==8,"ARM timeval");
_Static_assert(sizeof(struct v4l2_requestbuffers)==20,"ARM reqbufs");
_Static_assert(sizeof(struct v4l2_buffer)==68,"ARM V4L2 buffer");
_Static_assert(sizeof(struct v4l2_event)==128,"ARM V4L2 event");
_Static_assert(sizeof(struct msm_v4l2_event_data)==64,"ARM event data");
#define container_of(ptr,type,member) ((type *)((char *)(ptr)-offsetof(type,member)))
struct list_head { struct list_head *next,*prev; };
#define INIT_LIST_HEAD(l) do { (l)->prev=(l)->next=(l); } while(0)
static inline void list_add_tail(struct list_head *new,struct list_head *head) {
  struct list_head *p=head->prev;
  head->prev=new; new->next=head; new->prev=p; p->next=new;
}
#define list_for_each_entry(pos,head,member) \
  for(pos=container_of((head)->next,__typeof__(*pos),member); \
  &pos->member!=(head); pos=container_of(pos->member.next,__typeof__(*pos),member))
#define spin_lock_irqsave(lock,flags) do { (flags)=0; } while(0)
#define spin_unlock_irqrestore(lock,flags) ((void)(flags))
#define atomic_set(x,y) (*(x)=(y))
#define atomic_inc(x) (++*(x))
#define atomic_read(x) (*(x))
#define wake_up_all(x) ((void)0)
#define call_memop(...) ((void)0)
#define call_qop(q,op,args...) (((q)->ops->op)?((q)->ops->op(args)):0)
#define dprintk(...) ((void)0)
#define WARN_ON(x) (x)
#define min_t(t,a,b) ((t)(a) < (t)(b) ? (t)(a) : (t)(b))
#define kfree(x) free(x)
#define __vb2_free_mem(q,n) ((void)0)
#define __vb2_cleanup_fileio(q) ((void)0)
#define __buffers_in_use(q) false
#define __vb2_queue_alloc(...) (abort(),0)
#define MSM_POST_EVT_TIMEOUT 5000
#define fh_to_private(f) ((struct camera_v4l2_private *)(f))
enum {VB2_BUF_STATE_DEQUEUED,VB2_BUF_STATE_QUEUED,VB2_BUF_STATE_ACTIVE};
struct vb2_buffer;
struct vb2_queue;
struct vb2_ops {
 void (*buf_queue)(struct vb2_buffer*);
 void (*buf_cleanup)(struct vb2_buffer*);
 int (*start_streaming)(struct vb2_queue*,int);
 int (*stop_streaming)(struct vb2_queue*);
 int (*queue_setup)(struct vb2_queue*,void*,unsigned*,unsigned*,unsigned*,void**);
};
struct vb2_buffer {
 struct vb2_queue *vb2_queue;
 struct list_head queued_entry;
 unsigned state,num_planes;
 struct {int dbuf_mapped;} planes[VIDEO_MAX_PLANES];
};
struct msm_vb2_buffer {struct vb2_buffer vb2_buf;struct list_head list;int in_freeq;};
struct vb2_queue {
  struct vb2_ops *ops;
  struct list_head queued_list,done_list;
  unsigned num_buffers,streaming,fileio,memory,type,queued_count;
  unsigned plane_sizes[VIDEO_MAX_PLANES];
  void *alloc_ctx[VIDEO_MAX_PLANES];
  struct vb2_buffer *bufs[VIDEO_MAX_FRAME];
};
struct msm_stream {struct list_head queued_list;};
struct camera_v4l2_private {struct vb2_queue vb2_q; unsigned stream_id;};
struct file {struct camera_v4l2_private *private_data;};
static struct msm_stream stream;
static int exists,missing,calls,ack_rc,ack_status;
static struct msm_stream *msm_get_stream_from_vb2q(struct vb2_queue *q) {
  return exists?&stream:NULL;
}
#define pr_err(fmt,...) do { if (strstr(fmt,"NULL stream")) missing++; } while(0)
static void camera_pack_event(struct file *fp,int evt,int command,int arg,struct v4l2_event *event){
    memset(event,0,sizeof(*event));
    ((struct msm_v4l2_event_data *)event->u.data)->command=command;
}
static int msm_post_event(struct v4l2_event*e,int timeout) {
  calls++; ((struct msm_v4l2_event_data*)e->u.data)->status=ack_status; return ack_rc;
}
'''
for src,sigs in [(m,['static void msm_vb2_buf_queue','static void msm_vb2_buf_cleanup']),
                 (v,['static void __vb2_queue_free','static int __reqbufs','static void __enqueue_in_driver',
                     'static void __vb2_dqbuf','static void __vb2_queue_cancel','int vb2_streamon','int vb2_streamoff',
                     'void vb2_queue_release']),
                 (c,['static int camera_check_event_status','static int camera_v4l2_streamon',
                     'static int camera_v4l2_streamoff'])]:
    for sig in sigs:s+=get(src,sig)
orig=get(c,'static int camera_v4l2_streamon')
fix=orig.replace('camera_v4l2_streamon(', 'candidate_streamon(').replace(
    'camera_pack_event(filep,','if (rc < 0) return rc;\n\tcamera_pack_event(filep,').replace(
    'rc = camera_check_event_status(&event);','rc = camera_check_event_status(&event);\n\tif (rc < 0) vb2_streamoff(&sp->vb2_q, buf_type);')
s+=fix
s+=r'''
static struct vb2_ops ops={.buf_queue=msm_vb2_buf_queue,.buf_cleanup=msm_vb2_buf_cleanup};
static struct camera_v4l2_private sp;
static struct vb2_queue *q=&sp.vb2_q;
static struct file fp={&sp};
static struct v4l2_requestbuffers req={.type=V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE,.memory=V4L2_MEMORY_USERPTR,.count=0};
static void setup(unsigned n) {
  memset(&sp,0,sizeof(sp));sp.stream_id=2;
  calls=missing=ack_rc=0; ack_status=MSM_CAMERA_CMD_SUCESS;
  exists=1; INIT_LIST_HEAD(&stream.queued_list);
  q->type=req.type;q->memory=req.memory;q->ops=&ops;
  q->num_buffers=n; INIT_LIST_HEAD(&q->queued_list);INIT_LIST_HEAD(&q->done_list);
  for(unsigned i=0;i<n;i++) {
    struct vb2_buffer *b=calloc(1,sizeof(struct msm_vb2_buffer));
    assert(b); b->vb2_queue=q; b->state=VB2_BUF_STATE_QUEUED;b->num_planes=2;
    list_add_tail(&b->queued_entry,&q->queued_list);q->bufs[i]=b;
  }
}
static void release(void) {exists=0;vb2_queue_release(q);}
static unsigned pending(void) {
  unsigned count=0;
  for(struct list_head *p=stream.queued_list.next; p!=&stream.queued_list; p=p->next) {
    assert(count<VIDEO_MAX_FRAME); count++;
  }
  return count;
}
int main(void){
  for(unsigned n=1;n<=VIDEO_MAX_FRAME;n++){
    setup(n);ack_status=MSM_CAMERA_ERR_CMD_FAIL;
    int rc=camera_v4l2_streamon(&fp,&sp,req.type);
    assert(rc==-EFAULT && q->streaming && q->queued_count==n && pending()==n);
    int free_rc=__reqbufs(q,&req); assert(free_rc==-EBUSY);
    release(); assert((unsigned)missing==n);
    if(n==8)printf("ACK 0x10001, current: STREAMON=%d, REQBUFS(0)=%d, cleanup without stream=%d\n",rc,free_rc,missing);
    setup(n);ack_status=MSM_CAMERA_ERR_CMD_FAIL;
    rc=candidate_streamon(&fp,&sp,req.type); assert(rc==-EFAULT && !q->streaming && !q->queued_count);
    assert(pending()==n);
    free_rc=__reqbufs(q,&req);assert(!free_rc && !pending());
    release();assert(!missing);
    if(n==8)printf("ACK 0x10001, candidate: STREAMON=%d, REQBUFS(0)=%d, cleanup without stream=%d\n",rc,free_rc,missing);
    setup(n);assert(!candidate_streamon(&fp,&sp,req.type));assert(q->streaming);
    assert(!camera_v4l2_streamoff(&fp,&sp,req.type));assert(!q->streaming);
    assert(!__reqbufs(q,&req));release();assert(!missing);
    setup(n);assert(!candidate_streamon(&fp,&sp,req.type));
    assert(candidate_streamon(&fp,&sp,req.type)==-EBUSY && calls==1);
    assert(!camera_v4l2_streamoff(&fp,&sp,req.type));assert(!__reqbufs(q,&req));release();
    setup(n);ack_rc=-EINVAL;assert(candidate_streamon(&fp,&sp,req.type)==-EINVAL);
    assert(q->streaming && __reqbufs(q,&req)==-EBUSY);release();
    setup(n);assert(!candidate_streamon(&fp,&sp,req.type));ack_rc=-EINVAL;
    assert(camera_v4l2_streamoff(&fp,&sp,req.type)==-EINVAL);
    assert(q->streaming && __reqbufs(q,&req)==-EBUSY);release();
  }
  puts("PASS: 6 cases x 32 queue counts, mocked ACK and USERPTR, no hardware");
  return 0;
}
'''
(work/'test-vb2.c').write_text(s)
subprocess.run(['arm-linux-gnueabi-gcc','--sysroot='+str(base/'cross'),'-std=gnu11','-U_TIME_BITS','-D_TIME_BITS=32','-iquote',
   str(base/'kernel28r/include/media'),'-O2','-fno-strict-aliasing','-static','-marm','-march=armv7-a',
   '-Wall','-Werror','test-vb2.c','-o','test-vb2'],check=True)
if __name__=='__main__':subprocess.run(['qemu-arm-static','./test-vb2'],check=True)
