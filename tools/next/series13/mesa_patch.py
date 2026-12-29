"""Narrow Android software-only front end for the in-memory, one-plane gralloc."""
from mesa_build import env,SD,tree,ok,project,sha
from pathlib import Path
import difflib
def modify():
    project()
    src=SD/'external/mesa3d'
    egl=Path('src/egl/drivers/dri2/platform_android.c')
    dri=Path('src/gallium/frontends/dri/dri2.c')
    buf=Path('src/gallium/winsys/sw/kms-dri/kms_dri_sw_winsys.c')
    a=(src/egl).read_text()
    a='#ifndef _GNU_SOURCE\n#define _GNU_SOURCE\n#endif\n'+a
    a=a.replace('#include <errno.h>','#include <errno.h>\n#include <sys/mman.h>')
    a=a.replace('if (!handle)\n      return 0;', 'if (!handle || handle->numFds != 1)\n      return 0;')
    i=a.index('   int pitches[4]',a.index('droid_create_image_from_prime_fds(_EGLDisplay'))
    j=a.index('\n}',i)
    a=a[:i]+'''   /* Our gralloc has one linear, memfd-backed color plane. Never assume DMA-BUF. */
   int fds[3] = { -1, -1, -1 }, offset = 0;
   if (!buf || buf->width <= 0 || buf->height <= 0 || buf->width > 16384 ||
       buf->height > 16384 || buf->stride < buf->width || buf->stride > 65536 ||
       get_native_buffer_fds(buf, fds) != 1 || is_yuv(buf->format) ||
       !dri2_dpy->image || !dri2_dpy->image->createImageFromFds)
      return NULL;
   int fourcc = get_fourcc(buf->format);
   int bytes = get_format_bpp(buf->format);
   if (fourcc == -1 || bytes <= 0 || bytes > 16) return NULL;
   int pitch = buf->stride * bytes;
   return dri2_dpy->image->createImageFromFds(dri2_dpy->dri_screen,
       buf->width, buf->height, fourcc, fds, 1, &pitch, &offset, NULL);'''+a[j:]
    i=a.index('   dri2_dpy->driver_name = loader_get_driver_for_fd(')
    j=a.index('   dri2_dpy->loader_extensions = droid_image_loader_extensions;',i)
    a=a[:i]+'''   dri2_dpy->driver_name = strdup("kms_swrast");
   if (!dri2_dpy->driver_name) return false;
'''+a[j:]
    i=a.index('   dri2_dpy->loader_extensions = droid_image_loader_extensions;',a.index('droid_load_driver('))
    j=a.index('#endif',i)
    ok('dri2_load_driver_dri3' in a[i:j] and j-i<230,'DRI3')
    a=a[:j]+a[j+6:]
    a=a.replace('device_opened = droid_open_device(disp, disp->Options.ForceSoftware);',
                '''/* Private in-memory screen. No DRM hardware is involved. */
   dri2_dpy->fd = memfd_create("ctc-software-display", MFD_CLOEXEC);
   device_opened = dri2_dpy->fd >= 0 && droid_probe_device(disp, true);''')
    a=a.replace('dev = _eglAddDevice(dri2_dpy->fd, false);','dev = _eglAddDevice(dri2_dpy->fd, true);')
    ok('device_opened = dri2_dpy' in a and 'handle->numFds != 1' in a,'Android loader diff')
    b=(src/dri).read_text()
    i=b.index('   if (drmGetCap(sPriv->fd, DRM_CAP_PRIME',b.index('dri_kms_init_screen('))
    j=b.index('\n   }',i)
    ok('dri2_from_fds' in b[i:j] and j-i<940,'driver FD import')
    b=b[:i]+'''   /* ctc_surface implements file-backed color targets, no external DMA-BUF. */
   dri2ImageExtension.createImageFromFds = dri2_from_fds;'''+b[j+5:]
    changes=[]
    for rel,text in [(egl,a),(dri,b),(buf,(env('Z13')/'ctc_surface.c').read_text())]:
        t=tree/rel
        ok(t.is_file() and t.resolve()==t,'local tree')
        orig=(src/rel).read_text()
        # Preserve the upstream license header if replacing a complete backend.
        if rel==buf:text=orig[:orig.index('#include')]+text
        if t.read_text()!=text:t.write_text(text)
        changes.extend(difflib.unified_diff(orig.splitlines(True),text.splitlines(True),fromfile='a/'+str(rel),tofile='b/'+str(rel)))
    (tree.parent/'surface.diff').write_text(''.join(changes))
    print(len(changes),sha(tree.parent/'surface.diff'))
if __name__=='__main__':modify()

