/* SPDX-License-Identifier: GPL-2.0-only */
/* Pure in-memory sink. No Linux framebuffer, panel GPIOs or DSI controller. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "ctc-steps.h"

struct journal {
	int emit, fail, on, output, last;
	unsigned int wait;
};
static int record(void *opaque, const struct ctc_step *s, int low_power)
{
	struct journal *j=opaque;
	assert(low_power==j->on);
	assert(s->len<=sizeof(s->payload) && s->len>0);
	if(++j->emit==j->fail)return -42;
	if(j->output) {
		printf("%s %02x %d ",j->on?"on":"off",s->type,s->delay_ms);
		for(int i=0;i<s->len;i++)printf("%02x",s->payload[i]);
		puts("");
	}
	if(s->type==0x15) {
		assert(s->len==2 && s->payload[0]==0x51 && s->delay_ms==1);
		assert(s->payload[1]>=j->last);
		j->last=s->payload[1];
	}
	return 0;
}
static void wait_ms(void *opaque,unsigned int ms)
{
	struct journal *j=opaque;
	j->wait+=ms;
}
int main(void)
{
	for(int on=0;on<2;on++){
		const int count=on?26:2;
		struct journal j={.on=on,.output=1};
		assert(ctc_sequence(&j,on,record,wait_ms)==0);
		assert(j.emit==count && j.wait==(on?165u:120u));
		for(int fail=1;fail<=count;fail++) {
			struct journal m={.on=on,.fail=fail};
			assert(ctc_sequence(&m,on,record,wait_ms)==-42);
			assert(m.emit==fail);
		}
	}
	struct journal j={0};
	for(int level=0;level<256;level++){
		assert(ctc_luminance(&j,(unsigned char)level,record)==0);
		assert(j.last==ctc_brightness[level]);
		printf("brightness %d %d\n",level,j.last);
	}
	assert(j.emit==256 && j.last==255);
	assert(!ctc_brightness[0] && ctc_brightness[83]==68 && ctc_brightness[224]==220);
	puts("PANEL_SEQUENCE_OK on=26 off=2 errors=28 brightness=256");
	return 0;
}

