/* SPDX-License-Identifier: Apache-2.0 */
#define CTC_TEST 1
#include "ctc-gralloc.c"
#include <assert.h>
#include <stdio.h>
static struct allocdev backend;
static int calls,closed,released,bytes,want_w,want_h,want_usage,want_fmt;
static int sized(struct allocdev *d,int w,int h,int f,int u,handle *b,int *stride,int n) {
    assert(d==&backend && w==want_w && h==want_h && u==want_usage && f==want_fmt);
    *b=d;*stride=w;bytes=n;calls++;return 0;
}
static int plain(struct allocdev *d,int w,int h,int f,int u,handle *b,int *s) {
    return sized(d,w,h,f,u,b,s,0);
}
static int close_dev(struct device *d) {assert(d==&backend.common);closed++;return 0;}
static int release_buf(struct allocdev *d,handle b) {assert(d==b && d==&backend);released++;return 0;}
static int start_dev(const struct module *m,const char *name,struct device **d) {
    assert(m==&provider->common && name);
    backend=(struct allocdev){.common={.module=m,.close=close_dev},.alloc=plain,.release=release_buf};
    *d=&backend.common;return 0;
}
int main(void) {
    const struct methods backops={start_dev};
    const struct gralloc original={.common={.methods=&backops}};
    provider=&original;alloc_size=sized;
    struct device *dev;
    assert(ops.open(&HMI.common,"fb0",&dev)==0 && dev==&backend.common);
    assert(ops.open(&HMI.common,"gpu0",&dev)==0 && dev!=&backend.common);
    struct allocdev *d=(struct allocdev *)dev;
    int dims[]={1,2,16,32,64,65,128,540,960};
    int usage[]={0,3,0x100,0x200,0x800,0xb00,0x4300,0x10b00,0x20b00,0x40b00,0x10000b00,0x300};
    for (int x=0;x<9;x++) for (int y=0;y<9;y++)
        for(int f=0;f<8;f++) for(int u=0;u<12;u++) {
            handle b=NULL;int stride;
            want_w=dims[x];want_h=dims[y];want_usage=usage[u];want_fmt=f;
            int need=(!x && !y && f==1 && (u==3 || u==11));
            assert(!d->alloc(d,want_w,want_h,f,want_usage,&b,&stride));
            assert(bytes==(need?5242880:0) && stride==want_w);
            assert(!d->release(d,b));
        }
    assert(calls==7776 && released==calls && !dev->close(dev) && closed==1);
    alloc_size=NULL;
    assert(!ops.open(&HMI.common,"gpu0",&dev) && dev==&backend.common);
    puts("PASS 7776 ARM32 buffer requests, dimensions, stride, flags, close/free, original provider fallback");
    return 0;
}
