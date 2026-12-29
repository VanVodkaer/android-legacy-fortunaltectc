// SPDX-License-Identifier: Apache-2.0
// Offline compatibility check for two board HAL readouts. No policy changes.
#include <stdio.h>
#include <string.h>
#include <sepol/sepol.h>
#include <sepol/policydb/services.h>
static int get_read(char *from,char *to) {
    sepol_security_id_t s,t;
    sepol_security_class_t cls;
    sepol_access_vector_t r,o;
    struct sepol_av_decision a={0};
    if(sepol_context_to_sid(from,strlen(from)+1,&s) ||
       sepol_context_to_sid(to,strlen(to)+1,&t) ||
       sepol_string_to_security_class("file",&cls) ||
       sepol_string_to_av_perm(cls,"read",&r) ||
       sepol_string_to_av_perm(cls,"open",&o) ||
       sepol_compute_av(s,t,cls,r|o,&a)) return -1;
    return (a.allowed&(r|o))==(r|o);
}
int main(void) {
    if(sepol_set_policydb_from_file(stdin)) return 2;
    char h[]="u:r:hal_graphics_composer_default:s0";
    char l[]="u:r:hal_light_default:s0";
    int a=get_read(h,"u:object_r:sysfs:s0");
    int b=get_read(h,"u:object_r:sysfs_graphics:s0");
    int c=get_read(l,"u:object_r:sysfs_leds:s0");
    if(a<0 || b<0 || c<0) return 3;
    printf("composer_generic %d composer_graphics %d light_led %d\n",a,b,c);
    return 0;
}
