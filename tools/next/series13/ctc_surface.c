/* SPDX-License-Identifier: MIT
 * QEMU only. Softpipe surfaces shared with the Android 12L default linear gralloc.
 * Supports one zero-modifier plane, 2D arrays of pixels, no hardware handles.
 */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <limits.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#ifdef __ANDROID__
#include <cutils/ashmem.h>
#include <android/log.h>
#define CTC_DIAG(...) __android_log_print(ANDROID_LOG_WARN,"CtcSoftpipe",__VA_ARGS__)
#else
#define CTC_DIAG(...) ((void)0)
#endif
#include "pipe/p_compiler.h"
#include "pipe/p_format.h"
#include "pipe/p_state.h"
#include "util/u_inlines.h"
#include "util/format/u_format.h"
#include "frontend/sw_winsys.h"
#include "frontend/drm_driver.h"
#include "kms_dri_sw_winsys.h"

struct ctc_target {
   unsigned stride;
   size_t len;
   void *pixels;
   int fd;
   unsigned offset;
   bool writable;
};

static bool ctc_supported(struct sw_winsys *ws, unsigned usage, enum pipe_format fmt)
{
   return fmt != PIPE_FORMAT_NONE && util_format_get_blockwidth(fmt) == 1 &&
          util_format_get_blockheight(fmt) == 1 && util_format_get_blocksize(fmt) > 0;
}

static bool ctc_layout(unsigned width, unsigned height, unsigned bytes,
                       unsigned pitch, unsigned offset, size_t *len)
{
   if (!width || !height || !bytes || width > 16384 || height > 16384 || bytes > 16)
      return false;
   if ((uint64_t)width * bytes > pitch || pitch > (1u << 20) || (offset % bytes))
      return false;
   uint64_t need = (uint64_t)pitch * height + offset;
   if (need > (256u << 20)) return false;
   *len = (size_t)need;
   return true;
}

static struct sw_displaytarget *ctc_map_fd(int fd, size_t length, unsigned offset,
                                          unsigned pitch, unsigned *stride)
{
   struct stat st;
   int flags;
   if (fd < 0 || fstat(fd, &st) || (flags = fcntl(fd,F_GETFL)) < 0 ||
       (flags & O_ACCMODE)==O_WRONLY || !length || !stride || !pitch || offset>=length)
      return NULL;
   int64_t size=-1;
   if (S_ISREG(st.st_mode)) size=st.st_size;
#ifdef __ANDROID__
   else if (S_ISCHR(st.st_mode) && ashmem_valid(fd)==1) size=ashmem_get_size_region(fd);
#endif
   if (size<0 || (uint64_t)size<length) {
      CTC_DIAG("Unsupported plane type=%o bytes=%lld requested=%zu",st.st_mode&S_IFMT,(long long)size,length);
      return NULL;
   }
   struct ctc_target *t = calloc(1, sizeof(*t));
   if (!t) return NULL;
   t->fd = fcntl(fd,F_DUPFD_CLOEXEC,3);
   if (t->fd < 0) { free(t); return NULL; }
   t->writable = (flags & O_ACCMODE) == O_RDWR;
   t->pixels = mmap(NULL,length,PROT_READ | (t->writable ? PROT_WRITE : 0),MAP_SHARED,t->fd,0);
   if (t->pixels == MAP_FAILED) {
      CTC_DIAG("Mapping failed errno=%d bytes=%zu",errno,length);
      close(t->fd); free(t); return NULL;
   }
   t->len = length;
   t->offset = offset;
   t->stride = *stride = pitch;
   return (struct sw_displaytarget *)t;
}

static struct sw_displaytarget *ctc_new(struct sw_winsys *ws, unsigned usage,
   enum pipe_format fmt, unsigned w, unsigned h, unsigned align,
   const void *front, unsigned *stride)
{
   if (!ctc_supported(ws,usage,fmt) || !stride || !w || w>16384) return NULL;
   if (!align) align=64;
   if (align > 4096 || (align & (align-1))) return NULL;
   unsigned bpp=util_format_get_blocksize(fmt);
   unsigned pitch=((w*bpp + align - 1) / align) * align;
   size_t len;
   if (!ctc_layout(w,h,bpp,pitch,0,&len)) return NULL;
   int fd=memfd_create("ctc-softpipe",MFD_CLOEXEC | MFD_ALLOW_SEALING);
   if (fd<0) return NULL;
   struct sw_displaytarget *t=NULL;
   if (ftruncate(fd,(off_t)len)==0 && fcntl(fd,F_ADD_SEALS,F_SEAL_SHRINK | F_SEAL_GROW | F_SEAL_SEAL)==0)
      t=ctc_map_fd(fd,len,0,pitch,stride);
   close(fd);
   return t;
}
static struct sw_displaytarget *ctc_import(struct sw_winsys *ws,const struct pipe_resource *r,
                                           struct winsys_handle *wh, unsigned *stride)
{
   if (!r || !wh || !stride || wh->type!=WINSYS_HANDLE_TYPE_FD || wh->handle>INT_MAX ||
       r->depth0!=1 || r->array_size!=1 || r->last_level!=0 ||
       !ctc_supported(ws,r->bind,r->format)) {
      CTC_DIAG("Not a valid linear one-plane import");
      return NULL;
   }
   size_t length;
   if (!ctc_layout(r->width0,r->height0,util_format_get_blocksize(r->format),
                   wh->stride,wh->offset,&length)) {
      CTC_DIAG("Bad plane %u x %u pitch=%u offset=%u",r->width0,r->height0,wh->stride,wh->offset);
      return NULL;
   }
   return ctc_map_fd((int)wh->handle,length,wh->offset,wh->stride,stride);
}
static bool ctc_export(struct sw_winsys *ws,struct sw_displaytarget *dt,struct winsys_handle *wh)
{
   struct ctc_target *t=(struct ctc_target *)dt;
   if (!t || !wh || wh->type != WINSYS_HANDLE_TYPE_FD) return false;
   int fd=fcntl(t->fd,F_DUPFD_CLOEXEC,3);
   if (fd<0) return false;
   wh->handle=(unsigned)fd;
   wh->stride=t->stride;
   wh->offset=t->offset;
   wh->modifier=0;
   return true;
}
static void *ctc_access(struct sw_winsys *ws,struct sw_displaytarget *dt,unsigned flags)
{
   struct ctc_target *t=(struct ctc_target *)dt;
   if (!t || (!t->writable && (flags & PIPE_MAP_WRITE))) return NULL;
   return (char *)t->pixels + t->offset;
}
static void ctc_unmap(struct sw_winsys *ws,struct sw_displaytarget *dt) {}
static void ctc_display(struct sw_winsys *ws,struct sw_displaytarget *dt,void *priv,struct pipe_box *box) {}
static void ctc_free(struct sw_winsys *ws,struct sw_displaytarget *dt)
{
   struct ctc_target *t=(struct ctc_target *)dt;
   if (!t) return;
   munmap(t->pixels,t->len);
   close(t->fd);
   free(t);
}
static void ctc_destroy(struct sw_winsys *ws) { free(ws); }
struct sw_winsys *kms_dri_create_winsys(int fd)
{
   struct sw_winsys *ws=calloc(1,sizeof(*ws));
   if (!ws) return NULL;
   ws->destroy=ctc_destroy;
   ws->is_displaytarget_format_supported=ctc_supported;
   ws->displaytarget_create=ctc_new;
   ws->displaytarget_destroy=ctc_free;
   ws->displaytarget_from_handle=ctc_import;
   ws->displaytarget_get_handle=ctc_export;
   ws->displaytarget_map=ctc_access;
   ws->displaytarget_unmap=ctc_unmap;
   ws->displaytarget_display=ctc_display;
   return ws;
}

