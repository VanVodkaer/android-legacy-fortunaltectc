/* SPDX-License-Identifier: Apache-2.0
 * Optional ARM32 gralloc0 module for the Rev11 Adreno 306.
 * Uses the upstream Qualcomm gralloc_alloc_size interface to reserve space
 * for small RGB images. No stride/dimension, format or protection changes.
 * Layout follows Android 11 hardware/libhardware/include/hardware/.
 */
#include <stddef.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <errno.h>
#include <dlfcn.h>

struct module;
struct device;
struct allocdev;
typedef const void *handle;
struct methods {
    int (*open)(const struct module *,const char *,struct device **);
};
struct module {
    uint32_t tag;
    uint16_t module_version,hal_version;
    const char *id,*name,*author;
    const struct methods *methods;
    void *dso;
    uint32_t padding[25];
};
struct gralloc {
    struct module common;
    void (*mapper[12])(void);
};
struct device {
    uint32_t tag,version;
    const struct module *module;
    uint32_t reserved[12];
    int (*close)(struct device *);
};
struct allocdev {
    struct device common;
    int (*alloc)(struct allocdev *,int,int,int,int,handle *,int *);
    int (*release)(struct allocdev *,handle);
    void *reserved[7];
};
struct ctc_device {
    struct allocdev base;
    struct allocdev *qcom;
};
_Static_assert(sizeof(struct module)==128 && sizeof(struct gralloc)==176 &&
               sizeof(struct device)==64 && sizeof(struct allocdev)==100,"ARM32 HAL layout");
static const struct gralloc *provider;
static int (*alloc_size)(struct allocdev *,int,int,int,int,handle *,int *,int);
static const struct methods ops;
__attribute__((visibility("default"))) struct gralloc HMI={
    .common={.tag=0x48574d54,.id="gralloc",.name="CTC Rev11 gralloc",.methods=&ops}
};
#ifdef CTC_TRIAL
extern int __android_log_print(int,const char*,const char*,...);
#endif

static int small_surface(int w,int h,int fmt,unsigned int usage) {
    /* Plain RGB(A), no protected, camera, video or private heap flags. */
    return w==1 && h==1 && fmt==1 && (usage==0x200 || usage==0x300);
}
static int ctc_alloc(struct allocdev *d,int w,int h,int fmt,int usage,
                     handle *out,int *stride) {
    struct allocdev *real=((struct ctc_device *)d)->qcom;
#ifdef CTC_TRIAL
    if (w>0 && h>0 && w<=128 && h<=128) {
        static int remaining=48;
        if (__sync_fetch_and_sub(&remaining,1)>0)
            __android_log_print(5,"CTCGralloc","w=%d h=%d fmt=%d usage=%x padded=%d",
                w,h,fmt,usage,(alloc_size!=NULL) && small_surface(w,h,fmt,usage));
    }
#endif
    if (alloc_size && small_surface(w,h,fmt,usage)) {
        return alloc_size(real,w,h,fmt,usage,out,stride,5242880);
    }
    return real->alloc(real,w,h,fmt,usage,out,stride);
}
static int ctc_release(struct allocdev *d,handle buf) {
    struct allocdev *real=((struct ctc_device *)d)->qcom;
    return real->release(real,buf);
}
static int ctc_close(struct device *d) {
    struct ctc_device *self=(struct ctc_device *)d;
    int rc=self->qcom->common.close(&self->qcom->common);
    free(self);
    return rc;
}
static int ctc_open(const struct module *m,const char *name,struct device **out) {
    if (!m || !name || !out || !provider) return -EINVAL;
    if (strcmp(name,"gpu0"))
        return provider->common.methods->open(&provider->common,name,out);
    struct device *dev=NULL;
    int rc=provider->common.methods->open(&provider->common,name,&dev);
    if (rc || !dev) return rc ? rc : -ENODEV;
    struct allocdev *real=(struct allocdev *)dev;
    if (!alloc_size || !dev->close || !real->alloc || !real->release) {
        *out=dev;
        return 0;
    }
    struct ctc_device *self=calloc(1,sizeof(*self));
    if (!self) { dev->close(dev); return -ENOMEM; }
    self->qcom=real;
    self->base.common=*dev;
    self->base.common.module=m;
    self->base.common.close=ctc_close;
    self->base.alloc=ctc_alloc;
    self->base.release=ctc_release;
    *out=&self->base.common;
    return 0;
}
static const struct methods ops={ctc_open};
#ifndef CTC_TEST
__attribute__((constructor)) static void start(void) {
    void *lib=dlopen("/vendor/lib/hw/gralloc.msm8916.so",RTLD_NOW|RTLD_LOCAL);
    if (!lib) return;
    const struct gralloc *orig=dlsym(lib,"HMI");
    if (!orig || !orig->common.id || strcmp(orig->common.id,"gralloc") ||
        !orig->common.methods || !orig->common.methods->open) return;
    provider=orig;
    alloc_size=dlsym(lib,"_ZN7gralloc13gpu_context_t18gralloc_alloc_sizeEP14alloc_device_tiiiiPPK13native_handlePii");
    /* This pinned mapper uses only the gralloc0 public entry points. The
     * original open method receives its private module for all device types. */
    HMI=*orig;
    HMI.common.methods=&ops;
    HMI.common.name="CTC Rev11 Adreno 306 gralloc";
#ifdef CTC_TRIAL
    __android_log_print(5,"CTCGralloc","Adreno 306 provider ready, size API=%d",alloc_size!=NULL);
#endif
}
#endif
