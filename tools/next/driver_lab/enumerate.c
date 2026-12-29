/* SPDX-License-Identifier: Apache-2.0
 * Only for testing legacy 32-bit libhardware on a networkless virtual 12L guest.
 * Fixed modules, no device open, sensor activation, ioctl or input capture.
 */
#include <dlfcn.h>
#include <stdio.h>
#include <unistd.h>
#include <string.h>
#include <sys/system_properties.h>
#include <sys/utsname.h>
#include "details.h"

static int same_property(const char *key,const char *value) {
    char data[PROP_VALUE_MAX]={0};
    return __system_property_get(key,data)>0 && !strcmp(data,value);
}
static int inspect(const char *file) {
    void *p=dlopen(file,RTLD_NOW|RTLD_LOCAL);
    if(!p) {
        fprintf(stderr,"ENUM_FAIL file=%s reason=%s\n",file,dlerror());
        return 1;
    }
    if(!dlsym(p,HAL_MODULE_INFO_SYM_AS_STR))return 1;
    report_module(file,p);
    return 0;
}
int main(void) {
    struct utsname u;
    if(sizeof(void*)!=4 || uname(&u) || (strcmp(u.machine,"aarch64") && strcmp(u.machine,"armv8l")) ||
        strcmp(u.release,"3.10.28-ctc64-rev11-virt") ||
        !same_property("ro.hardware","ctcvirt") || !same_property("ro.product.device","ctcvirt64") ||
        !same_property("ro.board.platform","ctcvirt") || !same_property("ro.build.version.sdk","32") ||
        !same_property("ro.ctc.board","VIRTUAL-A53") || !same_property("sys.boot_completed","1"))return 7;
    alarm(15);
    const hw_module_t *h=NULL;
    int instance=same_property("ro.hardware.sensors.vendor","msm8916");
    printf("ENUM_START bits=32 board=ctcvirt selector=%s\n",instance?"msm8916":"absent");
    fflush(stdout);
    int rc=hw_get_module_by_class(SENSORS_HARDWARE_MODULE_ID,"vendor",&h);
    int matched=0;
    if(rc==0 && h && h->dso && h->tag==HARDWARE_MODULE_TAG && h->id && !strcmp(h->id,"sensors")) {
        Dl_info inf={0};
        if(dladdr((const void*)h,&inf) && inf.dli_fname) {
            printf("ENUM_PATH %s\n",inf.dli_fname);
            const char *p=strrchr(inf.dli_fname,'/');
            matched=(p && strcmp(p+1,"sensors.vendor.msm8916.so")==0);
        }
    }
    printf("ENUM_LOOKUP status=%d vendor_match=%d\n",rc,matched);
    fflush(stdout);
    int e=inspect("/vendor/lib/hw/sensors.msm8916.so");
    e+=inspect("/vendor/lib/hw/sensors.vendor.msm8916.so");
    printf("ENUM_END failure=%d\n",e);
    fflush(stdout);
    _exit(e?1:0);
}
