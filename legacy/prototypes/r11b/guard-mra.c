/* Temporary early-boot diagnostics for this SM-G5309W test device.
 * Start Android unchanged. Diagnostic writer uses its own mount namespace.
 * No user files or raw block writes. Writes filtered messages to /cache only.
 */
#define _GNU_SOURCE
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/mount.h>
#include <sys/klog.h>
#include <sys/sysmacros.h>
#include <sys/wait.h>
#include <sched.h>
#include <time.h>
#include <signal.h>
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/syscall.h>
#include <linux/reboot.h>
#include <linux/memfd.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <sys/utsname.h>
#include <sys/timerfd.h>
#include <sys/mman.h>
#include <dirent.h>
#ifndef RUN
#define RUN "a"
#endif
static int fd=-1;
static char kernel[1024*512];
static int contains(const char *path,const char *key) {
  int f=open(path,O_RDONLY);
  if(f<0)return 0;
  char s[4096]; int n=(int)read(f,s,sizeof(s)-1);close(f);
  if(n<1)return 0;
  s[n]=0;return strstr(s,key)!=NULL;
}
static int allowed(const char *s) {
 if(strstr(s,"audit(") || strstr(s,"audit:") || strstr(s,"avc: denied") || strstr(s,"cma monitering:"))return 0;
 const char *redact[]={"command line","serial","deviceid","passwd","password","imei","imsi","idme","macaddr","mac addr","ssid","cookie","token","wlan_mac","keystore","android_id",NULL};
 for(int i=0;redact[i];i++)if(strcasestr(s,redact[i]))return 0;
 if(strstr(s,"CTC camera") || strstr(s,"CTC-DIAG camera")||strstr(s,"gpio index")||strstr(s,"vreg index")||
    strstr(s,"msm_sensor")||strstr(s,"msm_camera_")||strstr(s,"msm_cci_")||strstr(s,"clk index"))return 1;
 const char *diagnose[]={"coldboot","stuck","Exception","Fatal signal","sysrq","ramoops","Bad mode","Unable to handle","Stack:","Call Trace:","Process ","Comm:","Modules linked","thermal","destroy_workqueue","Restarting","msm_watchdog","fault","Restart reason","sec_debug:","!BOOM!","subsystem","earlykernel","recovery","msm_pm:",NULL};
 for(int i=0;diagnose[i];i++)if(strcasestr(s,diagnose[i]))return 1;
 const char *later[]={"pinctrl","firmware","permission","access","denied","segv","segmentation","trigger","timeout","time out","serious","stray","boot_stat","syscall","trap","aborted","abort","console","Not syncing","halt","mutex","reset","emergency","qcom,","qpnp","zinitix","gpio_keys","vibrator","restarted","starting","Notify","sec_","sysfs","warn_","__warn","alarm","pronto","cpufreq","mdp","scm_","android_usb","binder:","fatal error","lower limit","upper limit",NULL};
 for(int i=0;later[i];i++)if(strcasestr(s,later[i]))return 1;
 const char *crash[]={"wlan","WCNSS","iommu","kgsl","MDP3","MIPI","_ion_","rild","SIGABRT","BUG at","fatal","crash","abort","Unhandled","bitops","hung_task","workqueue","Workqueue","Exception stack","Backtrace:","Call trace","from [<","cut here","PID:","Stack:","CPU:","Watchdog","stack trace","pc :","flags:","Reboot","logd:",NULL};
 for(int i=0;crash[i];i++)if(strcasestr(s,crash[i]))return 1;
 const char *need[]={"panic","fatal","assert","init:","init first","init second","linker","init android","failed","unable","could not","segfault","bad syscall","Oops","Call trace","Internal error","Kernel Offset","initramfs","service '","EXT4-fs","first_stage","fs_mgr","fstab","mount","system/bin/","uevent","reboot","restarting","kill","dm-verity","SELinux:","policydb","denied","Linux version","msm_fb","mdss","Freeing unused","Waiting for","shutdown","battery:","watchdog","binder","msm_power","ramoops","lowmemorykiller","CTC-DIAG","initcall","calling  ","PC is at","LR is at","Backtrace","Unhandled fault","BUG:","[<c","[<b","timeout","irq_handler","WARNING:","halt","lockup",NULL};
 for(int i=0;need[i];i++)if(strcasestr(s,need[i]))return 1;
 return 0;
}
static int no_more_disk=0,shutdown_requested=0;
static void put_log(const char *s) {
 if(strstr(s,"Received sys.powerctl=")||strstr(s,"CTC-DIAG check finished"))shutdown_requested=1;
 if(strstr(s,"CTC-DIAG yielddisk")||strstr(s,"processing action (early-fs)"))no_more_disk=1;
 if(allowed(s)) dprintf(fd,"%.1100s%s",s,strchr(s,'\n')?"":"\n");
}
static void snapshot(void){
  int n=klogctl(3,kernel,sizeof(kernel)-1);
  if(n<1){dprintf(fd,"syslog %d\n",errno);return;}
  kernel[n]=0;
  char *x=kernel,*s;
  while((s=strsep(&x,"\n")))if(*s)put_log(s);
}
static void prior(const char *file){
  int k=open(file,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
  if(k<0){dprintf(fd,"No earlier %s (%d)\n",file,errno);return;}
  int pos=0;
  while(pos<(int)sizeof(kernel)-1){
    int n=read(k,kernel+pos,sizeof(kernel)-1-pos);
    if(n<=0)break;
    pos+=n;
  }
  close(k);
  kernel[pos]=0;
  for(int i=0;i<pos;i++)if(!kernel[i])kernel[i]='\n';
  dprintf(fd,"%s contained %d bytes\n",file,pos);
 if(!strstr(kernel,"-g5309w")&&!strstr(kernel,"CTC-DIAG")&&!strstr(kernel,"init second stage started")
    &&!strstr(kernel,"Kernel panic")&&!strstr(kernel,"Call trace:")&&!strstr(kernel,"Internal error"))return;
  dprintf(fd,"Earlier console %s:\n",file);
  char *x=kernel,*s;
  while((s=strsep(&x,"\n")))if(*s)put_log(s);
  dprintf(fd,"End earlier console\n");
}
static __attribute__((noreturn)) void return_to_cwm(void) {
 sync();
 syscall(SYS_reboot,LINUX_REBOOT_MAGIC1,LINUX_REBOOT_MAGIC2,LINUX_REBOOT_CMD_RESTART2,"recovery");
 for(;;)pause();
}
static int read_one(const char *path,char *s,size_t cap){
 int f=open(path,O_RDONLY|O_CLOEXEC);
 s[0]=0;
 if(f<0)return -1;
 int n=read(f,s,cap-1);
 close(f);
 if(n<1)return -1;
 s[n]=0;
 s[strcspn(s,"\r\n")]=0;
 return 0;
}
#ifdef TRIAL
static void test_file(const char *path,const char *data){
 int f=open(path,O_CREAT|O_WRONLY|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0644);
 if(f<0 || write(f,data,strlen(data))!=(ssize_t)strlen(data) || fchmod(f,0644))return_to_cwm();
 close(f);
}
static void setup_test(void) {
 if(mkdir("/postinstall",0755) && errno!=EEXIST)return_to_cwm();
 if(mount("tmpfs","/postinstall","tmpfs",MS_NOSUID|MS_NODEV|MS_NOEXEC,"mode=0755,size=128k"))return_to_cwm();
 test_file("/postinstall/ctc.rc",test_rc);
 test_file("/postinstall/ctc.sh",test_sh);
#ifdef PANEL
 test_file("/postinstall/manifest.xml",manifest);
#endif
}
#endif
#ifndef CONTROL
static int progress(void) {
 const char *names[]={"init","ueventd","logd","servicemanager","hwservicemanage","surfaceflinger","zygote","system_server","bootanimation","dex2oat","adbd","com.android.sys","audioserver","cameraserver",NULL};
 int counts[32]={0};
 DIR *d=opendir("/proc");
 if(!d)return 0;
 struct dirent *e;
 while((e=readdir(d))) {
   if(*e->d_name<'1'||*e->d_name>'9')continue;
   char name[64],path[320];
   snprintf(path,sizeof(path),"/proc/%s/comm",e->d_name);
   if(read_one(path,name,sizeof(name)))continue;
   for(int i=0;names[i];i++)if(!strcmp(names[i],name)){
     counts[i]++;
     if(i<=1 && counts[i]<10) {
        char chan[80];
        snprintf(path,sizeof(path),"/proc/%s/wchan",e->d_name);
        if(!read_one(path,chan,sizeof(chan)))dprintf(fd,"CTC-DIAG wait %s %s %.72s\n",name,e->d_name,chan);
     }
   }
 }
 closedir(d);
 dprintf(fd,"CTC-DIAG processes");
 for(int i=0;names[i];i++)if(counts[i])dprintf(fd," %s=%d",names[i],counts[i]);
 dprintf(fd,"\n");
 return counts[7]?3:counts[9]?2:counts[6]?1:0;
}
static int stage=0;
/* Let Android check its unmounted cache before using its own mount. */
static void yield_cache(void) {
 int mem=(int)syscall(SYS_memfd_create,"trial-log",MFD_CLOEXEC);
 if(mem<0)return_to_cwm();
 dprintf(fd,"CTC-DIAG yielding cache for second stage\n");
 fsync(fd);close(fd);fd=mem;
 if(umount("/mnt/cache"))return_to_cwm();
 stage=1;
}
static void resume_file(int last){
 if(stage!=1)return;
 const char *path="/proc/1/root/cache/ctc-early-" RUN ".log";
 struct stat sb;
 if(stat("/proc/1/root/cache",&sb)||sb.st_dev!=makedev(179,25)){
  if(!last || mount("/mnt/cache-part","/mnt/cache","ext4",MS_NOATIME|MS_NOEXEC|MS_NOSUID|MS_NODEV,NULL))return;
  path="/mnt/cache/ctc-early-" RUN ".log";
 }
 int out=open(path,O_WRONLY|O_APPEND|O_NOFOLLOW|O_CLOEXEC);
 if(out<0)return;
 int n;
 lseek(fd,0,SEEK_SET);
 while((n=read(fd,kernel,sizeof(kernel)))>0)if(write(out,kernel,n)!=n)break;
 close(fd);fd=out;stage=2;
 dprintf(fd,"CTC-DIAG resumed log\n");
}
#endif
#ifdef CONTROL
static void binder_test(const char *name) {
 char d[96],v[64];unsigned major,minor;
 snprintf(d,sizeof(d),"/sys/class/misc/%s/dev",name);
 if(read_one(d,v,sizeof(v))||sscanf(v,"%u:%u",&major,&minor)!=2||major!=10){
   dprintf(fd,"PROBE %s absent\n",name);return;
 }
 snprintf(d,sizeof(d),"/mnt/%s",name);
 int f=-1,vers=-1;
 if(mknod(d,0600|S_IFCHR,makedev(major,minor))==0)f=open(d,O_RDWR|O_CLOEXEC);
 int ret=f<0?-1:ioctl(f,_IOWR('b',9,int),&vers);
 dprintf(fd,"PROBE %s=%u:%u binder_protocol=%d err=%d\n",name,major,minor,vers,ret<0?errno:0);
 if(f>=0)close(f);
}
static void abi_test(void) {
 struct utsname name;
 if(!uname(&name))dprintf(fd,"PROBE uname %s %s\n",name.release,name.machine);
 binder_test("binder");binder_test("hwbinder");binder_test("vndbinder");
 int seccomp=prctl(PR_GET_SECCOMP,0,0,0,0);
 dprintf(fd,"PROBE seccomp=%d\n",seccomp);
 int memfd=(int)syscall(SYS_memfd_create,"compat",MFD_CLOEXEC|MFD_ALLOW_SEALING);
 int seals=memfd<0?-1:fcntl(memfd,F_ADD_SEALS,F_SEAL_SHRINK|F_SEAL_GROW);
 if(memfd>=0)close(memfd);
 dprintf(fd,"PROBE memfd=%d seals=%d\n",memfd>=0,seals);
 char v[96];
 mkdir("/mnt/selinux",0700);
 if(mount("selinuxfs","/mnt/selinux","selinuxfs",MS_NOSUID|MS_NOEXEC|MS_NODEV,NULL)==0){
   if(!read_one("/mnt/selinux/policyvers",v,sizeof(v)))dprintf(fd,"PROBE selinux_policy_max=%s\n",v);
   umount("/mnt/selinux");
 }
 if(contains("/sys/class/block/mmcblk0p24/uevent","PARTNAME=system") &&
    !mknod("/mnt/sys-part",S_IFBLK|0600,makedev(179,24))) {
   mkdir("/mnt/os",0700);
   if(!mount("/mnt/sys-part","/mnt/os","ext4",MS_RDONLY|MS_NODEV|MS_NOSUID|MS_NOEXEC,"noload")){
      int f=open("/mnt/os/sepolicy",O_RDONLY|O_CLOEXEC);
      unsigned int version=0;
      if(f>=0){if(pread(f,&version,4,16)!=4)version=0;close(f);}
      dprintf(fd,"PROBE system_ro=1 init=%d SDK30=%d policy_required=%u\n",!access("/mnt/os/system/bin/init",R_OK),
              contains("/mnt/os/system/build.prop","ro.build.version.sdk=30"),version);
      umount("/mnt/os");
   } else dprintf(fd,"PROBE system_mount_error=%d\n",errno);
 }
 const char *checks[]={"/sys/class/graphics/fb0/virtual_size","/sys/class/power_supply/battery/capacity",
  "/sys/class/power_supply/battery/temp","/sys/class/power_supply/battery/status","/sys/devices/system/cpu/online",
  "/sys/devices/soc0/soc_id","/sys/class/block/mmcblk0p24/size",NULL};
 for(int i=0;checks[i];i++)
   if(!read_one(checks[i],v,sizeof(v)))dprintf(fd,"PROBE %s=%s\n",checks[i],v);
 for(int i=0;i<30;i++){
    char d[96];snprintf(d,sizeof(d),"/sys/class/input/input%d/name",i);
    if(!read_one(d,v,sizeof(v)))dprintf(fd,"PROBE input%d=%s\n",i,v);
 }
}
#endif
static void child(int notify){
 if(unshare(CLONE_NEWNS))_exit(1);
 (void)mount("none","/",NULL,MS_PRIVATE|MS_REC,NULL);
 if(mount("proc","/proc","proc",0,NULL) || mount("sysfs","/sys","sysfs",0,NULL))_exit(2);
 if(!contains("/proc/cmdline","androidboot.bootloader=G5309WKEU1AOI1"))_exit(3);
 if(mount("tmpfs","/mnt","tmpfs",MS_NOSUID,"mode=0755"))_exit(4);
 mkdir("/mnt/cache",0700);
 if(mknod("/mnt/cache-part",0600|S_IFBLK,makedev(179,25)))_exit(5);
 int i;
 for(i=0;i<120;i++) {
   if(contains("/sys/class/block/mmcblk0p25/uevent","PARTNAME=cache") &&
      !mount("/mnt/cache-part","/mnt/cache","ext4",MS_NOATIME|MS_NOEXEC|MS_NOSUID|MS_NODEV,NULL))break;
   usleep(50000);
 }
 if(i==120)_exit(6);
#ifndef CONTROL
 char bits[40];
 if(read_one("/proc/sys/vm/mmap_rnd_bits",bits,sizeof(bits)) || strcmp(bits,"16"))_exit(26);
 int once=open("/mnt/cache/ctc-trial-" RUN,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW|O_CLOEXEC,0600);
 if(once<0 && errno==EEXIST) {
    fd=open("/mnt/cache/ctc-prior-" RUN ".log",O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW,0600);
    if(fd>=0){
     dprintf(fd,"CTC-DIAG second entry; never retry this boot\n");
     mkdir("/mnt/pstore",0700);
     if(!mount("pstore","/mnt/pstore","pstore",MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL)){
       prior("/mnt/pstore/console-ramoops-0");
       prior("/mnt/pstore/console-ramoops");
       prior("/mnt/pstore/dmesg-ramoops-0");
       prior("/mnt/pstore/dmesg-ramoops-1");
       umount("/mnt/pstore");
     }
     fsync(fd);close(fd);
    }
 }
 if(once<0)_exit(21);
 if(write(once,"CTC Android trial\n",18)!=18||fsync(once))_exit(22);
 close(once);
 sync();
#endif
 fd=open("/mnt/cache/ctc-early-" RUN ".log",O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW,0600);
 if(fd<0)_exit(7);
 dprintf(fd,"CTC initramfs " RUN " alive; cache after %d ms\n",i*50);
#ifndef CONTROL
 dprintf(fd,"PROBE mmap_rnd_bits=%s\n",bits);
 dprintf(fd,"PROBE cap_ambient=%d\n",contains("/proc/self/status","CapAmb:"));
 int timer=timerfd_create(CLOCK_BOOTTIME,TFD_CLOEXEC);
 dprintf(fd,"PROBE timerfd_boottime=%d\n",timer>=0);
 if(timer>=0)close(timer);
 else {fsync(fd);_exit(27);}
 void *mem=mmap(NULL,4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
 if(mem!=MAP_FAILED){
   int rc=prctl(0x53564d41,0UL,(unsigned long)mem,4096UL,(unsigned long)"ctc-check");
   int saved=rc?errno:0;
   dprintf(fd,"PROBE anon_name rc=%d error=%d maps=%d\n",rc,saved,contains("/proc/self/maps","[anon:ctc-check]"));
   munmap(mem,4096);
 }
#endif
 fsync(fd);
 mkdir("/mnt/pstore",0700);
 if(!mount("pstore","/mnt/pstore","pstore",MS_RDONLY|MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL)){
   prior("/mnt/pstore/console-ramoops-0");
   prior("/mnt/pstore/console-ramoops");
   prior("/mnt/pstore/dmesg-ramoops-0");
   prior("/mnt/pstore/dmesg-ramoops-1");
   umount("/mnt/pstore");
 }else dprintf(fd,"pstore not mounted (%d)\n",errno);
 prior("/proc/last_kmsg");
 fsync(fd);
 int k=-1;
 if(!mknod("/mnt/kmsg",0600|S_IFCHR,makedev(1,11)))k=open("/mnt/kmsg",O_NONBLOCK|O_RDONLY);
 if(k<0)snapshot();
 dprintf(fd,"kmsg_fd=%d system_present=%d\n",k,contains("/sys/class/block/mmcblk0p24/uevent","PARTNAME=system"));
#ifdef CONTROL
 abi_test();
#endif
 if(notify>=0) {
  if(write(notify,"1",1)!=1)_exit(8);
  close(notify);
 }
 int cap=0;
#ifndef CONTROL
 int best=0;
#endif
 for(int tick=0;tick<8100;tick++){
#ifdef CONTROL
   if(tick>=25)break;
#endif
   if(k>=0){
    for(int j=0;j<4096;j++){
     char s[8192];int n=(int)read(k,s,sizeof(s)-1);
     if(n<0 && errno==EPIPE)continue;
     if(n<1)break;
     s[n]=0;
     if(!cap||strstr(s,"CTC-DIAG")||strstr(s,"Fatal")||strstr(s,"Received sys.powerctl="))put_log(s);
    }
   }else if(tick==15||tick==45||tick==100||tick==200)snapshot();
   if(tick%20==0||(tick<250&&tick%5==0))dprintf(fd,"CTC +%d.%d s\n",tick/10,tick%10);
   if(lseek(fd,0,SEEK_CUR)>1000000)cap=1;
#ifndef CONTROL
   if(shutdown_requested) {
     dprintf(fd,"CTC-DIAG leaving cache for Android shutdown\n");
     fsync(fd);close(fd);
     _exit(0);
   }
   if(!stage&&(no_more_disk||tick>190))yield_cache();
   if(tick%5==0)resume_file(0);
   if(tick%100==0 || (tick<280 && tick%10==0)){
     int p=progress();
     if(p>best)best=p;
     if((tick>=1800 && !best)||(tick>=3600 && best==1))break;
   }
#endif
   if(tick%2==0)fsync(fd);
   usleep(100000);
 }
#ifndef CONTROL
 resume_file(1);
 dprintf(fd,"CTC-DIAG trial deadline\n");
#endif
 fsync(fd);close(fd);
 if(k>=0)close(k);
 umount("/mnt/cache");
#ifndef CONTROL
 return_to_cwm();
#endif
 _exit(0);
}
int main(int argc,char **argv,char **env){
 (void)argc;
 if(getpid()!=1)return 2;
#ifdef CONTROL
 int r=fork();
 if(r==0)child(-1);
 if(r>0)waitpid(r,0,0);
 return_to_cwm();
#endif
 int pipefd[2];
 if(!pipe2(pipefd,O_CLOEXEC)){
  int pid=fork();
  if(pid==0){
   close(pipefd[0]);
   setsid();
   child(pipefd[1]);
  }
  close(pipefd[1]);char flag;
  if(read(pipefd[0],&flag,1)!=1||flag!='1')return_to_cwm();
  close(pipefd[0]);
 }else return_to_cwm();
#ifdef TRIAL
 setup_test();
#endif
 argv[0]=(char*)"/init";
 if(rename("/init.android","/init"))return_to_cwm();
 execve("/init",argv,env);
 return_to_cwm();
}
