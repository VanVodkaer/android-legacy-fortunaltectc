// SPDX-License-Identifier: Apache-2.0
// Guest-only test for one throwaway, explicitly marked ext4 image under QEMU.
// Neither an Android app nor a phone utility. There is no installer.
#define _GNU_SOURCE 1
#define _FILE_OFFSET_BITS 64
#include <errno.h>
#include <unistd.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <fcntl.h>
#include <sched.h>
#include <grp.h>
#include <sys/stat.h>
#include <sys/vfs.h>
#include <sys/utsname.h>
#include <sys/wait.h>
#include <sys/mount.h>
#include <sys/xattr.h>
#include <linux/posix_acl.h>
#include <linux/posix_acl_xattr.h>
#define BASE "/data/media/0"
#define CHILD BASE "/Android"
#define PAYLOAD CHILD "/storage-demo.bin"
#define PRIVATE "/data/user_de/0/probe"
#define JOURNAL PRIVATE "/sample.bin"
#define DEFAULT_ACL "system.posix_acl_default"
#define ACCESS_ACL "system.posix_acl_access"
#define COUNT 1000
#define PERSONAL 10123
static const off_t boundary=((off_t)1<<32)+256;
enum { BITS=8*sizeof(void*) };
_Static_assert(sizeof(off_t)==8,"large file API");
_Static_assert(__BYTE_ORDER__==__ORDER_LITTLE_ENDIAN__,"little-endian guest");
static void fail(int line) {
    int e=errno;
    printf("DUAL fail bits=%u line=%d err=%d\n",BITS,line,e);
    if(getpid()!=1)_exit(89);
    for(;;)pause();
}
#define EXPECT(v) do{if(!(v))fail(__LINE__);}while(0)
struct block {
    struct posix_acl_xattr_header h;
    struct posix_acl_xattr_entry e[5];
};
_Static_assert(sizeof(struct block)==44,"ACL cross ABI size");
static const struct block acl={
  {POSIX_ACL_XATTR_VERSION},
  {{ACL_USER_OBJ,7,1023},{ACL_GROUP_OBJ,7,1023},{ACL_GROUP,7,1023},{ACL_MASK,7,0},{ACL_OTHER,0,0}}};
static void verify_attr(const char *dir,const char *key){
    struct block x={0};
    EXPECT(getxattr(dir,key,&x,sizeof(x))==(ssize_t)sizeof(x));
    EXPECT(x.h.a_version==acl.h.a_version);
    for(unsigned i=0;i<5;i++){
        EXPECT(x.e[i].e_tag==acl.e[i].e_tag && x.e[i].e_perm==acl.e[i].e_perm);
        if(i==2)EXPECT(x.e[i].e_id==1023);
    }
}
static void check_other(int peer){
    EXPECT(peer==32||peer==64);
    unsigned char data[64],hole[32];
    struct stat s;
    int fd=open(PAYLOAD,O_RDONLY|O_NOFOLLOW);
    EXPECT(fd>=0 && !fstat(fd,&s));
    EXPECT(S_ISREG(s.st_mode) && s.st_size==boundary+64 && s.st_blocks>0 && s.st_blocks<512);
    EXPECT(pread(fd,data,sizeof(data),0)==64 && data[0]==peer && data[63]==(peer^63));
    EXPECT(pread(fd,data,sizeof(data),boundary)==64);
    for(unsigned k=0;k<sizeof(data);k++)EXPECT(data[k]==(unsigned char)(peer^k^0x5a));
    EXPECT(pread(fd,hole,sizeof(hole),boundary-256)==32);
    for(unsigned k=0;k<sizeof(hole);k++)EXPECT(hole[k]==0);
    EXPECT(!close(fd));
}
static void exercise_media(int phase,int writer){
    EXPECT(getuid()==1023 && getgid()==1023);
    if(phase==1){
        EXPECT(BITS==writer);
        for(int i=0;i<COUNT;i++) EXPECT(!setxattr(BASE,DEFAULT_ACL,&acl,sizeof(acl),0));
        verify_attr(BASE,DEFAULT_ACL);
    }else if(phase==2){
        EXPECT(BITS!=writer);
        verify_attr(BASE,DEFAULT_ACL);
        EXPECT(!mkdir(CHILD,0770));
        verify_attr(CHILD,DEFAULT_ACL);verify_attr(CHILD,ACCESS_ACL);
        struct stat st;
        EXPECT(!stat(CHILD,&st) && st.st_gid==1023 && (st.st_mode&02777)==02770);
        int fd=open(PAYLOAD,O_CREAT|O_EXCL|O_RDWR|O_NOFOLLOW,0660);
        EXPECT(fd>=0);
        unsigned char data[64];
        for(unsigned k=0;k<sizeof(data);k++)data[k]=BITS^k;
        EXPECT(pwrite(fd,data,sizeof(data),0)==64);
        for(unsigned k=0;k<sizeof(data);k++)data[k]^=0x5a;
        EXPECT(pwrite(fd,data,sizeof(data),boundary)==64 && !fsync(fd) && !close(fd));
        check_other(BITS);
    }else{
        EXPECT(phase==3||phase==4);
        verify_attr(BASE,DEFAULT_ACL);verify_attr(CHILD,DEFAULT_ACL);verify_attr(CHILD,ACCESS_ACL);
        check_other(96-writer);
    }
}
static void exercise_private(int phase,int writer){
    EXPECT(getuid()==PERSONAL && getgid()==PERSONAL);
    if(phase==5){
        int fd=open(JOURNAL,O_CREAT|O_EXCL|O_RDWR|O_NOFOLLOW,0600);
        EXPECT(fd>=0 && BITS==writer);
        for(uint32_t i=0;i<256;i++){
            uint32_t v[2]={i,writer^i};
            EXPECT(write(fd,v,sizeof(v))==8);
        }
        EXPECT(!fsync(fd)&&!close(fd));
    }else{
        int fd=open(JOURNAL,O_RDONLY|O_NOFOLLOW);struct stat s;
        EXPECT(fd>=0 && !fstat(fd,&s) && s.st_size==2048 && (s.st_mode&0777)==0600 && s.st_uid==PERSONAL);
        for(uint32_t i=0;i<256;i++){
            uint32_t v[2];
            EXPECT(read(fd,v,sizeof(v))==8 && v[0]==i && v[1]==(writer^i));
        }
        EXPECT(!close(fd));
    }
}
static void task(int phase,int writer){
    EXPECT(getpid()!=1 && getppid()==1 && phase>=1 && phase<=7);
    EXPECT(writer==32||writer==64);
    if(phase<=4)exercise_media(phase,writer);
    else exercise_private(phase,writer);
    printf("DUAL step=%d bits=%u uid=%u ok\n",phase,BITS,(unsigned)getuid());
}
#if defined(__aarch64__)
static void launch(int bits,int phase,int writer){
    pid_t p=fork();
    EXPECT(p>=0);
    if(!p){
        unsigned uid=phase>=5?PERSONAL:1023;
        EXPECT(!setgroups(0,0)&&!setgid(uid)&&!setuid(uid));
        char step[2]={(char)('0'+phase),0};
        const char* prog=bits==64?"/init":"/helper32";
        execl(prog,prog,step,writer==64?"64":"32",(char*)0);
        fail(__LINE__);
    }
    int status=0;
    EXPECT(waitpid(p,&status,0)==p && WIFEXITED(status) && WEXITSTATUS(status)==0);
}
static void fixture(void){
    EXPECT(getpid()==1 && getuid()==0);
    EXPECT(!mount("devtmpfs","/dev","devtmpfs",0,0));
    EXPECT(!mount("proc","/proc","proc",0,0));
    EXPECT(!mount("sysfs","/sys","sysfs",0,0));
    FILE* f=fopen("/proc/cmdline","r");char line[1024];
    EXPECT(f && fgets(line,sizeof(line),f) && strstr(line,"ctc_offline_storage=fixture1"));fclose(f);
    int writer=strstr(line,"ctc_first=64")?64:32;
    EXPECT((strstr(line,"ctc_first=32")!=NULL)==(writer==32));
    struct utsname u;EXPECT(!uname(&u) && !strcmp(u.machine,"aarch64") && !strncmp(u.release,"3.10.28",7));
    cpu_set_t cpus;CPU_ZERO(&cpus);
    EXPECT(sched_getaffinity(0,sizeof(cpus),&cpus)==0&&CPU_COUNT(&cpus)==4);
    printf("DUAL machine=aarch64 kernel=3.10.28 cpus=4 first=%d\n",writer);
    struct stat dev;
    for(int i=0;i<50 && stat("/dev/vda",&dev);i++)usleep(50000);
    EXPECT(!stat("/dev/vda",&dev)&&S_ISBLK(dev.st_mode));
    f=fopen("/sys/block/vda/size","r");long n=0;
    EXPECT(f && fscanf(f,"%ld",&n)==1 && n==131072);fclose(f);
    EXPECT(access("/dev/vdb",F_OK)<0 && errno==ENOENT);
    unsigned long flags=MS_NOSUID|MS_NODEV|MS_NOATIME;
    EXPECT(!mount("/dev/vda","/data","ext4",flags|MS_RDONLY,"noload"));
    struct statfs vol;EXPECT(!statfs("/data",&vol)&&vol.f_type==0xef53);
    int fd=open("/data/EMPTY_LAB_ONLY",O_RDONLY|O_NOFOLLOW);
    char tag[64]={0};
    EXPECT(fd>=0&&read(fd,tag,sizeof(tag))==21&&!memcmp(tag,"QEMU blank ext4 only\n",21)&&!close(fd));
    EXPECT(access("/data/media",F_OK)<0 && errno==ENOENT);
    EXPECT(!umount("/data"));
    EXPECT(!mount("/dev/vda","/data","ext4",flags,"barrier=1"));
    EXPECT(!mkdir("/data/media",0771) && !mkdir(BASE,02770));
    EXPECT(!chown(BASE,1023,1023) && !chmod(BASE,02770));
    EXPECT(!mkdir("/data/user_de",0711)&&!mkdir("/data/user_de/0",0711));
    EXPECT(!mkdir(PRIVATE,0700) && !chown(PRIVATE,PERSONAL,PERSONAL));
    launch(writer,1,writer);launch(96-writer,2,writer);launch(writer,3,writer);
    launch(writer,5,writer);launch(96-writer,6,writer);
    sync();EXPECT(!umount("/data"));
    EXPECT(!mount("/dev/vda","/data","ext4",flags|MS_RDONLY,"noload"));
    launch(32,4,writer);launch(64,4,writer);launch(32,7,writer);launch(64,7,writer);
    EXPECT(!umount("/data"));sync();
    printf("DUAL pass first=%d updates=%d sparse_offset=%lld private_records=256 readonly=1\n",writer,COUNT,(long long)boundary);
    for(;;)pause();
}
#endif
int main(int argc,char **argv){
    setvbuf(stdout,0,_IONBF,0);umask(0);
    if(getpid()!=1 && getppid()!=1)return 84;
    if(argc==3&&getpid()!=1&&strlen(argv[1])==1&&(!strcmp(argv[2],"32")||!strcmp(argv[2],"64"))){
        task(argv[1][0]-'0',!strcmp(argv[2],"64")?64:32);return 0;
    }
#if defined(__aarch64__)
    if(getpid()==1)fixture();
#endif
    return 85;
}
