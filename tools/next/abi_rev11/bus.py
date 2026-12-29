#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the compiled Rev11 Adhoc bus allocator under ILP32 and LP64. No devices."""
import hashlib,json,re,sys,tempfile,subprocess as sp
from pathlib import Path
pre=r'''
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define GFP_KERNEL 0
#define ZERO_OR_NULL_PTR(x) (!(x))
#define MSM_BUS_ERR(...) fprintf(stderr,__VA_ARGS__)
struct msm_bus_client { unsigned int sequence; };
static size_t storage;
static unsigned int grow;
static void *kzalloc(size_t n,int flags) {
    if (flags || storage || n!=50*sizeof(void*)) abort();
    void *v=calloc(1,n);
    if(v) storage=n;
    return v;
}
static void *krealloc(void *p,size_t n,int flags) {
    if(flags || !p || n!=storage+50*sizeof(void*)) abort();
    void *m=malloc(n);
    if(!m) abort();
    memcpy(m,p,storage); memset((char*)m+storage, 0x55, n-storage);
    free(p); storage=n; grow++; return m;
}
'''
post=r'''
static struct msm_bus_client users[252],replacements[252];
int main(void) {
    unsigned used=0,reused=0;
    for (int i=1;i<=251;++i) {
        users[i].sequence=i;
        if(gen_handle(&users[i])!=(uint32_t)i) return 21;
        ++used;
        for (int k=0;k<handle_list.num_entries;++k) {
            if(handle_list.cl_list[k]!=((k>0&&k<=i)?&users[k]:NULL)) return 22;
        }
    }
    for(int i=3;i<=251;i+=3) handle_list.cl_list[i]=NULL;
    for(int i=3;i<=251;i+=3) {
        replacements[i].sequence=i+1000;
        if(gen_handle(&replacements[i])!=(uint32_t)i) return 23;
        reused++;
    }
    for(int i=1;i<=251;++i) {
        if(handle_list.cl_list[i]->sequence!=(unsigned)(i%3?i:i+1000))return 24;
    }
    if(handle_list.num_entries!=300 || handle_list.cl_list[0] || grow!=5 || reused!=83) return 25;
    printf("{\"bits\":%zu,\"entries\":%d,\"users\":%u,\"reused\":%u,\"moved\":%u,\"storage\":%zu}\n",
        sizeof(void*)*8, handle_list.num_entries,used,reused,grow,storage);
    free(handle_list.cl_list);
    return 0;
}
'''
def run(tree,armroot,a64root,out):
    source=tree/'drivers/platform/msm/msm_bus/msm_bus_arb_adhoc.c'
    s=source.read_text()
    n=re.search(r'^#define NUM_CL_HANDLES\s+50$',s,re.M)
    if not n: raise ValueError("handle count")
    def piece(start,stop):
        i=s.index(start)
        return s[i:s.index(stop,i)]
    actual=n[0]+'\n'+piece('struct handle_type {','struct list_head input_list;')+piece('static int alloc_handle_lst(int size)','static uint32_t register_client_adhoc(')
    obj={'source':hashlib.sha256(source.read_bytes()).hexdigest(),'snippet':hashlib.sha256(actual.encode()).hexdigest(),'results':[]}
    with tempfile.TemporaryDirectory() as folder:
        p=Path(folder)
        (p/'test.c').write_text(pre+actual+post)
        for triplet,qemu,sroot,bits in [('arm-linux-gnueabi','arm',armroot,32),('aarch64-linux-gnu','aarch64',a64root,64)]:
            cmd=[triplet+'-gcc','-std=gnu11','-O2','-Wall','-Werror','-static','--sysroot='+str(sroot.resolve()),'test.c','-o','unit']
            sp.run(cmd,check=True,cwd=p)
            row=json.loads(sp.check_output(['qemu-'+qemu+'-static','./unit'],cwd=p,timeout=10))
            if row!={'bits':bits,'entries':300,'users':251,'reused':83,'moved':5,'storage':bits*300//8}:raise ValueError(row)
            obj['results'].append(row)
            print('PASS',row)
    with out.open('x') as f:json.dump(obj,f,sort_keys=True,indent=2);f.write('\n')
if __name__=='__main__':run(*(Path(t) for t in sys.argv[1:]))
