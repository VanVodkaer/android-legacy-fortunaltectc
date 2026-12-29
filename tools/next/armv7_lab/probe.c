/* SPDX-License-Identifier: GPL-2.0-only
 * PID1 only for our diskless QEMU ARMv7 fixture. No physical board support.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/types.h>
#include <fcntl.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <sys/reboot.h>
#include <unistd.h>
#include "stat_check.h"
_Static_assert(sizeof(void*)==4,"ARMv7 only");

static int child(pid_t pid){
    int r=0;
    return pid>0 && waitpid(pid,&r,0)==pid && WIFEXITED(r) && !WEXITSTATUS(r);
}
static int pair(void){
    int f[2];
    if(pipe(f))return 81;
    pid_t s=fork();
    if(!s){
        close(f[0]);
        if(dup2(f[1],3)<0)_exit(82);
        if(f[1]!=3)close(f[1]);
        execl("/compat","compat","service","32",(char *)0);
        _exit(83);
    }
    if(s<0)return 84;
    close(f[1]);
    char c='\0';
    if(read(f[0],&c,1)!=1 || c!='Y')return 85;
    close(f[0]);
    pid_t a=fork();
    if(!a){
        execl("/compat","compat","client","32",(char *)0);
        _exit(86);
    }
    return child(a) && child(s) ? 0 : 87;
}
static int ipc(void){
    int fd=open("/dev/binder",O_RDWR|O_CLOEXEC),version=0;
    unsigned state=1;
    if(fd<0 || ioctl(fd,_IOWR('b',9,int),&version) || version!=8)return 91;
    if(ioctl(fd,_IOW('b',16,unsigned),&state))return 92;
    version=0;
    if(ioctl(fd,_IOWR('b',9,int),&version) || version!=8)return 93;
    state=0;
    if(ioctl(fd,_IOW('b',16,unsigned),&state) || close(fd))return 94;
    puts("CTC_IPC bits=32 protocol=8 notify=enabled version_after=8 disabled=1 PASS");
    return 0;
}
int main(void){
    struct utsname u;
    if(getpid()!=1 || uname(&u) || strcmp(u.release,"3.10.28-ctc32-virt") || strcmp(u.machine,"armv7l"))return 1;
    if(mount("proc","/proc","proc",0,NULL))return 2;
    FILE *f=fopen("/proc/cmdline","r");
    char line[1024];
    if(!f || !fgets(line,sizeof(line),f) || !strstr(line,"ctc_qemu_check=armv7r3") || fclose(f))return 3;
    if(mount("devtmpfs","/dev","devtmpfs",0,NULL))return 4;
    int out=open("/dev/console",O_RDWR);
    if(out<0)return 5;
    for(int i=0;i<=2;++i)if(dup2(out,i)<0)return 6;
    if(out>2)close(out);
    setvbuf(stdout,NULL,_IONBF,0);
    printf("CTC_GUEST %s %s\n",u.release,u.machine);
    int r=ctc_stat_test();
    if(!r)r=ipc();
    if(!r)r=pair();
    printf("CTC_ARMV7 result=%d\n",r);
    reboot(RB_POWER_OFF);
    return 7;
}
