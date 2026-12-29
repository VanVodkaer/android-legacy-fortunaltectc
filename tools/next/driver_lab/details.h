/* SPDX-License-Identifier: Apache-2.0
 * For the isolated offline ARM32 guest only. Never call open(), enable(),
 * activate(), poll(), send(), or any camera/recording function.
 */
#include <stdint.h>
#include <stddef.h>
#include <hardware/hardware.h>
#include <hardware/sensors.h>
#include <hardware/camera_common.h>

static void report_module(const char *path, void *library) {
    hw_module_t *h = (hw_module_t *)dlsym(library, HAL_MODULE_INFO_SYM_AS_STR);
    const char *n = strrchr(path,'/');
    if (!h || !n) return;
    n++;
    int valid=(h->tag==HARDWARE_MODULE_TAG);
    printf("DRIVER_META file=%s tag=%d class=%.30s api=%u hal=%u methods=%d bits=%u\n",
           n,valid,h->id?h->id:"-",h->module_api_version,h->hal_api_version,
           !!(h->methods && h->methods->open),(unsigned)sizeof(void*)*8);
    fflush(stdout);
    if (!valid || !h->id) return;
    if (!strcmp(h->id,SENSORS_HARDWARE_MODULE_ID)) {
        struct sensors_module_t *s=(struct sensors_module_t *)h;
        const struct sensor_t *list=NULL;
        if (!s->get_sensors_list) return;
        int count=s->get_sensors_list(s,&list);
        printf("DRIVER_LIST file=%s count=%d descriptor_bytes=%zu\n",n,count,sizeof(*list));
        fflush(stdout);
        if(count>0 && count<=64 && list){
            for(int i=0;i<count;i++){
                const struct sensor_t *m=&list[i];
                printf("SENSOR_META index=%d type=%d handle=%d delay=%d name=%.44s\n",
                    i,m->type,m->handle,m->minDelay,m->name?m->name:"-");
                fflush(stdout);
            }
        }
    }
    if (!strcmp(h->id,CAMERA_HARDWARE_MODULE_ID)) {
        camera_module_t *cam=(camera_module_t *)h;
        /* Only report the module table. No operation accesses a camera. */
        printf("CAMERA_META file=%s count_method=%d info_method=%d\n",
              n,!!cam->get_number_of_cameras,!!cam->get_camera_info);
        fflush(stdout);
    }
}
