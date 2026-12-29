/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef CTC_REV11_STEPS_H
#define CTC_REV11_STEPS_H

/* The type, byte count and delay are all significant. Several two-byte
 * payloads use DCS long writes in this board's actual initialization table. */
struct ctc_step {
	unsigned char type;
	unsigned char delay_ms;
	unsigned char len;
	unsigned char payload[48];
};
#include "ctc-data.h"

typedef int (*ctc_send_fn)(void *, const struct ctc_step *, int);
typedef void (*ctc_wait_fn)(void *, unsigned int);

static inline int ctc_sequence(void *opaque, int on, ctc_send_fn send,
			       ctc_wait_fn delay)
{
	const struct ctc_step *steps = on ? ctc_on : ctc_off;
	unsigned int count = on ? sizeof(ctc_on) / sizeof(*steps) :
				  sizeof(ctc_off) / sizeof(*steps);
	unsigned int i;
	int ret;

	for (i = 0; i < count; i++) {
		ret = send(opaque, &steps[i], on);
		if (ret < 0)
			return ret;
		if (steps[i].delay_ms)
			delay(opaque, steps[i].delay_ms);
	}
	return 0;
}

static inline int ctc_luminance(void *opaque, unsigned char value,
				ctc_send_fn send)
{
	const struct ctc_step step = { 0x15, 1, 2, { 0x51, ctc_brightness[value] } };

	return send(opaque, &step, 0);
}
#endif

