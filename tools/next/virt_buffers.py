"""Prepare the virtual target only: share buffers between processes via ashmem.
Keep framebuffer mapping in the composer. Never pass process-local VFB pointers.
"""
from pathlib import Path
import os
module=Path('hardware/libhardware/modules/gralloc')
def patch(root):
    name=module/'gralloc.cpp'
    s=(root/name).read_text()
    anchor='    if (usage & GRALLOC_USAGE_HW_FB) {'
    assert s.count(anchor)==1
    s=s.replace(anchor,'''    // QEMU only. The graphics allocator and fbdev composer are separate
    // processes. Use the existing fb_post copy path and share ordinary buffers.
    usage &= ~GRALLOC_USAGE_HW_FB;
'''+anchor)
    yield name,s
    name=module/'framebuffer.cpp'
    s=(root/name).read_text()
    i=s.index('        void* fb_vaddr;')
    j=s.index('        m->base.unlock(&m->base, buffer);',i)
    assert 'memcpy(fb_vaddr, buffer_vaddr,' in s[i:j]
    s=s[:i]+'''        // VFB runs in packed RGBA8888. Never copy padding past a buffer.
        if (m->info.bits_per_pixel != 32 || m->info.xres == 0 ||
            (m->info.xres & 1u) || m->finfo.line_length == 0 ||
            m->finfo.line_length / 4 != m->info.xres ||
            m->finfo.line_length % 4 != 0 ||
            m->info.yres > m->finfo.smem_len / m->finfo.line_length)
            return -EINVAL;
        const size_t count = size_t(m->finfo.line_length) * m->info.yres;
        if (!count || hnd->size <= 0 || count > size_t(hnd->size))
            return -EINVAL;
        void* fb_vaddr = nullptr;
        void* buffer_vaddr = nullptr;
        int rc = m->base.lock(&m->base, m->framebuffer, GRALLOC_USAGE_SW_WRITE_RARELY,
                              0, 0, m->info.xres, m->info.yres, &fb_vaddr);
        if (rc != 0) return rc;
        rc = m->base.lock(&m->base, buffer, GRALLOC_USAGE_SW_READ_RARELY,
                          0, 0, m->info.xres, m->info.yres, &buffer_vaddr);
        if (rc != 0) {
            m->base.unlock(&m->base, m->framebuffer);
            return rc;
        }
        if (!fb_vaddr || !buffer_vaddr) {
            m->base.unlock(&m->base, buffer);
            m->base.unlock(&m->base, m->framebuffer);
            return -EINVAL;
        }
        memcpy(fb_vaddr, buffer_vaddr, count);
'''+s[j:]
    yield name,s
if __name__=='__main__':
    lab=Path(os.environ['LAB']).resolve()
    for name,data in patch(lab/'los19'):
        f=lab/'virtual32/soft-build/layer'/name
        f.parent.mkdir(exist_ok=True,parents=True)
        if not f.exists() or f.read_text()!=data:f.write_text(data)

