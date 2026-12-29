/* SPDX-License-Identifier: Apache-2.0
 * SM-G5309W CTC rev 11 only. Recovery protocol version 3.
 * There is no shell, downloader, partitioning, or data-wipe operation.
 * PROBE_ONLY leaves all partition-writing code out of the executable.
 * FIXTURE is built separately and can open only regular files in a lab.
 */
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#include <stdio.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdlib.h>
#include <stdarg.h>
#include <stdbool.h>
#include <string.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/ioctl.h>
#include <linux/fs.h>
#include "mbedtls/sha256.h"
#ifndef PROBE_ONLY
#include "unzip.h"
#include "payload.h"
#endif

#ifdef FIXTURE
#define ROOT "test-root"
#else
#define ROOT ""
#endif
#define ARRAY_LEN(a) (sizeof(a)/sizeof((a)[0]))
#define SYSTEM_BYTES (1433600ULL*1024)
#define BOOT_BYTES (13312ULL*1024)
static int ui=1;
static const char *byname=ROOT "/dev/block/bootdevice/by-name";
static void msg(const char *s,...) {
    va_list args;
    va_start(args,s);
    dprintf(ui,"ui_print ");
    vdprintf(ui,s,args);
    dprintf(ui,"\nui_print\n");
    va_end(args);
}
static void die(int code,const char *s) {
    msg("E%02d  %s",code,s);
    exit(code);
}

struct partition { const char *name; unsigned number; uint64_t kb; };
static const struct partition parts[]={
    {"system",24,1433600},{"boot",16,13312},{"recovery",17,15360},
    {"userdata",27,5687280},{"cache",25,307200},{"efs",13,14336},
    {"apnhlos",1,15360},{"modem",2,58816},{"persist",22,8192}
};
static void read_text(const char *path,char *b,size_t n) {
    int f=open(path,O_RDONLY|O_CLOEXEC);
    if(f<0) die(10,path);
    size_t count=0;
    while(count<n-1){
        ssize_t r=read(f,b+count,n-1-count);
        if(r<0 && errno==EINTR)continue;
        if(r<0)die(10,path);
        if(!r)break;
        count+=(size_t)r;
    }
    close(f);
    if(!count||count>=n-1) die(10,path);
    b[count]=0;
}
static bool token(const char *buf,const char *word){
    size_t n=strlen(word);
    for(const char *p=buf;(p=strstr(p,word));p++){
        if((p==buf||strchr(" \n\r\t",p[-1]))&&(!p[n]||strchr(" \n\r\t",p[n])))return true;
    }
    return false;
}
#ifndef FIXTURE
static void confirm_file(const char *path,const char *expected){
    int fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    struct stat st;
    if(fd<0 || fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_size>4194304 || st.st_size<1)
        die(13,"CWM file mismatch");
    unsigned char block[16384],raw[32];
    char hex[65];
    mbedtls_sha256_context ctx;
    mbedtls_sha256_init(&ctx);
    if(mbedtls_sha256_starts(&ctx,0))die(13,"SHA256");
    for(;;){
        ssize_t n=read(fd,block,sizeof(block));
        if(n<0 && errno==EINTR)continue;
        if(n<0)die(13,"CWM read");
        if(!n)break;
        if(mbedtls_sha256_update(&ctx,block,(size_t)n))die(13,"SHA256");
    }
    close(fd);
    if(mbedtls_sha256_finish(&ctx,raw))die(13,"SHA256");
    mbedtls_sha256_free(&ctx);
    for(int i=0;i<32;i++)snprintf(hex+i*2,3,"%02x",raw[i]);
    if(strcmp(hex,expected))die(13,"CWM identity mismatch");
}
#endif
static void check_model(void) {
    char b[16384];
    read_text(ROOT "/proc/cmdline",b,sizeof(b));
    if(!token(b,"androidboot.bootloader=G5309WKEU1AOI1")||
       !token(b,"androidboot.bootdevice=7824900.sdhci"))
        die(11,"SM-G5309W 仅支持 G5309WKEU1AOI1 和 7824900.sdhci");
    read_text(ROOT "/proc/cpuinfo",b,sizeof(b));
    char *p=strstr(b,"Revision");
    unsigned rev=0;
    if(!p || sscanf(p,"Revision : %x",&rev)!=1 || rev!=11)
        die(12,"主板版本不匹配  需要 Rev11");
    read_text(ROOT "/default.prop",b,sizeof(b));
    if(token(b,"ro.product.model=SM-G5309W") &&
       token(b,"ro.product.name=fortunaltezn") &&
       token(b,"ro.product.device=fortunalte") &&
       token(b,"ro.build.display.id=KTU84P.G5309WZNU1AOE2")){
#ifndef FIXTURE
        confirm_file("/default.prop","cd44720e37f76cb7fa689f80f267a4c4e571c14d35190d8591ef5ca392512e87");
        confirm_file("/sbin/recovery","fd04436b8bc82ddae19d695eea0e114e2268ce324aa31afcf47399093fbb13d5");
#endif
        byname=ROOT "/dev/block/platform/soc.0/7824900.sdhci/by-name";
        msg("CWM 6.0.5.1  G5309WZNU1AOE2  OK");
    }else if(token(b,"ro.product.device=fortunaltectc") &&
             token(b,"ro.product.model=SM-G5309W") &&
             token(b,"ro.ctc.recovery=rev11")){
        msg("TWRP CTC Rev11  OK");
    }else die(13,"Wrong recovery. Use matching G5309W CWM or CTC Rev11 TWRP.");
    read_text(ROOT "/sys/devices/soc0/soc_id",b,sizeof(b));
    if(!token(b,"206"))die(14,"SoC 型号不匹配  需要 MSM8916 ID 206");
    msg("SM-G5309W  fortunaltectc  Rev11  AOI1   OK");
}
static void devpath(char *out, size_t len, unsigned n){
    snprintf(out,len,ROOT "/dev/block/mmcblk0p%u",n);
}
static void check_part(int fd,const struct partition *part){
    struct stat st,alias;
    char path[180];
    snprintf(path,sizeof(path),"%s/%s",byname,part->name);
    if(fd<0 || fstat(fd,&st) || stat(path,&alias)) die(15,part->name);
    uint64_t size=0;
#ifdef FIXTURE
    if(!S_ISREG(st.st_mode) || st.st_dev!=alias.st_dev || st.st_ino!=alias.st_ino)
        die(16,part->name);
    size=st.st_size;
#else
    if(!S_ISBLK(st.st_mode) || !S_ISBLK(alias.st_mode) ||
       st.st_rdev!=makedev(179,part->number) || st.st_rdev!=alias.st_rdev)
        die(16,part->name);
    if(ioctl(fd,BLKGETSIZE64,&size)) die(17,part->name);
#endif
    if(size!=part->kb*1024ULL)die(18,part->name);
}
static void check_power(void){
    char b[256];
    read_text(ROOT "/sys/class/power_supply/battery/capacity",b,sizeof(b));
    int level=-1;
    if(sscanf(b,"%d",&level)!=1 || level<0 || level>100)die(19,"无法读取电量");
    msg("Battery  %d%%",level);
    if(level<60)die(20,"请先充电到 60% 以上");
    read_text(ROOT "/sys/class/power_supply/battery/temp",b,sizeof(b));
    int temp;
    if(sscanf(b,"%d",&temp)!=1||temp<50||temp>420)die(21,"电池温度超出试机范围 5–42°C");
}
static void check_mounts(void) {
    FILE *fp=fopen(ROOT "/proc/self/mountinfo","r");
    if(!fp) die(22,"无法检查挂载状态");
    char *s=NULL;
    size_t size=0;
    unsigned cnt=0;
    while(getline(&s,&size,fp)>0){
        unsigned ma,mi;
        char mount[180];
        if(sscanf(s,"%*u %*u %u:%u %*s %179s",&ma,&mi,mount)!=3)die(22,"mountinfo");
        if((ma==179 && (mi==24||mi==16)) || !strcmp(mount,"/system") ||
           !strcmp(mount,"/system_root"))die(23,"请在 Recovery 中卸载 System 后重试");
        cnt++;
    }
    if(ferror(fp)||!cnt)die(22,"mountinfo");
    free(s);
    fclose(fp);
}
static void check_hardware(void){
    check_model();
    for(size_t i=0;i<ARRAY_LEN(parts);i++){
        char path[128];
        devpath(path,sizeof(path),parts[i].number);
        int fd=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
        check_part(fd,&parts[i]);
        close(fd);
    }
    msg("Partition map (9)  OK");
    check_power();
    check_mounts();
}

#ifndef PROBE_ONLY
#define CHUNK (256*1024)
static unsigned char buf[CHUNK];
struct image {const char *name; const char *hash; uint64_t len;};
static const struct image images[]={
    {"boot.img",BOOT_SHA256,BOOT_IMAGE_LEN}
};
_Static_assert(BOOT_IMAGE_LEN<=BOOT_BYTES && BOOT_IMAGE_LEN>2048, "bad boot image size");

static void end_hash(mbedtls_sha256_context *ctx,const struct image *im) {
    unsigned char raw[32];
    char hex[65];
    if(mbedtls_sha256_finish(ctx,raw)!=0)die(33,"SHA256");
    mbedtls_sha256_free(ctx);
    for(int i=0;i<32;i++)snprintf(hex+i*2,3,"%02x",raw[i]);
    if(strcmp(hex,im->hash))die(34,"SHA256 校验失败");
}
static void start_hash(mbedtls_sha256_context *ctx) {
    mbedtls_sha256_init(ctx);
    if(mbedtls_sha256_starts(ctx,0)!=0)die(33,"SHA256");
}
/* RAM-staged boot-only transaction. The ROM and recovery are never opened for writing.
 * Sysfs, model, mount, supply, revision and partition guards run before this function.
 * Under a power cut there is no atomic swap on this non-A/B device. */
#include <signal.h>
#define EXTENT ((BOOT_IMAGE_LEN > BEFORE_LEN) ? BOOT_IMAGE_LEN : BEFORE_LEN)
_Static_assert(EXTENT <= BOOT_BYTES && BEFORE_LEN>2048, "boot extent");
_Static_assert(RECOVERY_LEN <= 15360ULL*1024, "recovery extent");
static unsigned char before[EXTENT], after[BOOT_IMAGE_LEN];
static void stage(const char *path) {
    const struct image *im=&images[0];
    unzFile z=unzOpen64(path);
    if(!z)die(29,"ZIP file");
    unz_global_info64 gi;
    unz_file_info64 info;
    if(unzGetGlobalInfo64(z,&gi)!=UNZ_OK || gi.number_entry!=3 ||
       unzLocateFile(z,im->name,1)!=UNZ_OK ||
       unzGetCurrentFileInfo64(z,&info,0,0,0,0,0,0)!=UNZ_OK ||
       info.uncompressed_size!=im->len || (info.flag&1) ||
       unzOpenCurrentFile(z)!=UNZ_OK)die(30,im->name);
    size_t n=0;
    while(n<sizeof(after)) {
        int r=unzReadCurrentFile(z,after+n,sizeof(after)-n);
        if(r<=0)die(31,im->name);
        n+=(size_t)r;
    }
    if(unzReadCurrentFile(z,buf,1)!=0 || unzCloseCurrentFile(z)!=UNZ_OK || unzClose(z)!=UNZ_OK)
        die(32,im->name);
    mbedtls_sha256_context c;
    start_hash(&c);
    if(mbedtls_sha256_update(&c,after,sizeof(after)))die(33,"SHA256");
    end_hash(&c,im);
    msg("New image in RAM, SHA-256 OK");
}
static int partfd(unsigned idx,int flags) {
    char path[128];
    devpath(path,sizeof(path),parts[idx].number);
    int fd=open(path,flags|O_EXCL|O_NOFOLLOW|O_CLOEXEC);
    if(fd<0)die(35,parts[idx].name);
    check_part(fd,&parts[idx]);
    return fd;
}
static void guard(int fd,const struct image *im) {
    if(lseek(fd,0,SEEK_SET)!=0)die(37,im->name);
    mbedtls_sha256_context c;
    start_hash(&c);
    size_t pos=0;
    while(pos<im->len) {
        size_t left=im->len-pos;
        ssize_t r=read(fd,buf,left>CHUNK?CHUNK:left);
        if(r<0 && errno==EINTR)continue;
        if(r<=0)die(38,im->name);
        if(mbedtls_sha256_update(&c,buf,(size_t)r))die(33,"SHA256");
        pos+=(size_t)r;
    }
    end_hash(&c,im);
    msg("%s SHA-256 OK",im->name);
}
static void keep(int fd) {
    const struct image old={"current boot",BEFORE_SHA256,BEFORE_LEN};
    if(lseek(fd,0,SEEK_SET)!=0)die(37,"boot");
    size_t n=0;
    while(n<sizeof(before)) {
        ssize_t r=read(fd,before+n,sizeof(before)-n);
        if(r<0 && errno==EINTR)continue;
        if(r<=0)die(38,"boot");
        n+=(size_t)r;
    }
    mbedtls_sha256_context c;
    start_hash(&c);
    if(mbedtls_sha256_update(&c,before,old.len))die(33,"SHA256");
    end_hash(&c,&old);
    msg("Current boot in RAM, SHA-256 OK");
}
static bool commit_bytes(int fd,const unsigned char *bytes,size_t length) {
    if(lseek(fd,0,SEEK_SET)!=0)return false;
    for(size_t n=0;n<length;) {
        size_t m=length-n;
        ssize_t r=write(fd,bytes+n,m>CHUNK?CHUNK:m);
        if(r<0 && errno==EINTR)continue;
        if(r<=0)return false;
        n+=(size_t)r;
#ifdef FIXTURE
        if(bytes==after && getenv("CTC_FIXTURE_PARTIAL_WRITE"))return false;
#endif
    }
    if(fsync(fd)||lseek(fd,0,SEEK_SET)!=0)return false;
    (void)posix_fadvise(fd,0,0,POSIX_FADV_DONTNEED);
#ifdef FIXTURE
    if(bytes==after && getenv("CTC_FIXTURE_VERIFY_ERROR"))return false;
#endif
    for(size_t n=0;n<length;) {
        size_t m=length-n;
        ssize_t r=read(fd,buf,m>CHUNK?CHUNK:m);
        if(r<0 && errno==EINTR)continue;
        if(r<=0 || memcmp(bytes+n,buf,(size_t)r))return false;
        n+=(size_t)r;
    }
    return true;
}
static void target(bool writing) {
    const struct image sys={"R11.4 Lite system",SYSTEM_SHA256,SYSTEM_BYTES};
    const struct image rec={"TWRP FB1 recovery",RECOVERY_SHA256,RECOVERY_LEN};
    if(parts[1].number!=16 || strcmp(parts[1].name,"boot") ||
       parts[0].number!=24 || parts[2].number!=17)die(35,"partition map");
    char b[16384];
    read_text(ROOT "/default.prop",b,sizeof(b));
    if(!token(b,"ro.product.device=fortunaltectc") || !token(b,"ro.ctc.recovery=rev11"))
        die(13,"Use CTC Rev11 TWRP FB1");
    int r=partfd(2,O_RDONLY),s=partfd(0,O_RDONLY),d=partfd(1,writing?O_RDWR:O_RDONLY);
    guard(r,&rec);keep(d);
    msg("Reading the complete system partition");
    guard(s,&sys);
    check_power();check_mounts();
    if(writing) {
        if(signal(SIGHUP,SIG_IGN)==SIG_ERR || signal(SIGPIPE,SIG_IGN)==SIG_ERR)die(41,"signal setup");
        msg("Writing verified boot only");
        if(!commit_bytes(d,after,sizeof(after))) {
            if(!commit_bytes(d,before,sizeof(before)))die(40,"Boot restore failed. Stay in TWRP.");
            die(39,"Write failed. Previous boot restored and verified.");
        }
        guard(d,&images[0]);
        msg("PASS  Boot written and verified. System, recovery and data untouched.");
    } else msg("PASS  Read-only inspection. No writes.");
    if(close(d)||close(s)||close(r))die(37,"close");
}
static void install(const char *path,bool verify_only){
    stage(path);
    if(verify_only)return;
    target(true);
}

#endif

int main(int argc,char **argv){
#ifndef PROBE_ONLY
    if(argc==3 && !strcmp(argv[1],"--check-target")){
        check_hardware();
        stage(argv[2]);
        target(false);
        return 0;
    }
    if(argc==3 && !strcmp(argv[1],"--verify-zip")){
        install(argv[2],true);
        return 0;
    }
#endif
    if((argc!=4 && argc!=5)||strcmp(argv[1],"3"))return 2;
    char *end;
    long fd=strtol(argv[2],&end,10);
    if(*end || fd<1 || fd>65535 || fcntl((int)fd,F_GETFD)<0)return 2;
    ui=(int)fd;
    msg("SM-G5309W  CTC Rev11   R11.4 Lite / Restore R11.4 Lite");
    check_hardware();
#ifdef PROBE_ONLY
    msg("PASS  Read-only check. No partitions written.");
#else
    install(argv[3],false);
#endif
    return 0;
}
