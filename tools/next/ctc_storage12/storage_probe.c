// SPDX-License-Identifier: Apache-2.0
// A small Linux PID 1 only for a QEMU guest with a blank ext4 work volume.
#define _GNU_SOURCE 1
#include <unistd.h>
#include <stdio.h>
#include <errno.h>
#include <fcntl.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/vfs.h>
#include <sys/mount.h>
#include <sys/xattr.h>
#include <sys/wait.h>
#include <stdint.h>
#include <linux/posix_acl.h>
#include <linux/posix_acl_xattr.h>
#define DEFLT "system.posix_acl_default"
#define ACCESS "system.posix_acl_access"
static void stop(int code,int line) {
  int saved=errno;
  sync();
  printf("STORAGE_TEST end=%d line=%d err=%d\n",code,line,saved);
  for (;;)pause();
}
#define NEED(expr) do{if(!(expr))stop(2,__LINE__);}while(0)
struct acls {struct posix_acl_xattr_header head; struct posix_acl_xattr_entry row[5];};
_Static_assert(sizeof(struct acls)==44,"kernel ACL layout");
static void put(struct acls* set,int i,int tag,int perms,int id){
  set->row[i]=(struct posix_acl_xattr_entry){tag,perms,id};
}
static void check_acl(const char* path,const char* name){
  struct acls r={0};
  NEED(getxattr(path,name,&r,sizeof(r))==sizeof(r));
  NEED(r.head.a_version==POSIX_ACL_XATTR_VERSION);
  NEED(r.row[0].e_tag==ACL_USER_OBJ&&r.row[0].e_perm==7);
  NEED(r.row[1].e_tag==ACL_GROUP_OBJ&&r.row[1].e_perm==7);
  NEED(r.row[2].e_tag==ACL_GROUP&&r.row[2].e_perm==7&&r.row[2].e_id==1023);
  NEED(r.row[3].e_tag==ACL_MASK&&r.row[3].e_perm==7);
  NEED(r.row[4].e_tag==ACL_OTHER&&!r.row[4].e_perm);
}
static void prepare(void) {
  // Matches vold::SetDefaultAcl(..., 02770, 1023, 1023, {1023}).
  static const char dir[]="/data/media/0";
  struct acls x={.head={POSIX_ACL_XATTR_VERSION}};
  put(&x,0,ACL_USER_OBJ,7,1023);put(&x,1,ACL_GROUP_OBJ,7,1023);
  put(&x,2,ACL_GROUP,7,1023);put(&x,3,ACL_MASK,7,0);put(&x,4,ACL_OTHER,0,0);
  NEED(!mkdir("/data/media",0770));NEED(!mkdir(dir,02770));
  NEED(!chown(dir,1023,1023));NEED(!chmod(dir,02770));
  int r=setxattr(dir,DEFLT,&x,sizeof(x),0);int e=r<0?errno:0;
  printf("STORAGE_TEST acl=%d errno=%d\n",r,e);
  if(r<0){
    NEED(e==EOPNOTSUPP);
    NEED(access("/data/media/0/Android",F_OK)<0&&errno==ENOENT);
    puts("STORAGE_TEST legacy stopped before app storage");
    return;
  }
  check_acl(dir,DEFLT);
  for(int i=0;i<1000;i++)NEED(!setxattr(dir,DEFLT,&x,sizeof(x),0));
  NEED(!mkdir("/data/media/0/Android",0770));
  check_acl("/data/media/0/Android",DEFLT);
  check_acl("/data/media/0/Android",ACCESS);
  NEED(!mkdir("/data/user_de",0711)); NEED(!mkdir("/data/user_de/0",0771));
  NEED(!mkdir("/data/user_de/0/clock-test",0700));
  int fd=open("/data/user_de/0/clock-test/memory.db",O_WRONLY|O_CREAT|O_EXCL,0600);
  NEED(fd>=0&&write(fd,"test",4)==4&&!fsync(fd)&&!close(fd));
  puts("STORAGE_TEST 1000 updates inheritance and private file OK");
}
int main(void){
  if(getpid()!=1||getuid()!=0)return 81;
  setvbuf(stdout,0,_IONBF,0);umask(0);
  NEED(!mount("devtmpfs","/dev","devtmpfs",0,0));
  NEED(!mount("proc","/proc","proc",0,0));
  NEED(!mount("sysfs","/sys","sysfs",0,0));
  struct stat st;
  for(int i=0;i<60&&stat("/dev/vda",&st);i++)usleep(50000);
  NEED(!stat("/dev/vda",&st)&&S_ISBLK(st.st_mode));
  FILE* fp=fopen("/sys/block/vda/size","r");
  long n=0;NEED(fp&&fscanf(fp,"%ld",&n)==1&&n==131072);fclose(fp);
  fp=fopen("/proc/filesystems","r");NEED(fp!=0);
  char s[100];while(fgets(s,sizeof(s),fp))NEED(!strstr(s,"sdcardfs"));fclose(fp);
  NEED(!mount("/dev/vda","/data","ext4",MS_NOSUID|MS_NODEV|MS_NOATIME,"barrier=1"));
  struct statfs fs;NEED(!statfs("/data",&fs)&&fs.f_type==0xef53);
  int fd=open("/data/EMPTY_LAB_ONLY",O_RDONLY|O_NOFOLLOW);NEED(fd>=0);close(fd);
  prepare();
  int ok=!access("/data/media/0/Android",F_OK);
  sync();NEED(!umount("/data"));
  NEED(!mount("/dev/vda","/data","ext4",MS_NOSUID|MS_NODEV|MS_RDONLY,"noload"));
  if(ok){
    check_acl("/data/media/0",DEFLT);
    check_acl("/data/media/0/Android",ACCESS);
    NEED(!access("/data/user_de/0/clock-test/memory.db",F_OK));
    puts("STORAGE_TEST clean remount OK");
  }else NEED(getxattr("/data/media/0",DEFLT,0,0)<0&&errno==EOPNOTSUPP);
  NEED(!umount("/data"));
  stop(0,0);return 0;
}
