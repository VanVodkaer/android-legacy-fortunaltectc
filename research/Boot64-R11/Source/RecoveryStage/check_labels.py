# SPDX-License-Identifier: BSD-3-Clause
"""Test the exact label-selection function on offline, fixed inputs.

The compiled program contains no platform code or device interface. Both
responses come from test fixtures. This checks interpretation, not firmware.
"""
from pathlib import Path
import subprocess as sp, tempfile, json, hashlib
HERE=Path(__file__).resolve().parent
# Use names matching the public header. The target and the result fixture
# are fixed. Check that the path never asks for an unsupported operation.
STUB=r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <stdbool.h>
#define SCM_SVC_INFO 6u
#define IS_CALL_AVAIL_CMD 1u
#define SCM_SVC_MILESTONE_32_64_ID 1u
#define SCM_SVC_MILESTONE_CMD_ID 15u
static int ctc_admitted;
static bool modern;
static int status, count;
static uint32_t answer;
static bool is_scm_armv8_support(void){return modern;}
static int is_scm_call_available(unsigned int a, unsigned int b){
    if (!modern || a!=1 || b!=15 || count++)abort();
    return status ? status : (int)answer;
}
static int scm_call(uint32_t a, uint32_t b, const void *in, size_t ilen, void *out, size_t olen) {
    if (modern || a!=6 || b!=1 || ilen!=4 || olen!=4 || *(const uint32_t *)in!=1039 || count++)abort();
    if(!status)memcpy(out,&answer,4);
    return status;
}
'''
TEST=r'''
int main(void){
    const struct sample {
        int rc;
        uint32_t reply;
        const char *label;
    } cases[]={
        {0,1,"available"}, {0,0,"unavailable"}, {0,2,"unknown"},
        {-2,0,"unknown"}, {-5,1,"unknown"}, {0,UINT32_MAX,"unknown"}
    };
    for(int k=0;k<2;k++){
        modern=(bool)k;
        for(size_t i=0;i<sizeof(cases)/sizeof(cases[0]);i++){
            char expected[64];
            const struct sample *test=&cases[i];
            count=0;status=test->rc;answer=test->reply;
            if (ctc_admitted || ctc_boot_abi_label()!=NULL || count)abort();
            ctc_admitted=1;
            const char *name=ctc_boot_abi_label();
            snprintf(expected,sizeof(expected),"r11a.%s.%s",modern?"armv8":"legacy",test->label);
            if (!name || strcmp(name,expected) || ctc_boot_abi_label()!=NULL || count!=1 || ctc_admitted)abort();
            printf("%d %u %s\n",status,answer,name);
        }
    }
}
'''
def test():
    source=(HERE/'recovery.h').read_text('utf8')
    start=source.index('const char *ctc_boot_abi_label(void);')
    body=source[start:]
    with tempfile.TemporaryDirectory(prefix='r11-label-') as tmp:
        command=['cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-x','c','-','-o','labels']
        sp.run(command,cwd=tmp,input=(STUB+body+TEST).encode(),check=True)
        lines=sp.check_output(['./labels'],cwd=tmp,text=True).splitlines()
    result=[]
    for line in lines:
        rc,reply,name=line.split()
        result.append(dict(rc=int(rc),response=int(reply),label=name))
    if len(result)!=12:raise ValueError('matrix')
    return dict(mode='offline fixtures only',cases=result,checked_single_query=True,
                label_source_sha256=hashlib.sha256(body.encode()).hexdigest())
if __name__=='__main__':
    print(json.dumps(test(),indent=2,sort_keys=True))
