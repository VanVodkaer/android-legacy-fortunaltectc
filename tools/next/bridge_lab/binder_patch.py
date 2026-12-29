# SPDX-License-Identifier: GPL-2.0-only
"""Generate a Binder compatibility patch from exact R8 sources. No input edits."""
from pathlib import Path
import hashlib,sys,difflib
base='drivers/staging/android/'
sources={
'binder.c':'d8069a66a04dd0bc9762634680d8430e193c253ac217fe5c18283ebc6affad2c',
'binder_alloc.c':'6cba9b2785c7c5e04e85d160bb0d66e8659ba8305e88200900388cdcfb21bfd9',
'binder_alloc.h':'bb45cc08642b05c49392f864d6efd38545e2cdb8bfbd8ab9cca5644b6acc60bf',
'uapi/binder.h':'c35c424c396ac1688ad3a77607c5dc415d07f27a8ebcad87e4b801a74c3fa289'}
def check(b,msg):
    if not b:raise ValueError(msg)
def changes(tree,f,ops):
    path=base+f
    data=(tree/path).read_bytes()
    check(hashlib.sha256(data).hexdigest()==sources[f],f)
    original=data.decode()
    new=original
    for before,after in ops:
        check(new.count(before)==1,(path,before))
        new=new.replace(before,after)
    return ''.join(difflib.unified_diff(original.splitlines(True),new.splitlines(True),'a/'+path,'b/'+path))
def append(before,extra):return (before,before+extra)
scan=r'''/* This follows the Linux Binder per-pool pressure check. No tree walk
 * while there is free async space or the current interval was reported.
 * All size and owner bookkeeping is protected by alloc->mutex.
 */
static bool ctc_async_detect_locked(struct binder_alloc *alloc, unsigned int tgid)
{
	struct rb_node *p;
	size_t count = 0, used = 0;

	if (!ctc_async_needs_count(&alloc->async_state, alloc->buffer_size,
				    alloc->free_async_space))
		return false;

	for (p = rb_first(&alloc->allocated_buffers); p; p = rb_next(p)) {
		struct binder_buffer *item = rb_entry(p, struct binder_buffer,
						      rb_node);

		if (!item->async_transaction || item->sender_tgid != tgid)
			continue;
		count++;
		used += binder_alloc_buffer_size(alloc, item);
		if (ctc_async_report(&alloc->async_state, alloc->buffer_size,
				     count, used))
			return true;
	}
	return false;
}

'''
ioctl=r'''	case BINDER_ENABLE_ONEWAY_SPAM_DETECTION: {
		__u32 enable;

		if (copy_from_user(&enable, ubuf, sizeof(enable))) {
			ret = -EFAULT;
			goto err;
		}
		binder_inner_proc_lock(proc);
		proc->oneway_spam_detection_enabled = !!enable;
		binder_inner_proc_unlock(proc);
		break;
	}
'''
def make(tree,dest):
    new=Path(__file__).with_name('async_state.h').read_text()
    out=[''.join(difflib.unified_diff([],new.splitlines(True),'/dev/null','b/'+base+'ctc_async_state.h'))]
    out.append(changes(tree,'uapi/binder.h',[
        append("#define BINDER_SET_CONTEXT_MGR_EXT\t_IOW('b', 13, struct flat_binder_object)",
               "\n#define BINDER_ENABLE_ONEWAY_SPAM_DETECTION _IOW('b', 16, __u32)"),
        ('''};\n\nenum binder_driver_command_protocol {''',
         '''	/* Async transaction completed. Requested one-way pressure notice. */
	BR_ONEWAY_SPAM_SUSPECT = _IO('r', 19),
};

enum binder_driver_command_protocol {''')]))
    out.append(changes(tree,'binder_alloc.h',[
        ('struct binder_transaction;\n','#include "ctc_async_state.h"\n\nstruct binder_transaction;\n'),
        append('	unsigned debug_id:28;',r'''
	/* Fill the existing four-byte alignment gap on both arm64 builds. */
	unsigned sender_tgid:31;
	unsigned oneway_spam_suspect:1;'''),
        append('	int pid;\n','	struct ctc_async_state async_state;\n')]))
    entry='struct binder_buffer *binder_alloc_new_buf_locked(struct binder_alloc *alloc,'
    out.append(changes(tree,'binder_alloc.c',[
        (entry,scan+entry),
        append('	buffer->async_transaction = is_async;',r'''
#ifdef CONFIG_ARM64
	BUILD_BUG_ON(sizeof(struct binder_buffer) != 96);
#endif
	buffer->sender_tgid = is_async ? current->tgid : 0;
	buffer->oneway_spam_suspect = 0;'''),
        append('		alloc->free_async_space -= size + sizeof(struct binder_buffer);',r'''
		buffer->oneway_spam_suspect =
			ctc_async_detect_locked(alloc, buffer->sender_tgid);'''),
        append('	alloc->pid = current->group_leader->pid;','\n	alloc->async_state.reported = false;')]))
    term='	case BINDER_SET_MAX_THREADS: {'
    out.append(changes(tree,'binder.c',[
        ('atomic_t br[_IOC_NR(BR_FAILED_REPLY) + 1];','atomic_t br[_IOC_NR(BR_ONEWAY_SPAM_SUSPECT) + 1];'),
        append('		BINDER_WORK_TRANSACTION_COMPLETE,','\n		BINDER_WORK_TRANSACTION_ONEWAY_SPAM_SUSPECT,'),
        append('	int deferred_work;\n	bool is_dead;','\n	bool oneway_spam_detection_enabled; /* inner_lock */'),
        ('	tcomplete->type = BINDER_WORK_TRANSACTION_COMPLETE;',r'''	tcomplete->type = t->buffer->oneway_spam_suspect ?
		BINDER_WORK_TRANSACTION_ONEWAY_SPAM_SUSPECT :
		BINDER_WORK_TRANSACTION_COMPLETE;'''),
        (r'''		case BINDER_WORK_TRANSACTION_COMPLETE: {
			binder_inner_proc_unlock(proc);
			cmd = BR_TRANSACTION_COMPLETE;''',r'''		case BINDER_WORK_TRANSACTION_ONEWAY_SPAM_SUSPECT:
		case BINDER_WORK_TRANSACTION_COMPLETE: {
			cmd = proc->oneway_spam_detection_enabled &&
			      w->type == BINDER_WORK_TRANSACTION_ONEWAY_SPAM_SUSPECT ?
			      BR_ONEWAY_SPAM_SUSPECT : BR_TRANSACTION_COMPLETE;
			binder_inner_proc_unlock(proc);'''),
        (r'''				     "%d:%d BR_TRANSACTION_COMPLETE\n",
				     proc->pid, thread->pid);''',r'''				     "%d:%d %s\n", proc->pid, thread->pid,
				     cmd == BR_TRANSACTION_COMPLETE ?
				     "BR_TRANSACTION_COMPLETE" : "BR_ONEWAY_SPAM_SUSPECT");'''),
        ('		case BINDER_WORK_TRANSACTION_COMPLETE: {\n			binder_debug(BINDER_DEBUG_DEAD_TRANSACTION,',
         '		case BINDER_WORK_TRANSACTION_ONEWAY_SPAM_SUSPECT:\n		case BINDER_WORK_TRANSACTION_COMPLETE: {\n			binder_debug(BINDER_DEBUG_DEAD_TRANSACTION,'),
        (term,ioctl+term),
        ('	case BINDER_WORK_TRANSACTION_COMPLETE:\n		seq_printf',r'''	case BINDER_WORK_TRANSACTION_ONEWAY_SPAM_SUSPECT:
		seq_printf(m, "%soneway pressure notice\n", prefix);
		break;
	case BINDER_WORK_TRANSACTION_COMPLETE:
		seq_printf'''),
        ('	"BR_FAILED_REPLY"\n','	"BR_FAILED_REPLY",\n	"reserved_18",\n	"BR_ONEWAY_SPAM_SUSPECT"\n')]))
    blob=''.join(out).encode()
    with dest.open('xb') as f:f.write(blob)
    print('Binder',len(out),'files',len(blob),hashlib.sha256(blob).hexdigest())
if __name__=='__main__':make(*(Path(a) for a in sys.argv[1:]))

