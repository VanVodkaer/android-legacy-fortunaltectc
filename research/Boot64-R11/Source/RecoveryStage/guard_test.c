// SPDX-License-Identifier: BSD-3-Clause
// UID 2000, stdin is exactly FB1, no storage access in this program.
// Build from the same lk2nd functions used by the diagnostic loader. The
// source of the availability query is deliberately NOT linked here.
#include "identity.inc"
#include "local_hash.inc"
#include "restrictions.inc"

static bool payload(const uint8_t *p) {
    return ctc_payload_ok(p, p+CTC_FB_LENGTH);
}
static int exercise_board(const char *params){
    unsigned bad=check_matches(params);
    int n=match(ctl,params);
    OK(n>0);
    lk2nd_dev.dtb=ctl;
    lk2nd_dev.compatible=fdt_getprop(ctl,n,"compatible",NULL);
    lk2nd_dev.model=fdt_getprop(ctl,n,"model",NULL);
    OK(ctc_board_ok());
    struct lk2nd_device keep=lk2nd_dev;
#define BAD_CHANGE(what,value) do { lk2nd_dev.what=value; OK(!ctc_board_ok()); ++bad; lk2nd_dev=keep; } while (0)
    BAD_CHANGE(bootloader,NULL);
    BAD_CHANGE(bootloader,"G5309WKEU1AOI2");
    BAD_CHANGE(model,"Samsung Galaxy Grand Prime (SM-G530W)");
    BAD_CHANGE(compatible,"samsung,fortunalte");
    BAD_CHANGE(panel.name,"qcom,mdss_dsi_hx8389c_qhd_cmd");
    BAD_CHANGE(cmdline,NULL);
    BAD_CHANGE(dtb,NULL);
    static uint64_t mem[4096];
    void *trial=mem;
    for(int i=0;i<4;++i){
        OK(!fdt_open_into(ctl,trial,sizeof(mem)));
        int length;
        const char *prop=i<2?"qcom,board-id":"qcom,msm-id";
        fdt32_t *value=fdt_getprop_w(trial,0,prop,&length);
        OK(value && length==8);
        value[i%2]^=cpu_to_fdt32(1);
        BAD_CHANGE(dtb,trial);
    }
    OK(ctc_board_ok());
    return bad;
}
int main(void){
    char params[512];
    OK(sizeof(void *)==4 && getuid()==2000);
    platform_identity(params,sizeof(params));
    int rejected=exercise_board(params);
    uint8_t *img=malloc(CTC_FB_LENGTH+16);
    OK(img && fread(img,1,CTC_FB_LENGTH+16,stdin)==CTC_FB_LENGTH+16 && getchar()==EOF && !ferror(stdin));
    OK(ctc_header_ok(img) && payload(img));
    choose(img+2048,32);
    const uint32_t pos[]={0,2047,2048,2048+5432792,0xc10000,0xc10800,CTC_FB_LENGTH-1,CTC_FB_LENGTH,CTC_FB_LENGTH+15};
    int changed=0;
    for(size_t j=0;j<sizeof(pos)/sizeof(pos[0]);++j){
        img[pos[j]]^=1;
        if(pos[j]<2048)OK(!ctc_header_ok(img));
        OK(!payload(img));++changed;
        img[pos[j]]^=1;
    }
    OK(ctc_header_ok(img) && payload(img));
    // Try the chosen-property delivery on the actual recovery DT, in memory.
    uint8_t *slot=img+0xc10800;
    unsigned char *dt=calloc(1,262144);
    OK(dt && !fdt_check_full(slot,0x26000) && !fdt_open_into(slot,dt,262144));
    int node=fdt_path_offset(dt,"/chosen");
    OK(node>=0 && !fdt_getprop(dt,node,"ctc,stage-r11",NULL));
    OK(!fdt_setprop_string(dt,node,"ctc,stage-r11","test-only"));
    OK(!fdt_pack(dt));
    int len=0;
    const char *label=fdt_getprop(dt,fdt_path_offset(dt,"/chosen"),"ctc,stage-r11",&len);
    OK(label && len==10 && !strcmp(label,"test-only"));
    OK(payload(img));
    free(img);free(dt);
    printf("CTC_R11A uid=2000 match=1 fb1=1 rejected=%d changed=%d chosen=1 bytes=%u\n",
            rejected,changed,CTC_FB_LENGTH+16);
    return 0;
}
