// SPDX-License-Identifier: Apache-2.0
// Offline only. Checks the exact *existing* Android policy used by this board.
#include <stdio.h>
#include <string.h>
#include <sepol/sepol.h>
#include <sepol/policydb/services.h>

static int perm(const char *from,const char *to,const char *cls,const char *p,int want) {
    sepol_security_id_t s,t;
    sepol_security_class_t c;
    sepol_access_vector_t bits;
    struct sepol_av_decision d={0};
    if (sepol_context_to_sid(from,strlen(from)+1,&s) ||
        sepol_context_to_sid(to,strlen(to)+1,&t) ||
        sepol_string_to_security_class(cls,&c) ||
        sepol_string_to_av_perm(c,p,&bits) ||
        sepol_compute_av(s,t,c,bits,&d)) return 2;
    int ok=(d.allowed&bits)==bits;
    printf("%s %s %s %s %d\n",from,to,cls,p,ok);
    return want>=0 && ok!=want;
}
#define D(x) "u:r:" x ":s0"
#define O(x) "u:object_r:" x ":s0"
#define TEST(a,b,c,p,w) errors += perm(a,b,c,p,w)
int main(void) {
    if (sepol_set_policydb_from_file(stdin)) return 3;
    int errors=0;
    TEST(D("ueventd"),O("vfat"),"dir","search",0);
    TEST(D("ueventd"),O("firmware_file"),"dir","search",1);
    TEST(D("ueventd"),O("firmware_file"),"file","open",1);
    TEST(D("ueventd"),O("firmware_file"),"file","read",1);
    TEST(D("ueventd"),O("firmware_file"),"file","write",0);
    TEST(D("ueventd"),D("ueventd"),"capability","dac_override",-1);
    TEST(D("ueventd"),D("ueventd"),"capability","dac_read_search",-1);
    TEST(D("init"),O("firmware_file"),"dir","mounton",1);
    TEST(D("init"),O("vfat"),"filesystem","relabelfrom",1);
    TEST(D("init"),O("firmware_file"),"filesystem","relabelto",1);
    TEST(D("init"),O("firmware_file"),"filesystem","mount",1);
    TEST(O("firmware_file"),O("firmware_file"),"filesystem","associate",1);
    TEST(D("rmt_storage"),O("sysfs_wake_lock"),"file","write",1);
    TEST(D("rmt_storage"),O("sysfs_uio_file"),"file","open",1);
    TEST(D("rmt_storage"),O("sysfs_uio_file"),"file","read",1);
    TEST(D("rmt_storage"),O("sysfs_uio_file"),"file","write",0);
    TEST(D("hal_health_default"),O("sysfs_battery_supply"),"file","read",1);
    TEST(D("hal_health_default"),O("sysfs_usb_supply"),"file","read",1);
    return errors?1:0;
}
