/* One-time, authorized Android 4.4 -> 11 data reset, SM-G5309W only.
 * Confined to the observed non-media entries on p27 and two p25 entries.
 * Refuse mismatched mounts, nested mounts and symlink traversal.
 */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <dirent.h>
#include <stdlib.h>
#include <unistd.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/sysmacros.h>
static int commit=0;
static unsigned long count=0;
static void stop(const char *s){fprintf(stderr,"Stopped: %s errno %d\n",s,errno);exit(2);}
static void need_text(const char *name,const char *expected){
 char b[16384];
 int f=open(name,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
 if(f<0)stop("prerequisite missing");
 int n=read(f,b,sizeof(b)-1);
 close(f);
 if(n<=0)stop("empty prerequisite");
 b[n]=0;
 if(!strstr(b,expected))stop("prerequisite mismatch");
}
static void verify_mounts(void){
 FILE *f=fopen("/proc/self/mountinfo","r");
 if(!f)stop("no mountinfo");
 char *ln=NULL;size_t len=0;
 unsigned a,b;
 char mount[512],root[512];
 int data=0,cache=0;
 while(getline(&ln,&len,f)>0){
  if(sscanf(ln,"%*d %*d %u:%u %511s %511s",&a,&b,root,mount)!=4)stop("mountinfo format");
  if(!strncmp(mount,"/data/",6)||!strncmp(mount,"/cache/",7))stop("unexpected nested mount");
  if(!strcmp(mount,"/data")||!strcmp(mount,"/cache")){
   if(a!=179||strcmp(root,"/")||!strstr(ln," - ext4 "))stop("unexpected data filesystem");
   if(!strcmp(mount,"/data")&&b==27)data++;
   if(!strcmp(mount,"/cache")&&b==25)cache++;
  }
 }
 if(ferror(f)||data!=1||cache!=1)stop("expected p27 and p25");
 fclose(f); free(ln);
}
static void process(int dir,const char *name,dev_t id,int depth){
 if(!name[0]||strchr(name,'/')||!strcmp(name,".")||!strcmp(name,"..")||depth>128)stop("path");
 struct stat s;
 if(fstatat(dir,name,&s,AT_SYMLINK_NOFOLLOW)){
  if(errno==ENOENT&&depth==0)return;
  stop("stat");
 }
 if(s.st_dev!=id)stop("other filesystem");
 int sub=S_ISDIR(s.st_mode);
 if(sub){
  int f=openat(dir,name,O_DIRECTORY|O_NOFOLLOW|O_RDONLY|O_CLOEXEC);
  struct stat t;
  if(f<0||fstat(f,&t)||t.st_dev!=id||t.st_ino!=s.st_ino)stop("unsafe directory");
  DIR *d=fdopendir(f);if(!d)stop("directory");
  struct dirent *e;
  for(;;){
   errno=0;e=readdir(d);if(!e){if(errno)stop("enumeration");break;}
   if(!strcmp(e->d_name,".")||!strcmp(e->d_name,".."))continue;
   process(f,e->d_name,id,depth+1);
  }
  closedir(d);
 }
 if(commit&&unlinkat(dir,name,sub?AT_REMOVEDIR:0))stop("unlink");
 count++;
}
static void clean(const char *path,int minor_id,const char *const *list){
 int fd=open(path,O_RDONLY|O_NOFOLLOW|O_DIRECTORY|O_CLOEXEC);
 struct stat st;
 struct statfs fs;
 if(fd<0||fstat(fd,&st)||st.st_dev!=makedev(179,minor_id)||fstatfs(fd,&fs)||fs.f_type!=0xef53)stop("unexpected partition");
 for(int i=0;list[i];i++){
  const char *name=list[i];
  if(!strcmp(name,"media")||!strcmp(name,".layout_version")||!strcmp(name,"lost+found")||!strcmp(name,"recovery"))stop("protected entry");
  process(fd,name,st.st_dev,0);
 }
 if(commit&&fsync(fd))stop("sync");
 close(fd);
}
int main(int argc,char **argv){
 if(argc!=2||geteuid()!=0)return 1;
 if(!strcmp(argv[1],"--reset-after-verified-install"))commit=1;
 else if(strcmp(argv[1],"--dry-run"))return 1;
 need_text("/default.prop","ro.build.display.id=KTU84P.G5309WZNU1AOE2\n");
 need_text("/proc/cmdline","androidboot.bootloader=G5309WKEU1AOI1");
 need_text("/sys/class/block/mmcblk0p27/uevent","PARTNAME=userdata\n");
 need_text("/sys/class/block/mmcblk0p25/uevent","PARTNAME=cache\n");
 if(commit){
  need_text("/tmp/g5309w-refresh-5d530390fbe7/install.result","0\n");
  need_text("/tmp/g5309w-refresh-5d530390fbe7/install.log","PASS  System and Boot verified. Data untouched.");
 }
 verify_mounts();
 struct stat a,b,c,d;
 const char *media="/data/media";
 const char *rom="/data/media/0/Download/G5309W-R11-TEST/SM-G5309W-R11-Android11-LineageOS18.1-TEST.zip";
 if(lstat(media,&a)||!S_ISDIR(a.st_mode)||a.st_dev!=makedev(179,27)||lstat(rom,&b)||!S_ISREG(b.st_mode)||b.st_size!=562975445)stop("media or ROM");
 const char *const data[]={".mtp_stream",".npswifi_stream",".wifiver.info","anr","app","app-asec","app-lib","app-private",
  "audio","backup","bugreports","cam_socket2","connectivity","dalvik-cache","data","data-lib","dontpanic","dpm","drm","fota",
  "hidden_volume.txt","hostapd","knox","local","log","mediadrm","misc","nfc","property","resource-cache","security","shared",
  "ssh","system","time","tombstones","user",NULL};
 const char *const cache[]={"backup","hidden_volume.txt",NULL};
 clean("/data",27,data);clean("/cache",25,cache);
 if(commit)sync();
 if(lstat(media,&c)||lstat(rom,&d)||a.st_ino!=c.st_ino||b.st_ino!=d.st_ino||b.st_size!=d.st_size)stop("media changed");
 printf("%s %lu legacy entries. Internal media and ROM retained.\n",commit?"Reset":"Preview",count);
 return 0;
}
