// SPDX-License-Identifier: Apache-2.0
// One checked, offline system-image update. No writes to boot, data or recovery.
struct run { uint32_t block, count; };
static const struct run map[] = { CTC_RANGES };
static const struct image before={"original system",OLD_HASH,SYSTEM_BYTES};
static const struct image change={"replacement blocks",NEW_BLOCKS_HASH,CTC_LENGTH};
static const struct image old_blocks={"original blocks",OLD_BLOCKS_HASH,CTC_LENGTH};
static unsigned char next_content[CTC_LENGTH],original_content[CTC_LENGTH];
static bool disk_ok(int fd,const struct image *im){
    if (fsync(fd) || lseek(fd,0,SEEK_SET)!=0) return false;
    (void)posix_fadvise(fd,0,0,POSIX_FADV_DONTNEED);
    mbedtls_sha256_context ctx;
    start_hash(&ctx);
    uint64_t left=im->len;
    while (left) {
        ssize_t n=read(fd,buf,left>CHUNK ? CHUNK : (size_t)left);
        if(n<0 && errno==EINTR)continue;
        if(n<=0){mbedtls_sha256_free(&ctx);return false;}
        if(mbedtls_sha256_update(&ctx,buf,(size_t)n)!=0)die(33,"SHA256");
        left-=(uint64_t)n;
    }
    return finish_matches(&ctx,im);
}
static bool transfer_bytes(int fd,unsigned char *data,size_t len,off_t off,bool write_it) {
    while(len>0) {
        ssize_t n=write_it ? pwrite(fd,data,len,off) : pread(fd,data,len,off);
        if (n<0 && errno==EINTR) continue;
        if (n<=0 || (size_t)n>len) return false;
        data+=n;len-=(size_t)n;off+=n;
    }
    return true;
}
static int access_runs(int fd,unsigned char *data,bool writing) {
    size_t pos=0;
    for(size_t j=0;j<ARRAY_LEN(map);j++){
        size_t len=(size_t)map[j].count * 4096;
        off_t at=(off_t)map[j].block*4096;
        if (!len || at<0 || (uint64_t)at+len>SYSTEM_BYTES || pos+len>CTC_LENGTH) return -1;
        if (!transfer_bytes(fd,data+pos,len,at,writing)) return -1;
        pos+=len;
#ifdef FIXTURE
        if(writing && data==next_content && j==0 && getenv("CTC_FIXTURE_PARTIAL_WRITE"))return -1;
#endif
    }
    return (pos==CTC_LENGTH && (!writing || fsync(fd)==0))?0:-1;
}
static void hash_payload(const unsigned char *data,const struct image *expected){
    mbedtls_sha256_context ctx;
    start_hash(&ctx);
    if(mbedtls_sha256_update(&ctx,data,CTC_LENGTH))die(33,"SHA256");
    end_hash(&ctx,expected);
}
int main(int argc,char **argv){
    if(argc!=2 || (strcmp(argv[1],"--verify") && strcmp(argv[1],"--update"))) return 2;
    check_hardware();
    char props[16384];
    read_text(ROOT "/default.prop",props,sizeof(props));
    if(!token(props,"ro.ctc.recovery=rev11"))die(13,"TWRP Rev11 required");
    char path[128];
    devpath(path,sizeof(path),parts[1].number);
    int b=open(path,O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    check_part(b,&parts[1]);
    if(!disk_ok(b,&images[1]))die(40,"Boot mismatch");
    close(b);
    struct stat st;
    int pending=open("blocks.bin",O_RDONLY|O_NOFOLLOW|O_CLOEXEC);
    if(pending<0 || fstat(pending,&st) || !S_ISREG(st.st_mode) || st.st_nlink!=1 ||
       st.st_size!=CTC_LENGTH || !transfer_bytes(pending,next_content,CTC_LENGTH,0,false))
        die(41,"Payload length");
    close(pending);
    hash_payload(next_content,&change);
    msg("CTC_PAYLOAD_VERIFIED");
    devpath(path,sizeof(path),parts[0].number);
    int fd=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
    check_part(fd,&parts[0]);
    if(!disk_ok(fd,&before))die(42,"Base system changed");
    if(access_runs(fd,original_content,false))die(43,"Pre-read");
    hash_payload(original_content,&old_blocks);
    close(fd);
    msg("CTC_BEFORE_VERIFIED");
    if(!strcmp(argv[1],"--verify"))return 0;
    check_mounts();
    check_power();
    fd=open(path,O_RDWR|O_CLOEXEC|O_NOFOLLOW|O_EXCL);
    check_part(fd,&parts[0]);
    if(access_runs(fd,original_content,false))die(43,"Re-read");
    hash_payload(original_content,&old_blocks);
    msg("CTC_APPLYING");
    bool success=access_runs(fd,next_content,true)==0;
    if(success){
        msg("CTC_CHECKING_RESULT");
        success=disk_ok(fd,&images[0]);
    }
    if(!success){
        msg("CTC_REVERTING");
        if(access_runs(fd,original_content,true) || !disk_ok(fd,&before))die(45,"Stay in recovery");
        die(44,"Unchanged original system restored");
    }
    if(close(fd))die(46,"Check system readback");
    msg("CTC_AFTER_VERIFIED");
    return 0;
}
#endif
