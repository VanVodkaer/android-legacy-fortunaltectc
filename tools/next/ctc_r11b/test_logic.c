// SPDX-License-Identifier: BSD-3-Clause
/* Userspace fixture. Does not open any device or execute any privileged code. */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#define SCM_SVC_INFO 0x06
#define SCM_SVC_BOOT 0x01
#define IS_CALL_AVAIL_CMD 0x01
#define SCM_SVC_MILESTONE_32_64_ID 1
#define SCM_SVC_MILESTONE_CMD_ID 15
#define require(x) do { if (!(x)) { fprintf(stderr,"test line %u\n",__LINE__); exit(1); } } while (0)
static int ctc_admitted, other, seen, checks, valid, err, noctl;
static unsigned fixture[4], order[4];
static int is_scm_armv8_support(void) { return other; }
static int scm_call(uint32_t svc, uint32_t cmd, const void *p, size_t n, void *r, size_t l)
{
    require(svc==6 && cmd==1 && n==4 && l==4 && seen<4);
    require(*(uint32_t*)r==UINT32_MAX);
    unsigned id=*(const uint32_t*)p;
    int j= id==6145 ? 0 : id==1041 ? 1 : id==1025 ? 2 : id==1039 ? 3 : -1;
    require(j>=0);
    order[seen++]=j;
    if(fixture[j]==2){ *(uint32_t*)r=1; return -1; }
    if(fixture[j]==3) return 0;
    if(fixture[j]==4){ *(uint32_t*)r=0;return 1; }
    *(uint32_t*)r=fixture[j];
    return 0;
}
#include "controls.h"
int main(void)
{
    require(ctc_boot_abi_label()==NULL && seen==0);
    ctc_admitted=1;other=1;
    require(!strcmp(ctc_boot_abi_label(),"r11b.unexpected-abi") && !seen);
    require(ctc_boot_abi_label()==NULL && !seen);
    other=0;
    for (unsigned i=0;i<6*6*6*6;i++) {
        for (unsigned j=0,v=i;j<4;j++,v/=6) fixture[j]=v%6;
        seen=0;
        ctc_admitted=1;
        strcpy(ctc_info_status,"r11b.legacy.INMNSNAN");
        char expected[]="r11b.legacy.INMNSNAN";
        int n=0;
        for (unsigned j=0;j<4;j++){
            if(j==2 && fixture[1]==1) continue;
            if(j==3 && !fixture[1] && !fixture[2]) break;
            expected[13+2*j]=fixture[j]>1?'E':(char)('0'+fixture[j]);
            n++;
            if(fixture[j]>1) break;
        }
        const char *got=ctc_boot_abi_label();
        require(got && !strcmp(expected,got) && seen==n && order[0]==0);
        for (int k=1;k<n;k++) require(order[k-1]<order[k]);
        if (strchr(got,'E')) err++;
        else if(got[19]=='N') noctl++;
        else valid++;
        require(!ctc_admitted && !ctc_boot_abi_label() && seen==n);
        checks++;
    }
    printf("R11B_FIXTURE runs=%d error=%d no_control=%d target=%d prior_denied=1 unexpected=1 repeat_denied=%d\n",
           checks,err,noctl,valid,checks+1);
    return 0;
}
