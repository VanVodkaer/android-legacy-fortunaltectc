/*
 * Minimal userspace for an isolated virt machine. Only reads guest test images.
 * No network interface, attached phone or writable disk is needed.
 */
#define _GNU_SOURCE
#include <sys/types.h>
#include <sys/utsname.h>
#include <sys/mount.h>
#include <sys/ioctl.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <stdio.h>
#include <dirent.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <net/if.h>
#include <poll.h>
static int binder(void) {
    int fd = open(access("/dev/binder",F_OK)==0?"/dev/binder":"/dev/binderfs/binder", O_RDWR|O_CLOEXEC), proto = 0;
    int r = fd<0 ? -1 : ioctl(fd,_IOWR('b',9,int),&proto);
    if(fd>=0) close(fd);
    printf("NATIVE word=%zu binder=%d ok=%d\n",sizeof(void*)*8,proto,r==0 && proto==8);
    return (r==0&&proto==8)?0:1;
}
#ifdef COMPAT_CHECK
#ifdef CTC_REV11_RUNTIME
#include "virt_rev11.h"
int main(void) {int r=binder();return r | test_filter();}
#else
int main(void) {return binder();}
#endif
#else
static void die(const char *s) {perror(s); printf("RESULT FAILURE\n");fflush(NULL); reboot(RB_POWER_OFF); _exit(2);}
#ifdef CTC_ARM32_FD
#include "virt_memfd.h"
#endif
static int contains(const char *path,const char *needle) {
    char s[256]; FILE *in=fopen(path,"r");
    if(!in)return 0;
    while(fgets(s,sizeof s,in))if(strstr(s,needle)){fclose(in);return 1;}
    fclose(in);return 0;
}
#ifdef CTC_REV11_RUNTIME
#include "virt_rev11.h"
#endif
/* Network self-test within a disconnected kernel only. The only destination
 * is this guest's own randomly allocated localhost datagram socket. */
static void aosp_legacy(void) {
    const char *p="/proc/net/xt_qtaguid/ctrl";
    int fd=socket(AF_INET,SOCK_DGRAM|SOCK_CLOEXEC,0);
    if(fd<0)die("IPv4");
    struct ifreq ifr={.ifr_name="lo"};
    if(ioctl(fd,SIOCGIFFLAGS,&ifr))die("read lo");
    ifr.ifr_flags|=IFF_UP;
    if(ioctl(fd,SIOCSIFFLAGS,&ifr))die("enable lo");
    struct sockaddr_in addr={.sin_family=AF_INET,.sin_addr={.s_addr=htonl(INADDR_LOOPBACK)}};
    socklen_t len=sizeof addr;
    if(bind(fd,(struct sockaddr *)&addr,len)||getsockname(fd,(struct sockaddr *)&addr,&len))die("loopback");
    int dev=open("/dev/xt_qtaguid",O_RDWR|O_CLOEXEC);
    int ctrl=open(p,O_WRONLY|O_CLOEXEC);
    if(ctrl<0)die("qtaguid ctrl");
    char cmd[80],answer[16];
    int sz=snprintf(cmd,sizeof cmd,"t %d 4294967296 %d",fd,getuid());
    if(write(ctrl,cmd,sz)!=sz)die("qtaguid tag");
    if(sendto(fd,"CTC",3,0,(struct sockaddr *)&addr,len)!=3)die("sendto lo");
    struct pollfd sock={.fd=fd,.events=POLLIN};
    if(poll(&sock,1,1000)!=1||recv(fd,answer,sizeof answer,0)!=3||memcmp(answer,"CTC",3))die("recv lo");
    sz=snprintf(cmd,sizeof cmd,"u %d",fd);
    if(write(ctrl,cmd,sz)!=sz)die("qtaguid untag");
    close(ctrl);close(fd);
    if(dev>=0)close(dev);
    if(!contains("/proc/net/xt_qtaguid/stats","acct_tag_hex"))die("xt stats interface");
    if(!contains("/proc/net/ip_tables_matches","owner")||!contains("/proc/net/ip6_tables_matches","owner"))die("owner match");
    if(!contains("/proc/net/ip_tables_matches","quota2")||!contains("/proc/net/ip6_tables_matches","quota2"))die("quota2");
    puts("LEGACY_NET loopback=ok tag=ok untag=ok stats_header=ok owner=ipv4,ipv6 quota2=ipv4,ipv6");
}
static void mounted(const char*src,const char*dst,const char*type,unsigned long fl,const char*data){
    if(mount(src,dst,type,fl,data)!=0) die(dst);
}
static void directory(const char *p){if(mkdir(p,0755)<0 && errno!=EEXIST)die(p);}
static void firstline(const char*p){
    FILE*f=fopen(p,"r"); char line[260]; if(!f)return;
    if(fgets(line,sizeof(line),f))printf("%s %s\n",p,line);
    fclose(f);
}
static void prepare_apex(const char *src) {
    DIR *d=opendir(src);if(!d)die("apex source");
    mounted("tmpfs","/g/apex","tmpfs",MS_NOSUID|MS_NODEV,"size=2m");
    mounted("tmpfs","/g/linkerconfig","tmpfs",MS_NOSUID|MS_NODEV,"size=8m");
    FILE *fp=fopen("/g/apex/apex-info-list.xml","w");
    if(!fp)die("apex list");
    fprintf(fp,"<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<apex-info-list>\n");
    struct dirent *e;
    while((e=readdir(d))){
        if(strncmp(e->d_name,"com.",4)!=0 || e->d_type!=DT_DIR)continue;
        char from[650],to[350];
        snprintf(from,sizeof(from),"%s/%s",src,e->d_name);
        const char *module=e->d_name;
        if(!strcmp(module,"com.android.art.release")||!strcmp(module,"com.android.art.debug"))
            module="com.android.art";
        snprintf(to,sizeof(to),"/g/apex/%s",module);
        directory(to);mounted(from,to,NULL,MS_BIND,NULL);
        fprintf(fp,"<apex-info moduleName=\"%s\" modulePath=\"%s\" preinstalledModulePath=\"%s\" versionCode=\"1\" versionName=\"\" isFactory=\"true\" isActive=\"true\" />\n",module,from+2,from+2);
    }
    fprintf(fp,"</apex-info-list>\n");
    fclose(fp);closedir(d);
    /* No vendor partition or property daemon exists in this read-only harness.
       Resolve libraries only within its system, runtime and ART mounts. */
    FILE *ld=fopen("/g/linkerconfig/ld.config.txt","w");
    if(!ld)die("guest namespaces");
    fprintf(ld,"dir.lab = /system/bin/\n"
#ifdef CTC_CHECK_VENDOR
               "dir.lab = /data/local/tmp/\n"
               "dir.lab = /system/vendor/bin/\n"
               "dir.lab = /vendor/bin/\n"
#endif
               "dir.lab = /apex/com.android.art/bin/\n"
               "[lab]\n"
               "additional.namespaces = com_android_art,com_android_i18n,com_android_conscrypt\n"
               "namespace.default.isolated = true\n"
               "namespace.default.visible = true\n"
#ifdef CTC_CHECK_VENDOR
               "namespace.default.search.paths = /apex/com.android.runtime/${LIB}/bionic:/apex/com.android.art/${LIB}:/apex/com.android.i18n/${LIB}:/apex/com.android.os.statsd/${LIB}:/apex/com.android.conscrypt/${LIB}:/system/vendor/${LIB}:/system/${LIB}:/system/system_ext/${LIB}:/system/product/${LIB}:/apex/com.android.media/${LIB}:/apex/ctc-test-libs/${LIB}\n"
#else
               "namespace.default.search.paths = /apex/com.android.runtime/${LIB}/bionic:/apex/com.android.art/${LIB}:/apex/com.android.i18n/${LIB}:/apex/com.android.os.statsd/${LIB}:/apex/com.android.conscrypt/${LIB}:/system/${LIB}:/system/system_ext/${LIB}\n"
#endif
               "namespace.default.permitted.paths = /system:/apex/com.android.art:/apex/com.android.runtime:/apex/com.android.conscrypt:/apex/com.android.i18n:/data/dalvik-cache\n");
    const char *more[]={"com_android_art","com_android_i18n","com_android_conscrypt"};
    for(int n=0;n<3;n++) {
        const char *ns=more[n];
        fprintf(ld,"namespace.%s.isolated = true\nnamespace.%s.visible = true\nnamespace.%s.links = default\n"
                   "namespace.%s.link.default.shared_libs = libopenjdk.so:libopenjdkjvm.so:libopenjdkjvmti.so:libjavacore.so:libnativehelper.so:libandroidio.so:libicu_jni.so:libjavacrypto.so:libart.so:libcore_io.so\n",
                   ns,ns,ns,ns);
    }
    fclose(ld);
    directory("/g/linkerconfig/com.android.art");
    if(link("/g/linkerconfig/ld.config.txt","/g/linkerconfig/com.android.art/ld.config.txt")<0)die("art config");
}
static int run(char *const args[],int root) {
    fflush(NULL);pid_t pid=fork();if(pid<0)die("fork");
    if(!pid){
        if(root){
            if(chdir("/g")||chroot(".")||chdir("/"))_exit(125);
            setenv("PATH","/apex/com.android.art/bin:/system/bin",1);
            setenv("ANDROID_ROOT","/system",1);
            setenv("ANDROID_DATA","/data",1);
            setenv("ANDROID_ART_ROOT","/apex/com.android.art",1);
            setenv("ANDROID_RUNTIME_ROOT","/apex/com.android.runtime",1);
            setenv("ANDROID_I18N_ROOT","/apex/com.android.i18n",1);
            setenv("ANDROID_TZDATA_ROOT","/apex/com.android.tzdata",1);
            setenv("TMPDIR","/data/local/tmp",1);
            /* Android 11 ships ICU in ART ahead of okhttp. On 12L its jar moved to i18n. */
            const char *v11="/apex/com.android.art/javalib/core-oj.jar:/apex/com.android.art/javalib/core-libart.jar:/apex/com.android.art/javalib/core-icu4j.jar:/apex/com.android.art/javalib/okhttp.jar:/apex/com.android.art/javalib/bouncycastle.jar:/apex/com.android.art/javalib/apache-xml.jar:/apex/com.android.conscrypt/javalib/conscrypt.jar";
            const char *v12="/apex/com.android.art/javalib/core-oj.jar:/apex/com.android.art/javalib/core-libart.jar:/apex/com.android.art/javalib/okhttp.jar:/apex/com.android.art/javalib/bouncycastle.jar:/apex/com.android.art/javalib/apache-xml.jar:/apex/com.android.i18n/javalib/core-icu4j.jar:/apex/com.android.conscrypt/javalib/conscrypt.jar";
            setenv("BOOTCLASSPATH",access("/apex/com.android.art/javalib/core-icu4j.jar",R_OK)==0?v11:v12,1);
            if(access("/linkerconfig/ld.config.txt",R_OK)!=0)setenv("LD_LIBRARY_PATH",root==64?"/apex/com.android.runtime/lib64/bionic:/apex/com.android.art/lib64:/apex/com.android.i18n/lib64:/apex/com.android.os.statsd/lib64:/apex/com.android.conscrypt/lib64:/system/lib64:/system/system_ext/lib64":"/apex/com.android.runtime/lib/bionic:/apex/com.android.art/lib:/apex/com.android.i18n/lib:/apex/com.android.os.statsd/lib:/apex/com.android.conscrypt/lib:/system/lib:/system/system_ext/lib",1);
        }
        alarm(90);
        execv(args[0],args);perror(args[0]);_exit(126);
    }
    int status=0;
    if(waitpid(pid,&status,0)!=pid)die("wait");
    printf("EXIT %s %d\n",args[0],WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status));
    return status!=0;
}
#ifdef CTC_TEST_NETWORK
#include "virt_net_check.h"
#endif
#ifdef CTC_CHECK_VENDOR
#include "virt_hal.h"
#endif
#ifdef CTC_CHECK_QUOTA
#include "virt_quota.h"
#endif
#ifdef CTC_IIO_MOCK
#include "virt_iio.h"
#endif
static int androidtest(void){
    int r=0;

    /* This process is PID 1 of a stand-alone QEMU machine with two read-only
       virtio disks. Never reference a device outside the guest. Select order
       from the images, not from a particular virtio-mmio probe order. */
    if (getpid()!=1 || !contains("/proc/cmdline","ctc_dual_harness=12"))die("guest only");
    const char *core="/dev/vda",*board="/dev/vdb";
    mounted(core,"/g","ext4",MS_RDONLY|MS_NODEV|MS_NOSUID,"noload");
    if(access("/g/system/apex/com.android.runtime/bin/linker64",R_OK)) {
        if(umount("/g"))die("identify guest disks");
        core="/dev/vdb";board="/dev/vda";
        mounted(core,"/g","ext4",MS_RDONLY|MS_NODEV|MS_NOSUID,"noload");
    }
    mounted(board,"/brd","ext4",MS_RDONLY|MS_NODEV|MS_NOSUID,"noload");
    if(access("/g/system/apex/com.android.runtime/bin/linker64",R_OK) ||
       access("/brd/system/vendor/lib/hw/camera.msm8916.so",R_OK) ||
       access("/brd/system/apex/com.android.runtime/bin/linker64",R_OK)==0)die("guest disk layout");
    mounted("/brd/system/vendor/lib","/g/system/vendor/lib",NULL,MS_BIND,NULL);
    mounted("/brd/system/vendor/bin","/g/system/vendor/bin",NULL,MS_BIND,NULL);
    printf("CROSS_DISKS dual=%s board=%s mode=readonly vendor=lib,bin\n",core,board);

    mounted("/dev","/g/dev",NULL,MS_BIND,NULL);
    mounted("/proc","/g/proc",NULL,MS_BIND,NULL);
    mounted("/sys","/g/sys",NULL,MS_BIND,NULL);
    mounted("tmpfs","/g/data","tmpfs",MS_NOSUID|MS_NODEV,"size=256m");
    directory("/g/data/local");directory("/g/data/local/tmp");directory("/g/data/dalvik-cache");
    directory("/g/data/dalvik-cache/arm64"); directory("/g/data/dalvik-cache/arm");
    const char *apex=access("/g/system/system_ext/apex/com.android.runtime",F_OK)==0?"/g/system/system_ext/apex":"/g/system/apex";
    prepare_apex(apex);

    if(access("/g/apex/com.android.runtime/bin/linker64",R_OK) ||
       access("/g/apex/com.android.runtime/bin/linker",R_OK))die("dual Android runtime");
    directory("/g/apex/ctc-test-libs");directory("/g/apex/ctc-test-libs/lib");
    const char *needed[]={
        "/system/lib/android.hardware.audio.common@7.0-enums.so",
        "/system/lib/android.hardware.audio.common@7.0-util.so",
        "/system/lib/android.hardware.audio.common@7.0.so",
        "/system/lib/android.hardware.audio.effect@7.0-util.so",
        "/system/lib/android.hardware.audio.effect@7.0.so",
        "/system/lib/android.hardware.audio@7.0-util.so",
        "/system/lib/android.hardware.audio@7.0.so",
        "/system/lib/android.hardware.camera.device@1.0.so",
        "/system/lib/android.hardware.camera.device@3.3.so",
        "/system/lib/android.hardware.camera.device@3.4.so",
        "/system/lib/android.hardware.camera.device@3.5.so",
        "/system/lib/android.hardware.camera.device@3.6.so",
        "/system/lib/android.hardware.camera.provider@2.4.so",
        "/system/lib/android.hardware.gatekeeper@1.0.so",
        "/system/lib/android.hardware.graphics.composer@2.1.so",
        "/system/lib/android.hardware.keymaster@3.0.so",
        "/system/lib/android.hardware.nfc@1.0.so",
        "/system/lib/android.hardware.power-V1-ndk_platform.so",
        "/system/lib/android.hardware.radio.deprecated@1.0.so",
        "/system/lib/android.hardware.security.keymint-V1-ndk_platform.so",
        "/system/lib/android.hardware.security.secureclock-V1-ndk_platform.so",
        "/system/lib/android.hardware.soundtrigger@2.0-core.so",
        "/system/lib/android.hardware.soundtrigger@2.0.so",
        "/system/lib/android.hardware.soundtrigger@2.1.so",
        "/system/lib/android.hardware.soundtrigger@2.2.so",
        "/system/lib/android.hardware.soundtrigger@2.3.so",
        "/system/lib/android.hardware.usb@1.0.so",
        "/system/lib/android.hardware.wifi.hostapd@1.0.so",
        "/system/lib/android.hardware.wifi.hostapd@1.1.so",
        "/system/lib/android.hardware.wifi.hostapd@1.2.so",
        "/system/lib/android.hardware.wifi.hostapd@1.3.so",
        "/system/lib/android.hardware.wifi.supplicant@1.0.so",
        "/system/lib/android.hardware.wifi.supplicant@1.1.so",
        "/system/lib/android.hardware.wifi.supplicant@1.2.so",
        "/system/lib/android.hardware.wifi.supplicant@1.3.so",
        "/system/lib/android.hardware.wifi.supplicant@1.4.so",
        "/system/lib/android.hardware.wifi@1.0.so",
        "/system/lib/android.hardware.wifi@1.1.so",
        "/system/lib/android.hardware.wifi@1.2.so",
        "/system/lib/android.hardware.wifi@1.3.so",
        "/system/lib/android.hardware.wifi@1.4.so",
        "/system/lib/android.hardware.wifi@1.5.so",
        "/system/lib/android.system.keystore2-V1-ndk_platform.so",
        "/system/lib/android.system.wifi.keystore@1.0.so",
        "/system/lib/libaudioroute.so",
        "/system/lib/libbinderdebug.so",
        "/system/lib/libboringssl-compat.so",
        "/system/lib/libcppbor_external.so",
        "/system/lib/libcppcose_rkp.so",
        "/system/lib/libexif.so",
        "/system/lib/libgps.utils.so",
        "/system/lib/libkeymaster3device.so",
        "/system/lib/libkeymaster_messages.so",
        "/system/lib/libkeymaster_portable.so",
        "/system/lib/libloc_core.so",
        "/system/lib/libnl.so",
        "/system/lib/libpuresoftkeymasterdevice.so",
        "/system/lib/libsoft_attestation_cert.so",
        "/system/lib/libsoftkeymasterdevice.so",
        "/system/lib/libtinyalsav2.so",
        "/system/lib/libwifi-system-iface.so",
        "/system/lib/libyuv.so",
        "/system/lib/libz_stable.so",
        "/system/system_ext/lib/android.hardware.graphics.composer@2.1-resources.so",
        "/system/system_ext/lib/vendor.lineage.touch@1.0.so",
        "/system/system_ext/lib/vendor.qti.hardware.cryptfshw@1.0.so",
    };

    for (size_t k=0;k<sizeof(needed)/sizeof(*needed);k++) {
        char f[256],t[256];
        snprintf(f,sizeof(f),"/brd%s",needed[k]);
        snprintf(t,sizeof(t),"/g/apex/ctc-test-libs/lib/%s",strrchr(needed[k],'/')+1);
        int fd=open(t,O_CREAT|O_WRONLY|O_EXCL|O_CLOEXEC,0444);
        if(fd<0)die("lab mount point");
        close(fd);
        mounted(f,t,NULL,MS_BIND,NULL);
    }

    /* Both linkers are from the existing project builds. The 64-bit linker and
       all shared system files remain from the dual-architecture product. */
    mounted("/brd/system/apex/com.android.runtime/bin/linker",
            "/g/apex/com.android.runtime/bin/linker",NULL,MS_BIND,NULL);
    puts("CROSS_PROFILE adapted additional=66 board_linker=1");

    int arch=access("/g/apex/com.android.runtime/bin/linker64",F_OK)==0?64:32;
    printf("ANDROID read_only=1 arch=%d apex=%s\n",arch,apex);
    printf("LINKER_CONFIG system=%d ART=%d\n",!access("/g/linkerconfig/ld.config.txt",R_OK),!access("/g/linkerconfig/com.android.art/ld.config.txt",R_OK));
    char *sh[]={"/system/bin/sh","-c","echo CTC_SHELL_STARTED && /system/bin/toybox grep -E '^ro.system.(product.cpu.abilist|build.version.sdk|build.version.release)=' /system/build.prop && /system/bin/toybox uname -m",NULL};
    r |= run(sh,arch);
#ifdef CTC_CHECK_VENDOR
    if(arch!=64)die("expected dual userspace");
    r |= haltest(32);
#endif
#ifdef CTC_CHECK_QUOTA
    r |= guest_quota_test(arch);
#endif
#ifdef CTC_TEST_NETWORK
    if(access("/check-net",F_OK)==0)r|=test_policy(arch);
#endif
    if(access("/test.jar",R_OK)==0){
        int f=open("/g/data/local/tmp/test.jar",O_WRONLY|O_CREAT|O_EXCL,0444); if(f<0)die("test.jar");
        int in=open("/test.jar",O_RDONLY); if(in<0)die("guest dex");
        char bytes[16384]; ssize_t n=0;
        while((n=read(in,bytes,sizeof(bytes)))>0)if(write(f,bytes,n)!=n)die("write dex to tmpfs");
        if(n<0)die("read dex");
        close(in);close(f);
        char *java[]={arch==64?"/apex/com.android.art/bin/dalvikvm64":"/apex/com.android.art/bin/dalvikvm32","-Xms8m","-Xmx96m","-Xint","-Xusejit:false","-cp","/data/local/tmp/test.jar","CtcRuntime",NULL};
        r |= run(java,arch);
        java[0]="/apex/com.android.art/bin/dalvikvm32";
        r |= run(java,32);
    }
    return r;
}
int main(void) {
    if(getpid()!=1)return 64;
    setvbuf(stdout,NULL,_IONBF,0); setvbuf(stderr,NULL,_IONBF,0);
    mounted("devtmpfs","/dev","devtmpfs",MS_NOSUID,"mode=755");
    mounted("proc","/proc","proc",0,NULL);
    mounted("sysfs","/sys","sysfs",0,NULL);
    if(access("/dev/binder",F_OK)!=0){
        directory("/dev/binderfs");
        mounted("binder","/dev/binderfs","binder",MS_NOSUID|MS_NOEXEC,NULL);
    }
    struct utsname u;uname(&u);
    printf("GUEST %s %s cpus=%ld\n",u.release,u.machine,sysconf(_SC_NPROCESSORS_ONLN));
#ifdef CTC_ARM32_FD
    fd_region_check();
#endif
    firstline("/sys/devices/system/cpu/online");firstline("/proc/meminfo");
    int r=binder();
    if(sizeof(void*)==8){
        char*second[]={"/compat",NULL};r|=run(second,0);
    }
    if(!strncmp(u.release,"3.10.28",7))aosp_legacy();
#ifdef CTC_REV11_RUNTIME
    r|=test_filter();
    int zr=test_compressed_ram();
    if(zr) { printf("ZRAM failed stage=%d errno=%d\n",zr,errno);r=1; }
    r|=user_ipc_pair(1);
    r|=user_ipc_pair(0);
#endif
#ifdef CTC_BOARD64_CHECK
    /* Registration is observable on QEMU. No emulated DSI/K2HH hardware. */
    const char *nodes[]={
        "/sys/bus/mipi-dsi/drivers/panel-samsung-ctc-rev11",
        "/sys/bus/i2c/drivers/st-accel-i2c",
        "/sys/bus/i2c/drivers/Zinitix-TS",
    };
    for(unsigned int k=0;k<sizeof(nodes)/sizeof(nodes[0]);k++){
        int ok=access(nodes[k],F_OK)==0;
        printf("REGISTERED %s=%d\n",nodes[k],ok);
        if(!ok)r=1;
    }
    char *paneltest[]={"/ctc-panel-test",NULL};
    r|=run(paneltest,0);
#ifdef CTC_IIO_MOCK
    iio_test();
#endif
#endif
    if(!access("/dev/vda",F_OK))r|=androidtest();
    printf("RESULT %s\n",r?"FAILURE":"PASS");
    sync();reboot(RB_POWER_OFF);return 0;
}
#endif

