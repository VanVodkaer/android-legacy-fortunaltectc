/* Minimal init for our networkless, diskless, single-CPU QEMU virt guest.
 * It never runs as Android's init or opens real hardware. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/sysinfo.h>
#include <sys/types.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <unistd.h>
#include <time.h>
#ifdef CTC_UI
#include <termios.h>
#endif
_Static_assert(sizeof(long)==8 && sizeof(void*)==8,"AArch64 required");
static __attribute__((noreturn)) void finish(int errors){
    printf("CTC_GUEST_%s\n",errors ? "FAILED" : "PASSED");
    fflush(NULL);
    reboot(RB_POWER_OFF);
    _exit(1);
}
static void need(int ok,const char *label){
    if(!ok){perror(label);finish(1);}
}
static int run(char **av){
    pid_t pid=fork();
    need(pid>=0,"fork");
    if(pid==0){
        execv(av[0],av);
        perror(av[0]);
        _exit(90);
    }
    int status=0;
    need(waitpid(pid,&status,0)==pid,"waitpid");
    printf("CHILD %s %s status=%d\n",av[0],av[1]?av[1]:"",status);
    return status!=0;
}
int main(void){
    if(getpid()!=1)return 9;
#ifdef CTC_READONLY_SYSTEM
    if(access("/dev/console",F_OK)!=0 && mount("devtmpfs","/dev","devtmpfs",MS_NOSUID,"mode=755")<0)return 8;
#else
    if(mount("devtmpfs","/dev","devtmpfs",MS_NOSUID,"mode=755")<0)return 8;
#endif
    int uart=open("/dev/console",O_RDWR|O_NOCTTY);
    if(uart<0)return 7;
    for(int i=0;i<3;i++)dup2(uart,i);
    if(uart>=3)close(uart);
    setvbuf(stdout,NULL,_IONBF,0);
    need(mount("proc","/proc","proc",MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL)==0,"proc");
    need(mount("sysfs","/sys","sysfs",MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL)==0,"sys");
#ifdef CTC_READONLY_SYSTEM
    need(mount("tmpfs","/data","tmpfs",MS_NOSUID|MS_NODEV,"size=24m,mode=0755")==0,"data");
    need(mkdir("/data/local",0755)==0 && mkdir("/data/local/tmp",0700)==0,"tmp");
    need(mkdir("/data/dalvik-cache",0755)==0 && mkdir("/data/dalvik-cache/arm64",0755)==0,"dalvik");
#endif
    struct utsname u;
    struct sysinfo mem;
    need(uname(&u)==0 && sysinfo(&mem)==0 && !strcmp(u.machine,"aarch64"),"arm64");
    if(access("/dev/binder",F_OK)!=0){
        need(mkdir("/dev/binderfs",0755)==0,"binderfs");
        need(mount("binder","/dev/binderfs","binder",MS_NOSUID|MS_NOEXEC,NULL)==0,"binder");
    }
    int proto=0;
    int b=open(access("/dev/binder",F_OK)==0?"/dev/binder":"/dev/binderfs/binder",O_RDWR|O_CLOEXEC);
    need(b>=0 && ioctl(b,_IOWR('b',9,int),&proto)==0 && proto==8,"binder version");
    close(b);
    int a=open("/dev/ashmem",O_RDWR|O_CLOEXEC);
    need(a>=0,"ashmem");
    close(a);
    printf("CTC_KERNEL arch=%s release=%s word=%zu cpus=%ld ram_kib=%lu binder=%d ashmem=1\n",
        u.machine,u.release,8*sizeof(void*),sysconf(_SC_NPROCESSORS_ONLN),
        mem.totalram*mem.mem_unit/1024,proto);
    setenv("PATH","/system/bin",1);
    setenv("ANDROID_ROOT","/system",1);
    setenv("ANDROID_DATA","/data",1);
    setenv("ANDROID_ART_ROOT","/apex/com.android.art",1);
    setenv("ANDROID_I18N_ROOT","/apex/com.android.i18n",1);
    setenv("ANDROID_TZDATA_ROOT","/apex/com.android.tzdata",1);
    setenv("TMPDIR","/data/local/tmp",1);
#ifdef CTC_UI
    int errors=0;
    struct termios t;
    need(tcgetattr(0,&t)==0,"uart read");
    t.c_lflag &= ~(ECHO|ECHONL|ECHOE|ECHOK|ICANON|ISIG);
    t.c_iflag &= ~(IXON|IXOFF|ICRNL|INLCR);
    t.c_cc[VMIN]=1;
    t.c_cc[VTIME]=0;
    need(tcsetattr(0,TCSANOW,&t)==0,"uart write");
    puts("WEICHI START_ART");
#else
    char *test[]={"/lp64",NULL};
    int errors=run(test);
    char *machine[]={"/system/bin/toybox","uname","-m",NULL};
    char *word[]={"/system/bin/toybox","getconf","LONG_BIT",NULL};
    char *check[]={"/system/bin/toybox","sha256sum","/lp64",NULL};
    errors+=run(machine);
    errors+=run(word);
    errors+=run(check);
    char *native[]={"/system/bin/ctc64",NULL};
    errors+=run(native);
#endif
#ifdef CTC_MOBILE_ART
    setenv("BOOTCLASSPATH","/apex/com.android.art/javalib/core-oj.jar:/apex/com.android.art/javalib/core-libart.jar:/apex/com.android.art/javalib/okhttp.jar:/apex/com.android.art/javalib/bouncycastle.jar:/apex/com.android.art/javalib/apache-xml.jar:/apex/com.android.i18n/javalib/core-icu4j.jar:/apex/com.android.conscrypt/javalib/conscrypt.jar",1);
    char *dex[]={"/apex/com.android.art/bin/dalvikvm64","-Xint","-Xusejit:false","-Xms4m","-Xmx36m","-Xnorelocate","-cp",
#ifdef CTC_UI
        "/system/app/Weichi/Weichi.apk","org.ctclab.bits.Engine",
#else
        "/classes.jar","CtcRuntime",
#endif
        NULL};
    errors+=run(dex);
#endif
    finish(errors);
}

