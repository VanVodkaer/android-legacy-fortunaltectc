// SPDX-License-Identifier: BSD-3-Clause
// A userspace test. This code only computes addresses. It never maps physical
// memory, enters the kernel image, opens partitions or issues firmware calls.
#define _GNU_SOURCE
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <stddef.h>
#include <string.h>
#include <unistd.h>
#include <fcntl.h>
#include <sys/utsname.h>
#include <libfdt.h>
#include <bootimg.h>
#include <decompress.h>
#include <debug.h>
#include "device.h"
#include "aboot_select.inc"
#include "select_node.inc"
#include "parse_dtb.inc"
struct lk2nd_device lk2nd_dev;
#define OK(t) do { if(!(t)){printf("FAIL line %d\n",__LINE__);exit(1);} }while(0)
#define PART(x) extern const unsigned char x[], x##_end[]
PART(image_gz); PART(ctl); PART(standard); PART(hw1head);
static const char panel_name[]="qcom,mdss_dsi_hx8389c_qhd_video";
static const char identity[]="G5309WKEU1AOI1";
static uint32_t live_base;
uint32_t get_ddr_start(void){return live_base;}
static size_t fill(const char *path, void *dst,size_t capacity) {
    int fd=open(path,O_CLOEXEC|O_RDONLY);
    OK(fd>=0);
    size_t done=0;
    while(done<capacity) {
        ssize_t n=read(fd,(unsigned char *)dst+done,capacity-done);
        OK(n>=0);
        if(!n)break;
        done+=n;
    }
    OK(!close(fd) && done && done<capacity);
    return done;
}
static void platform_identity(char *line,size_t size) {
    uint32_t chips[3]={0},board[3]={0},mem[9]={0};
    char cmdline[8192]={0},model[96]={0},actual_name[128]={0};
    struct utsname u;
    OK(!uname(&u) && !strcmp(u.machine,"armv7l") && !strcmp(u.release,"3.10.28-g5309w-r"));
    OK(fill("/proc/device-tree/qcom,msm-id",chips,sizeof(chips))==8);
    OK(fill("/proc/device-tree/qcom,board-id",board,sizeof(board))==8);
    OK(fill("/proc/device-tree/memory/reg",mem,sizeof(mem))==32);
    fill("/proc/device-tree/model",model,sizeof(model)-1);
    fill("/proc/device-tree/soc/qcom,mdss_mdp@1a00000/qcom,mdss_dsi_hx8389c_qhd_video/qcom,mdss-dsi-panel-name",
         actual_name,sizeof(actual_name)-1);
    OK(!strcmp(actual_name,"HX8389C qhd video mode dsi panel") && !strcmp(model,"Samsung FORTUNA PROJECT Rev11"));
    OK(fdt32_to_cpu(chips[0])==206 && !chips[1]);
    OK(fdt32_to_cpu(board[0])==0xce08ff01 && fdt32_to_cpu(board[1])==11);
    OK(!mem[0] && !mem[2] && !mem[4] && !mem[6] && fdt32_to_cpu(mem[1])==0x80000000 &&
       fdt32_to_cpu(mem[3])==0x20000000 && fdt32_to_cpu(mem[5])==0xa0000000 && fdt32_to_cpu(mem[7])==0x20000000);
    live_base=fdt32_to_cpu(mem[1]);
    fill("/proc/device-tree/chosen/bootargs",cmdline,sizeof(cmdline)-1);
    char *arg,*save=NULL;
    unsigned nboot=0,npanel=0;
    line[0]=0;
    for(arg=strtok_r(cmdline," ",&save);arg;arg=strtok_r(NULL," ",&save)) {
        if(strncmp(arg,"androidboot.bootloader=",strlen("androidboot.bootloader="))==0)nboot++;
        else if(strncmp(arg,"mdss_mdp.panel=",strlen("mdss_mdp.panel="))==0)npanel++;
        else continue;
        OK(strlen(line)+strlen(arg)+2<size);
        strcat(line,arg);strcat(line," ");
    }
    OK(nboot==1 && npanel==1);
}
static int match(const unsigned char *dt,const char *params) {
    // The chosen parameters are deliberately restricted to board identity.
    static union {uint64_t u;unsigned char raw[65536];} scratch;
    int n=(int)fdt_totalsize(dt);
    OK(n>0 && n<60000);
    OK(!fdt_open_into(dt,scratch.raw,sizeof(scratch.raw)));
    int chosen=fdt_path_offset(scratch.raw,"/chosen");
    OK(chosen>=0 && !fdt_setprop_string(scratch.raw,chosen,"bootargs",params));
    OK(!fdt_pack(scratch.raw));
    memset(&lk2nd_dev,0,sizeof(lk2nd_dev));
    copy_dtb_cmdline(scratch.raw);
    OK(lk2nd_dev.cmdline);
    lk2nd_device2nd_parse_cmdline();
    return find_device_node(scratch.raw);
}
static unsigned check_matches(const char *params) {
    OK(!fdt_check_full(ctl,ctl_end-ctl));
    OK(!fdt_check_full(standard,standard_end-standard));
    OK(match(standard,params)<0);
    int node=match(ctl,params);
    OK(node>0 && !fdt_node_check_compatible(ctl,node,"samsung,fortunaltectc"));
    OK(lk2nd_dev.panel.name && !strcmp(lk2nd_dev.panel.name,panel_name));
    OK(lk2nd_dev.bootloader && !strcmp(lk2nd_dev.bootloader,identity));
    const char *ids[]={"G530Y","G530M","G530W","G530H","G530FZ","G530R4","G530BT","A5000","A500YZ",
                       "G5309WKEU1AOI2","G5309WKEU1AOI1X","G5309W",""};
    char line[296];
    unsigned rejected=0;
    for(unsigned i=0;i<sizeof(ids)/sizeof(ids[0]);i++){
        snprintf(line,sizeof(line),"androidboot.bootloader=%s mdss_mdp.panel=1:dsi:0:%s",ids[i],panel_name);
        OK(match(ctl,line)<0);rejected++;
    }
    const char *mismatched[]={"none","ss_dsi_panel_HX8389C_GH9607501A_QHD",
                              "qcom,mdss_dsi_s6d78a0_qhd_video","qcom,mdss_dsi_hx8389c_qhd_cmd",""};
    for(unsigned i=0;i<sizeof(mismatched)/sizeof(mismatched[0]);i++){
        snprintf(line,sizeof(line),"androidboot.bootloader=%s mdss_mdp.panel=1:dsi:0:%s",identity,mismatched[i]);
        OK(match(ctl,line)<0);rejected++;
    }
    OK(match(ctl,"androidboot.bootloader=G5309WKEU1AOI1")<0);rejected++;
    OK(match(ctl,"mdss_mdp.panel=1:dsi:0:qcom,mdss_dsi_hx8389c_qhd_video")<0);rejected++;
    OK(match(ctl,params)==node);
    return rejected;
}
static void choose(unsigned char *mem,int bits){
    struct kernel64_hdr *k=(struct kernel64_hdr *)mem;
    boot_img_hdr hdr={0};
    bool arm64=IS_ARM64(k);
    OK(arm64==(bits==64));
    update_ker_tags_rdisk_addr(&hdr,k);
    OK(hdr.kernel_addr==live_base+(bits==64?524288u:32768u) &&
       hdr.ramdisk_addr==live_base+0x02000000u && hdr.tags_addr==live_base+0x01e00000u);
    if(arm64)OK(k->text_offset==524288 && !k->image_size && hdr.kernel_addr+20382964<hdr.tags_addr);
}
int main(void){
    char params[512];
    OK(sizeof(void *)==4 && getuid()==2000);
    platform_identity(params,sizeof(params));
    unsigned rejected=check_matches(params);
    OK(hw1head_end-hw1head==64);
    choose((unsigned char *)hw1head,32);
    unsigned int used=0,n=0,sz=image_gz_end-image_gz;
    const unsigned int room=18u*1024*1024;
    OK(sz==7451435 && is_gzip_package((unsigned char *)image_gz,sz));
    unsigned char *buffer=calloc(1,room);
    OK(buffer);
    OK(!decompress((unsigned char *)image_gz,sz,buffer,room,&used,&n));
    OK(used==sz && n==17898384);
    choose(buffer,64);
    printf("CTC_LK_23 model=SM-G5309W methods=2 matches=1 generic=0 rejected=%u bytes=%u gzip=%u\n",rejected,n,sz);
    OK(fwrite(buffer,1,n,stdout)==n && !fflush(stdout));
    free(buffer);return 0;
}
