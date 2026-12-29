/* ARM32 Bionic diagnostic. Only launched from a no-network virtual guest.
 * Load module code and inspect metadata. Never call HAL open() or any method. */
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
int main(int argc, char **argv) {
    if(argc!=2 || strncmp(argv[1],"/vendor/lib/",12) || strstr(argv[1],".."))return 2;
    alarm(13);
    if(!strcmp(argv[1],"/vendor/lib/egl/")) {
        /* Separate smoke test of the Adreno split-driver libraries. No GPU calls. */
        const char *drivers[]={
            "libEGL_adreno.so", "libGLESv1_CM_adreno.so", "libGLESv2_adreno.so",
            "libESXEGL_adreno.so", "eglSubDriverAndroid.so",
            "libRBEGL_adreno.so", "eglsubAndroid.so"
        };
        unsigned i;
        for(i=0;i<sizeof(drivers)/sizeof(*drivers);i++){
            char path[112];
            snprintf(path,sizeof(path),"%s%s",argv[1],drivers[i]);
            if(!dlopen(path,RTLD_NOW|RTLD_LOCAL)){
                fprintf(stderr,"EGL_LOAD_ERROR %s: %s\n",path,dlerror());
                return 5;
            }
            printf("EGL_LOAD %s OK\n",path);
            fflush(stdout);
        }
        _exit(0);
    }
    void *handle=dlopen(argv[1],RTLD_NOW|RTLD_LOCAL);
    if(!handle){
        fprintf(stderr,"LOAD_ERROR %s: %s\n",argv[1],dlerror());
        return 3;
    }
    int hmi=dlsym(handle,"HMI")!=NULL;
    int ril=dlsym(handle,"RIL_Init")!=NULL;
    if((!strncmp(argv[1],"/vendor/lib/hw/",15) && !hmi) ||
       (!strncmp(argv[1],"/vendor/lib/libsec-ril",22) && !ril)){
        fprintf(stderr,"LOAD_ERROR %s: missing HAL or RIL export\n",argv[1]);
        return 4;
    }
    printf("BIONIC_LOAD %s HMI=%d RIL_Init=%d OK\n",argv[1],hmi,ril);
    fflush(stdout);
    /* Independent child for each library. Do not run hardware-specific cleanup. */
    _exit(0);
}

