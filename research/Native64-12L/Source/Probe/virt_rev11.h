/* SPDX-License-Identifier: GPL-2.0-only */
/* Private QEMU self-test. This header is not compiled into the board kernel. */
#include <stddef.h>
#include <stdint.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <linux/filter.h>
#include <linux/audit.h>
#include <linux/seccomp.h>
static int test_filter(void)
{
    pid_t kid=fork();
    if (kid<0) return 1;
    if (!kid) {
        const uint32_t arch =
#ifdef __aarch64__
        AUDIT_ARCH_AARCH64;
#else
        AUDIT_ARCH_ARM;
#endif
        struct sock_filter code[] = {
            BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data,arch)),
            BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, arch, 1, 0),
            BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL),
            BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data,nr)),
            BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_getppid, 0, 1),
            BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | EPERM),
            BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
        };
        struct sock_fprog prog = { .len=sizeof(code)/sizeof(code[0]), .filter=code };
        long self=syscall(__NR_getpid);
        if (self<2 || syscall(__NR_getppid)<1) _exit(31);
        if (prctl(PR_SET_NO_NEW_PRIVS,1,0,0,0)<0) _exit(32);
        if (prctl(PR_SET_SECCOMP,SECCOMP_MODE_FILTER,&prog,0,0)<0) _exit(33);
        if (prctl(PR_GET_SECCOMP,0,0,0,0)!=SECCOMP_MODE_FILTER) _exit(34);
        if (syscall(__NR_getpid)!=self) _exit(35);
        errno=0;
        if (syscall(__NR_getppid)!=-1 || errno!=EPERM) _exit(36);
        _exit(0);
    }
    int s=-1;
    if (waitpid(kid,&s,0)!=kid || !WIFEXITED(s) || WEXITSTATUS(s)!=0) {
        fprintf(stderr,"FILTER word=%zu child_status=%d\n",sizeof(void*)*8,s);
        return 1;
    }
    printf("FILTER word=%zu getpid=allowed getppid=EPERM PASS\n",sizeof(void*)*8);
    return 0;
}
#ifndef COMPAT_CHECK
static int user_ipc_pair(int server64)
{
    const char *arch=server64?"64":"32";
    const char *a=server64?"/pair64":"/pair32",*b=server64?"/pair32":"/pair64";
    int p[2];
    if(pipe(p))return 1;
    fflush(NULL);
    pid_t server=fork();
    if(server<0)return 1;
    if(!server) {
        close(p[0]);
        if(p[1]!=3) {
            if(dup2(p[1],3)<0)_exit(71);
            close(p[1]);
        }
        execl(a,a,"service",arch,(char*)NULL);
        _exit(72);
    }
    close(p[1]);
    char v=0;
    int ready=read(p[0],&v,1)==1 && v=='Y';
    close(p[0]);
    if(!ready) {waitpid(server,NULL,0);return 1;}
    pid_t client=fork();
    if(!client) {
        execl(b,b,"client",arch,(char*)NULL);
        _exit(73);
    }
    int sc=-1,ss=-1;
    if(client>0)waitpid(client,&sc,0);
    waitpid(server,&ss,0);
    if(sc || ss) {
        printf("BINDER_PAIR_FAILED service=%s client_status=%d server_status=%d\n",arch,sc,ss);
        return 1;
    }
    return 0;
}
#define ZATTR "/sys/block/zram0/"
static long zvalue(const char *name)
{
    FILE *f=fopen(name,"r");
    if (!f) return -1;
    long value=-1;
    if (fscanf(f,"%ld",&value)!=1) value=-1;
    fclose(f);
    return value;
}
static void fill_page(unsigned char *p, unsigned int index)
{
    for(unsigned i=0;i<4096;++i)
        p[i]=(unsigned char)(1+(i/512u)+index*41+(index>>8)*(i%3));
    memcpy(p,&index,sizeof(index));
}
static int test_compressed_ram(void)
{
    /* Blank RAM device in a throw-away initramfs, explicitly enabled by launcher. */
    if(getpid()!=1 || !contains("/proc/cmdline","ctc_qemu_check=rev11")
        || !contains("/proc/version","3.10.28-ctc64-rev11-virt")
        || zvalue(ZATTR"disksize")!=0 || zvalue(ZATTR"initstate")!=0) return 1;
    int f=open(ZATTR"disksize",O_WRONLY|O_CLOEXEC);
    if(f<0 || write(f,"4194304\n",8)!=8 || close(f)) return 2;
    if(zvalue(ZATTR"disksize")!=4194304) return 3;
    struct stat st;
    if(stat("/dev/zram0",&st) || !S_ISBLK(st.st_mode)) return 4;
    int disk=open("/dev/zram0",O_RDWR|O_DIRECT|O_CLOEXEC|O_NOFOLLOW);
    if (disk<0) return 5;
    static unsigned char page[4096] __attribute__((aligned(4096)));
    unsigned char expected[4096];
    for(unsigned i=0;i<512;++i) {
        fill_page(page,i);
        if(pwrite(disk,page,sizeof(page),i*4096u)!=4096) return 6;
    }
    for(unsigned i=0;i<512;++i) {
        unsigned n=(i*193+109)&511;
        memset(page,0,sizeof(page));
        fill_page(expected,n);
        if(pread(disk,page,sizeof(page),n*4096u)!=4096 || memcmp(page,expected,4096)) return 7;
    }
    if(close(disk))return 8;
    long original=zvalue(ZATTR"orig_data_size"),used=zvalue(ZATTR"compr_data_size");
    long bad=zvalue(ZATTR"invalid_io"),reads=zvalue(ZATTR"num_reads"),writes=zvalue(ZATTR"num_writes");
    printf("ZRAM original=%ld compressed=%ld read=%ld write=%ld invalid=%ld\n",original,used,reads,writes,bad);
    if(original!=2097152 || used<=0 || used>=original || bad || reads<512 || writes<512)return 9;
    puts("ZRAM synthetic_pages=512 bytes=2097152 PASS");
    return 0;
}
#endif
