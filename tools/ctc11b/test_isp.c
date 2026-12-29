/* SPDX-License-Identifier: GPL-2.0-only */
/* Cross-compile against the same ISP API used by the ARM kernel. */
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <errno.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>
#define __user
#include <media/msmb_isp.h>
#define BUILD_BUG_ON(x) _Static_assert(!(x), #x)
#include "ctc_isp56.h"

int main(void) {
	const int page = sysconf(_SC_PAGESIZE);
	unsigned char *mem = mmap(NULL, page*2, PROT_READ|PROT_WRITE,
		MAP_ANONYMOUS|MAP_PRIVATE, -1, 0);
	assert(mem != MAP_FAILED && mprotect(mem + page, page, PROT_NONE) == 0);
	struct ctc_vfe_input56 *in = (void *)(mem+page-56);
	struct msm_vfe_input_cfg out;
	assert(CTC_ISP_INPUT_CFG56==0xc03856c7U);
	assert(VIDIOC_MSM_ISP_INPUT_CFG==0xc04856c7U);
	for (unsigned int i=0;i<36;i++) in->camif[i]=i+1;
	in->input_mux=1;
	in->pixel_pattern=2;
	in->input_format=0x30314742U;
	in->input_pix_clk=24000000U;
	for (unsigned int i=0;i<4;i++) {
		in->input_src=i;
		memset(&out,0xa5,sizeof(out));
		assert(!ctc_isp_expand56(CTC_ISP_INPUT_CFG56,in,&out));
		assert(out.input_src==i && out.input_pix_clk==in->input_pix_clk);
		assert(!memcmp(in,&out,i?2:36));
		for(unsigned int j=i?2:36;j<(i?64:52);j++) assert(!((unsigned char *)&out)[j]);
		if(!i) assert(!memcmp((char *)&out+52,(char *)in+36,20));
	}
	assert(ctc_isp_expand56(CTC_ISP_INPUT_CFG56,NULL,&out)==-EINVAL);
	assert(ctc_isp_expand56(CTC_ISP_INPUT_CFG56,in,NULL)==-EINVAL);
	for(unsigned int i=0;i<16384;i++) if(i!=56)
		assert(ctc_isp_expand56((0xc00056c7U|(i<<16)),in,&out)==-EINVAL);
	in->input_src=4;
	assert(ctc_isp_expand56(CTC_ISP_INPUT_CFG56,in,&out)==-EINVAL);
	in->input_src=0xffffffff;
	assert(ctc_isp_expand56(CTC_ISP_INPUT_CFG56,in,&out)==-EINVAL);
	puts("PASS ARMv7 PIX and RAW0/1/2. Legacy mapping 56 -> 72. Padding, guard page, 16383 other sizes, NULL and invalid input source checked.");
	return 0;
}
