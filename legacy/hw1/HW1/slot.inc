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
