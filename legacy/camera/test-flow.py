import pathlib, runpy, subprocess,re
base=pathlib.Path.home()/'g5309w'
work=base/'build/review-ctc-cpp'
u=runpy.run_path(str(work/'test-vb2.py'))
s=u['s']; get=u['get']; m=u['m']; v=u['v']; cam=u['cam']
g=(cam/'msm_buf_mgr/msm_generic_buf_mgr.c').read_text()
p=(cam/'pproc/cpp/msm_cpp.c').read_text()
s=s.replace('int main(void){','static int test_vb2(void){')
s=s.replace('enum {VB2_BUF_STATE_DEQUEUED,VB2_BUF_STATE_QUEUED,VB2_BUF_STATE_ACTIVE};','enum vb2_buffer_state {VB2_BUF_STATE_DEQUEUED,VB2_BUF_STATE_QUEUED,VB2_BUF_STATE_ACTIVE,VB2_BUF_STATE_DONE,VB2_BUF_STATE_ERROR};')
s=s.replace('struct list_head queued_entry;', 'struct list_head queued_entry,done_entry; struct v4l2_buffer v4l2_buf;')
s=s.replace('struct msm_stream {struct list_head queued_list;', 'struct msm_stream {struct vb2_queue *vb2_q;struct list_head queued_list;')
s+=r'''
#include "msmb_pproc.h"
#define atomic_dec(x) (--*(x))
#define wake_up(...) ((void)0)
#define IS_ERR_OR_NULL(x) (!(x))
#define pr_debug(...) ((void)0)
#define CPP_DBG(...) ((void)0)
#define kzalloc(n,flags) calloc(1,(n))
#define copy_from_user(dst,src,n) (memcpy((dst),(src),(n)),0)
#define copy_to_user(dst,src,n) (memcpy((dst),(src),(n)),0)
#define ERR_COPY_FROM_USER() ((void)0)
#define do_gettimeofday(ptr) gettimeofday((ptr),NULL)
#define list_for_each_entry_safe(pos,n,head,member) \
 for(pos=container_of((head)->next,__typeof__(*pos),member),n=container_of(pos->member.next,__typeof__(*pos),member); \
   &pos->member!=(head); pos=n,n=container_of(n->member.next,__typeof__(*n),member))
static void list_del_init(struct list_head *x){
 x->next->prev=x->prev;x->prev->next=x->next;INIT_LIST_HEAD(x);
}
static struct msm_stream *msm_get_stream(int session_id, unsigned stream_id) {
 return exists && session_id==2 && stream_id==2?&stream:NULL;
}
struct msm_get_bufs {struct list_head entry; struct vb2_buffer *vb2_buf;uint32_t session_id,stream_id;};
struct msm_buf_mngr_device {
 struct list_head buf_qhead; struct {
  struct vb2_buffer *(*get_buf)(int,unsigned);
  int (*put_buf)(struct vb2_buffer*,int,unsigned);
  int (*buf_done)(struct vb2_buffer*,int,unsigned);
 } vb2_ops;
};
'''
for src,sigs in [(v,['void vb2_buffer_done']),
    (m,['static int msm_vb2_buf_finish','static struct vb2_buffer *msm_vb2_get_buf',
        'static int msm_vb2_put_buf','static int msm_vb2_buf_done']),
    (g,['static int32_t msm_buf_mngr_get_buf','static int32_t msm_buf_mngr_put_buf','static int32_t msm_buf_mngr_buf_done'])]:
    for sig in sigs:s+=get(src,sig)
s+='\n'.join(re.findall(r'^#define (?:CPP_FW_VERSION|STRIPE_BASE_FW)_.*',p,re.M))+'\n'
s+=r'''
struct msm_queue_cmd {int on_heap; struct msm_cpp_frame_info_t *command; struct list_head list_eventdata;};
struct msm_device_queue {struct msm_queue_cmd *one;};
struct cpp_device {unsigned fw_version;struct msm_device_queue processing_q,eventData_q;};
static struct msm_buf_mngr_device mgr={.vb2_ops={msm_vb2_get_buf,msm_vb2_put_buf,msm_vb2_buf_done}};
static struct msm_queue_cmd *pop(struct msm_device_queue *list) {
 struct msm_queue_cmd *a=list->one; list->one=NULL; return a;
}
#define msm_dequeue(queue,member) pop(queue)
#define msm_enqueue(queue,entry) do {assert(!(queue)->one); (queue)->one=container_of(entry,struct msm_queue_cmd,list_eventdata);} while(0)
#define v4l2_event_queue(dev,e) do {assert((e)->id==2 && (e)->type==V4L2_EVENT_CPP_FRAME_DONE);events++;} while(0)
static unsigned events;
static int msm_cpp_buffer_ops(struct cpp_device *dev,unsigned cmd,struct msm_buf_mngr_info *b){
 assert(b->session_id==2 && b->stream_id==2);
 switch(cmd) {
 case VIDIOC_MSM_BUF_MNGR_GET_BUF:return msm_buf_mngr_get_buf(&mgr,b);
 case VIDIOC_MSM_BUF_MNGR_PUT_BUF:return msm_buf_mngr_put_buf(&mgr,b);
 case VIDIOC_MSM_BUF_MNGR_BUF_DONE:return msm_buf_mngr_buf_done(&mgr,b);
 default:abort();
 }
}
static unsigned long msm_cpp_fetch_buffer_info(struct cpp_device *d,struct msm_cpp_buffer_info_t *b,unsigned sid,unsigned streamid,int *fd){
 assert(sid==2 && streamid==2);
 *fd=b->native_buff ? 61 : (int)b->index+70;
 return b->native_buff ? 0x100000UL: 0x200000UL+0x10000UL*b->index;
}
static int msm_cpp_send_frame_to_hardware(struct cpp_device *d, struct msm_queue_cmd *item) {
 assert(!d->processing_q.one);
 struct msm_cpp_frame_info_t *frame=item->command;
 uint32_t *words=frame->cpp_cmd_msg;
 assert(words[frame->msg_len-1]==0xabcdefaa);
 for(unsigned i=140;i+27<frame->msg_len;i+=27) {
  assert(words[i+5]==0x100000);
  assert(words[i+11]==0x200000+0x10000*frame->output_buffer_info[0].index);
  assert(words[i+11]==words[i+12] && words[i+12]==words[i+13] && words[i+13]==words[i+14]);
 }
 d->processing_q.one=item;
 return 0;
}
'''
s+=get(p,'static int msm_cpp_cfg')
s+=get(p[p.index('static const struct v4l2_subdev_internal_ops msm_cpp_internal_ops'):],'static int msm_cpp_notify_frame_done')
s+=r'''
int main(void) {
 _Static_assert(sizeof(struct msm_cpp_frame_info_t)==152,"ARM frame ABI");
 _Static_assert(sizeof(struct msm_buf_mngr_info)==24,"ARM generic buffer");
 _Static_assert(sizeof(struct msm_cpp_buffer_info_t)==20,"ARM CPP buffer");
 _Static_assert(offsetof(struct msm_cpp_frame_info_t,status)==80,"ARM CPP status");
 _Static_assert(sizeof(struct msm_camera_v4l2_ioctl_t)==16,"ARM CPP command");
 assert(!test_vb2());
 struct cpp_device d={.fw_version=0x10040004};
 uint32_t msg[1024];
 unsigned tested=0;
 for(unsigned n=1;n<=VIDEO_MAX_FRAME;n++) {
  setup(n);stream.vb2_q=q;INIT_LIST_HEAD(&mgr.buf_qhead);
  for(unsigned i=0;i<n;i++)q->bufs[i]->v4l2_buf.index=i;
  assert(!camera_v4l2_streamon(&fp,&sp,req.type));
  struct msm_buf_mngr_info b={.session_id=2,.stream_id=2};
  for(unsigned i=0;i<n;i++){assert(!msm_buf_mngr_get_buf(&mgr,&b));assert(b.index==i);}
  assert(msm_buf_mngr_get_buf(&mgr,&b)==-EINVAL);
  for(unsigned i=0;i<n;i++){b.index=i;assert(!msm_buf_mngr_put_buf(&mgr,&b));}
  for(unsigned id=0;id<n*8;id++) {
    int32_t status=-1;
    unsigned stripes=1+id%32;
    memset(msg,0,sizeof msg);
    msg[12]=stripes; msg[140+27*stripes]=0xabcdefaa;
    struct msm_cpp_frame_info_t frame={.frame_id=id,.inst_id=2,.identity=0x20002,
     .frame_type=MSM_CPP_REALTIME_FRAME,.timestamp={.tv_sec=123,.tv_usec=id*1000},
     .msg_len=141+27*stripes,.cpp_cmd_msg=msg,.status=&status,.input_buffer_info={.native_buff=1}};
    struct msm_camera_v4l2_ioctl_t cmd={.len=sizeof(frame),.ioctl_ptr=&frame};
    assert(!msm_cpp_cfg(&d,&cmd) && !status && cmd.trans_code==0);
    assert(!msm_cpp_notify_frame_done(&d));
    struct msm_queue_cmd *event=pop(&d.eventData_q); assert(event);
    unsigned idx=event->command->output_buffer_info[0].index;
    assert(idx==id%n);
    struct vb2_buffer *v=q->bufs[idx];
    assert(v->state==VB2_BUF_STATE_DONE && q->done_list.next==&v->done_entry);
    assert(v->v4l2_buf.sequence==id && v->v4l2_buf.timestamp.tv_usec==(int)id*1000);
    assert(q->queued_count==n-1 && mgr.buf_qhead.next==&mgr.buf_qhead);
    list_del_init(&v->done_entry); assert(!msm_vb2_buf_finish(v)); list_del_init(&v->queued_entry);
    __vb2_dqbuf(v); assert(v->state==VB2_BUF_STATE_DEQUEUED);
    list_add_tail(&v->queued_entry,&q->queued_list); v->state=VB2_BUF_STATE_QUEUED;
    __enqueue_in_driver(v); assert(pending()==n);
    free(event->command->cpp_cmd_msg);free(event->command);free(event);
    tested++;
  }
  assert(!camera_v4l2_streamoff(&fp,&sp,req.type));
  assert(!__reqbufs(q,&req)); release();assert(!missing);
 }
 assert(events==tested);
 printf("PASS: %u simulated FW 1.4 frames, 1..32 buffers, GET/PUT/BUF_DONE + frame id/timestamp/event + recycle, simulated I/O only\n",tested);
}
'''
(work/'test-flow.c').write_text(s)
subprocess.run(['arm-linux-gnueabi-gcc','--sysroot='+str(base/'cross'),'-std=gnu11','-iquote',
   str(base/'kernel28r/include/media'),'-Iabi-extra','-U_TIME_BITS','-D_TIME_BITS=32','-O2','-fno-strict-aliasing','-static','-marm','-march=armv7-a',
   '-Wall','-Werror','test-flow.c','-o','test-flow'],check=True)
subprocess.run(['qemu-arm-static','./test-flow'],check=True)
