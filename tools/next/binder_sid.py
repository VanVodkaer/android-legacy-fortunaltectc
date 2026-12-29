#!/usr/bin/env python3
"""Port Android Common's authenticated caller SID delivery to the Samsung Binder fork.
Only lab source trees can be modified. The R11.2 source and images remain read-only.
"""
from pathlib import Path
import hashlib,os,subprocess as sp,tempfile,difflib,json,sys
lab=Path(os.environ['LAB']).resolve()
base=lab.parent/'kernel11b'
d=lab/'sid32'
sub=Path('drivers/staging/android')
names=[sub/'binder.c',sub/'uapi/binder.h']
commit='35a60552944778e3b7010844d6ac41b0f0784ea2'
def digest(b):return hashlib.sha256(b).hexdigest()
def one(s,old,new):
    assert s.count(old)==1,(old[:63],s.count(old))
    return s.replace(old,new)
def prepare():
    original=(d/'inputs/sender.patch').read_bytes()
    assert digest(original)=='b2eff98f110b6097c7514a0af6bd2865268790ce3f071186464c6310424731b7'
    diff=original.decode().replace('drivers/android/binder.c',str(names[0])).replace('include/uapi/linux/android/binder.h',str(names[1]))
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        tmp=Path(tmp)
        for name in names:
            (tmp/name).parent.mkdir(exist_ok=True,parents=True)
            (tmp/name).write_bytes((base/name).read_bytes())
        q=sp.run(['patch','--batch','--fuzz=0','-p1'],cwd=tmp,text=True,capture_output=True,input=diff)
        assert q.returncode==1 and q.stdout.count('FAILED at')==4,q.stdout
        c=(tmp/names[0]).read_text()
        h=(tmp/names[1]).read_text()
        anchor=next(l for l in h.splitlines(True) if l.startswith('#define BINDER_VERSION'))
        h=one(h,anchor,anchor+"#define BINDER_SET_CONTEXT_MGR_EXT\t_IOW('b', 13, struct flat_binder_object)\n")
        c=one(c,'\tu32 secctx_sz = 0;', '''	u32 secctx_sz = 0;
	size_t ctx_space = 0;''')
        # Keep scatter/gather storage and SELinux context in separate regions.
        # The older 32-bit kernel allocator consumes size_t with a 64-bit Binder ABI.
        c=one(c,'\t\textra_buffers_size += ALIGN(secctx_sz, sizeof(u64));',
'''		if (!secctx || !secctx_sz || secctx_sz > (size_t)-1 - 7) {
			return_error = BR_FAILED_REPLY;
			return_error_param = -EINVAL;
			return_error_line = __LINE__;
			goto err_binder_alloc_buf_failed;
		}
		ctx_space = ALIGN((size_t)secctx_sz, sizeof(u64));''')
        c=one(c,'\ttrace_binder_transaction(reply, t, target_node);',
'''	if (extra_buffers_size > (size_t)-1 - ctx_space ||
	    !IS_ALIGNED(extra_buffers_size, sizeof(u64)) ||
	    tr->data_size > (size_t)-1 || tr->offsets_size > (size_t)-1) {
		return_error = BR_FAILED_REPLY;
		return_error_param = -EINVAL;
		return_error_line = __LINE__;
		goto err_binder_alloc_buf_failed;
	}

	trace_binder_transaction(reply, t, target_node);''')
        c=one(c,'\t\ttr->offsets_size, extra_buffers_size,','\t\ttr->offsets_size, extra_buffers_size + ctx_space,')
        c=one(c,'\tt->buffer->allow_user_free = 0;',
'''	if (secctx) {
		size_t offset = ALIGN((size_t)tr->data_size, sizeof(void *)) +
				ALIGN((size_t)tr->offsets_size, sizeof(void *)) +
				(size_t)extra_buffers_size;
		u8 *dest = t->buffer->data + offset;

		t->security_ctx = (uintptr_t)dest +
			binder_alloc_get_user_buffer_offset(&target_proc->alloc);
		memset(dest, 0, ctx_space);
		memcpy(dest, secctx, secctx_sz);
		security_release_secctx(secctx, secctx_sz);
		secctx = NULL;
	}
	t->buffer->allow_user_free = 0;''')
        c=one(c,'struct binder_transaction_data_secctx tr;','struct binder_transaction_data_secctx tr = { };')
        c=one(c,'copy_to_user(ptr, &tr, sizeof(tr))','copy_to_user(ptr, &tr, trsize)')
        c=one(c,'\t\tptr += sizeof(tr);\n\n\t\ttrace_binder_transaction_received(t);',
                '\t\tptr += trsize;\n\n\t\ttrace_binder_transaction_received(t);')
        assert 'sg_buf_end = sg_bufp + extra_buffers_size;' in c
        for marker in ['BR_TRANSACTION_SEC_CTX','BINDER_SET_CONTEXT_MGR_EXT','FLAT_BINDER_FLAG_TXN_SECURITY_CTX']:
            assert marker in h and marker in c
        assert 'security_binder_transaction(' in c and 'security_binder_set_context_mgr(' in c
        return {names[0]:c.encode(),names[1]:h.encode()}
def main():
    payload=prepare()
    text=''
    hashes={}
    for name,b in payload.items():
        old=(base/name).read_bytes()
        hashes[str(name)]={'before':digest(old),'after':digest(b)}
        text+=''.join(difflib.unified_diff(old.decode().splitlines(True),b.decode().splitlines(True),'a/'+str(name),'b/'+str(name)))
    (d/'binder-context.patch').write_text(text)
    (d/'binder-context.json').write_text(json.dumps({'android_common':commit,'diff_sha256':digest(text.encode()),'source':hashes},indent=2)+'\n')
    for option in sys.argv[1:]:
        dest={'virt':lab/'arm32/kernel','board':lab/'sid32/kernel'}[option]
        assert dest.resolve()==dest and dest.is_dir()
        for name,b in payload.items():
            f=dest/name
            assert f.resolve().is_relative_to(dest) and not f.samefile(base/name)
            if f.read_bytes()!=b:
                assert f.read_bytes()==(base/name).read_bytes()
                f.write_bytes(b)
    print('Android Common caller SID port',digest(text.encode()),sys.argv[1:])
if __name__=='__main__':main()

