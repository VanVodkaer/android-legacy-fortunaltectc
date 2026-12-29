/* Assign Android 12L's standard test-data context only to the files created by this job.
 * No remounts, policy changes, path arguments, recursive actions, or block device access. */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <sys/types.h>
#include <sys/stat.h>
#include <sys/xattr.h>
#include <sys/vfs.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <stdlib.h>
static const char context[]="u:object_r:nativetest_data_file:s0";
static int apply(int parent,const char *path,int kind,long long size,int write_label) {
    int f=openat(parent,path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK|(kind?O_DIRECTORY:0));
    struct stat st;
    struct statfs fs;
    if(f<0||fstat(f,&st)||fstatfs(f,&fs)||st.st_uid||st.st_gid||
       (kind?(!S_ISDIR(st.st_mode)||(st.st_mode&07777)!=0700):
          (!S_ISREG(st.st_mode)||st.st_nlink!=1||st.st_size!=size||(st.st_mode&07777)!=0600))||
       (parent==AT_FDCWD?(fs.f_type!=0x01021994):(fs.f_type!=0xef53))) {
        fprintf(stderr,"invalid test file %s\n",path);exit(3);
    }
    char label[256]={0};
    if(write_label && fsetxattr(f,"security.selinux",context,sizeof(context),0)){
        perror("standard file context");exit(4);
    }
    ssize_t n=fgetxattr(f,"security.selinux",label,sizeof(label));
    if(!((n==sizeof(context)||n==sizeof(context)-1)&&!memcmp(context,label,sizeof(context)))){
        fprintf(stderr,"unexpected label, length %ld\n",(long)n);exit(5);
    }
    if(write_label && fsync(f)){perror("fsync");exit(6);}
    printf("checked %s\n",path);
    return f;
}
int main(int argc,char **argv) {
    if(argc!=2||geteuid()!=0)return 2;
    if(!strcmp(argv[1],"sample")){
        close(apply(AT_FDCWD,"/tmp/ctc12-audit-fabe14a5/label",0,5,1));
        return 0;
    }
    int dirs=!strcmp(argv[1],"dirs"),images=!strcmp(argv[1],"images");
    if(!dirs&&!images&&strcmp(argv[1],"verify"))return 2;
    int top=open("/data",O_RDONLY|O_CLOEXEC|O_DIRECTORY|O_NOFOLLOW);
    if(top<0)return 3;
    int dir=apply(top,"nativetest",1,0,dirs);
    int sub=apply(dir,"ctc12g5309w",1,0,dirs);
    if(!dirs){
        close(apply(sub,"system.ext4",0,1468006400LL,images));
        close(apply(sub,"data.ext4",0,1610612736LL,images));
        close(apply(sub,"cache.ext4",0,134217728LL,images));
    }
    if(fsync(sub)||fsync(dir)||fsync(top))return 6;
    close(sub);close(dir);close(top);
    return 0;
}
