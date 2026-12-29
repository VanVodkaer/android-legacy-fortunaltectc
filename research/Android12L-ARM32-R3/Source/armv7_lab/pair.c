/* SPDX-License-Identifier: GPL-2.0-only
 * Functional binder v8 test. Only run as a child of the throw-away QEMU init.
 * Uses a private guest binder device with no Android framework or outside peers.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/types.h>
#include <unistd.h>
#include <linux/types.h>
#include "binder.h"
enum { ROUNDS=128, PLENGTH=2064, RXLENGTH=1024*1024 };
_Static_assert(sizeof(binder_uintptr_t)==8,"binder8");
_Static_assert(sizeof(struct binder_transaction_data)==64,"transaction");
static int fd;
static unsigned char *map;
static void require(int good, const char *why)
{
    if(!good) {
        fprintf(stderr,"PAIR_FAIL bits=%zu step=%s errno=%d\n",sizeof(void*)*8,why,errno);
        exit(1);
    }
}
static void sendop(uint32_t op,const void *p,size_t n)
{
    unsigned char cmd[4+sizeof(struct binder_transaction_data)];
    require(n==_IOC_SIZE(op) && n<=sizeof(cmd)-4,"local write size");
    memcpy(cmd,&op,4);
    if(n)memcpy(cmd+4,p,n);
    struct binder_write_read wr={.write_size=4+n,.write_buffer=(uintptr_t)cmd};
    int status;
    do { status=ioctl(fd,BINDER_WRITE_READ,&wr); } while(status<0 && errno==EINTR);
    require(!status && wr.write_consumed==4+n,"binder send");
}
static void sendval(uint32_t op,void *buf,size_t n)
{
    struct binder_transaction_data tx={.code=17,.data_size=n};
    tx.data.ptr.buffer=(uintptr_t)buf;
    sendop(op,&tx,sizeof(tx));
}
static void receive(uint32_t expected,const void *value,size_t len)
{
    for(int round=0;round<8;++round) {
        unsigned char input[1024];
        struct binder_write_read rd={.read_size=sizeof(input),.read_buffer=(uintptr_t)input};
        int status;
        do { status=ioctl(fd,BINDER_WRITE_READ,&rd); } while(status<0 && errno==EINTR);
        require(status==0 && rd.read_consumed<=sizeof(input),"binder receive");
        size_t bytes=(size_t)rd.read_consumed;
        for(size_t k=0;k+4<=bytes;) {
            uint32_t type;
            memcpy(&type,input+k,4);k+=4;
            if(type==(uint32_t)BR_NOOP || type==(uint32_t)BR_TRANSACTION_COMPLETE ||
               type==(uint32_t)BR_OK || type==(uint32_t)BR_SPAWN_LOOPER) continue;
            if(type!=expected)fprintf(stderr,"PAIR unexpected=%#x expected=%#x\n",type,expected);
            require(type==expected && k+sizeof(struct binder_transaction_data)<=bytes,"binder response");
            struct binder_transaction_data tx;
            memcpy(&tx,input+k,sizeof(tx));
            require(tx.offsets_size==0 && tx.data_size==len && !(tx.flags&TF_STATUS_CODE),"binder metadata");
            binder_uintptr_t adr=tx.data.ptr.buffer;
            require(adr>=(uintptr_t)map && adr-(uintptr_t)map<=RXLENGTH-len,"mapped payload");
            require(!memcmp((void*)(uintptr_t)adr,value,len),"payload");
            sendop(BC_FREE_BUFFER,&adr,sizeof(adr));
            return;
        }
    }
    require(0,"missing reply");
}
static int testvm(void)
{
    if(getppid()!=1)return 0;
    char cmd[512];
    FILE *file=fopen("/proc/cmdline","r");
    if(!file)return 0;
    int yes=fgets(cmd,sizeof(cmd),file)!=NULL && strstr(cmd,"ctc_qemu_check=armv7r3")!=NULL;
    fclose(file);return yes;
}
int main(int argc,char **argv)
{
    if(argc!=3 || !testvm())return 64;
    alarm(25);
    int serving=!strcmp(argv[1],"service");
    require(serving || !strcmp(argv[1],"client"),"mode");
    int a64=!strcmp(argv[2],"64");
    require(!strcmp(argv[2],"32") && sizeof(void*)==4,"bitness");
    fd=open(a64?"/dev/hwbinder":"/dev/vndbinder",O_RDWR|O_CLOEXEC);
    require(fd>=0,"open");
    unsigned int notify=1;
    require(ioctl(fd,BINDER_ENABLE_ONEWAY_SPAM_DETECTION,&notify)==0,"notification");
    struct binder_version v={0};
    require(!ioctl(fd,BINDER_VERSION,&v) && v.protocol_version==8,"protocol");
    map=mmap(NULL,RXLENGTH,PROT_READ,MAP_PRIVATE,fd,0);
    require(map!=MAP_FAILED,"map");
    if(serving) {
        int idle=0;
        require(ioctl(fd,BINDER_SET_CONTEXT_MGR,&idle)==0,"new guest service");
        sendop(BC_ENTER_LOOPER,NULL,0);
        require(write(3,"Y",1)==1,"ready"); close(3);
    }
    size_t total=0;
    for(unsigned i=0;i<ROUNDS;++i) {
        unsigned char request[PLENGTH],reply[PLENGTH];
        size_t n=16+((i*127u)%2049u);
        const uint64_t stamp=0x8000000100000000ULL+i;
        memcpy(request,&stamp,8);
        for(unsigned j=8;j<n;j++) request[j]=(unsigned char)(i+5*j);
        for(unsigned j=0;j<n;j++)reply[j]=request[n-j-1];
        if(serving) {
            receive(BR_TRANSACTION,request,n);
            sendval(BC_REPLY,reply,n);
        } else {
            sendval(BC_TRANSACTION,request,n);
            receive(BR_REPLY,reply,n);
        }
        total+=2*n;
    }
    if(!serving)printf("BINDER_PAIR client=%zu service=%s transactions=%d bytes=%zu PASS\n",sizeof(void*)*8,argv[2],ROUNDS,total);
    munmap(map,RXLENGTH);
    close(fd);
    return 0;
}
