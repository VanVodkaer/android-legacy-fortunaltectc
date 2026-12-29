/* SPDX-License-Identifier: GPL-2.0-only */
/* Appended to the respective mdss translation units in two scratch files. */
#ifdef CONFIG_ARM64
#define CTC_TRANSLATE ctc_mdss_compat_cmd
#define CTC_NEW struct ctc_mdp_overlay32_r
#define CTC_COMMIT struct ctc_mdp_commit32_r
#define CTC_SET MSMFB_OVERLAY_SET32
#define CTC_GET MSMFB_OVERLAY_GET32
#else
#define CTC_TRANSLATE ctc_single_panel_cmd
#define CTC_NEW struct ctc_mdp_overlay_r
#define CTC_COMMIT struct ctc_mdp_commit_r
#define CTC_SET MSMFB_OVERLAY_SET
#define CTC_GET MSMFB_OVERLAY_GET
#endif
int ctc_vectors(unsigned char *output)
{
	unsigned int *out=(unsigned int *)output,i;
	volatile unsigned int test[9];
	test[0]=_IOWR(MSMFB_IOCTL_MAGIC,135,CTC_NEW);
	test[1]=_IOR(MSMFB_IOCTL_MAGIC,140,CTC_NEW);
	test[2]=_IOW(MSMFB_IOCTL_MAGIC,164,CTC_COMMIT);
	test[3]=CTC_SET; test[4]=CTC_GET; test[5]=MSMFB_DISPLAY_COMMIT;
	test[6]=_IOW(MSMFB_IOCTL_MAGIC,135,int);
	test[7]=_IOWR('V',135,CTC_NEW);
	test[8]=_IO(MSMFB_IOCTL_MAGIC,0);
	for(i=0;i<ARRAY_SIZE(test);i++){
		unsigned int a=test[i],b=CTC_TRANSLATE(a);
		if (b!=(i<3?test[i+3]:a))return -11;
#ifdef CONFIG_ARM64
		if(__do_compat_ioctl_nr(b)!=(b==CTC_SET?MSMFB_OVERLAY_SET:
		    b==CTC_GET?MSMFB_OVERLAY_GET:b))return -12;
#endif
		*out++=a;*out++=b;
	}
	return (unsigned char *)out-output;
}

