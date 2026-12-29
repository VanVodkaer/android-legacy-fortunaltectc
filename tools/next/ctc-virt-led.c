// SPDX-License-Identifier: GPL-2.0-only
/* QEMU-only memory-backed backlight and timer. No bus or real output. */
#include <linux/init.h>
#include <linux/leds.h>
#include <linux/jiffies.h>
#include <linux/kernel.h>
#include <linux/of.h>
#include <linux/spinlock.h>
#include "../../../drivers/staging/android/timed_output.h"

#ifndef CONFIG_ARCH_VIRT
#error "Only for the emulated virt machine"
#endif

static unsigned long output_end;
static DEFINE_SPINLOCK(output_lock);
static void panel_set(struct led_classdev *led, enum led_brightness brightness)
{
	/* The LED class core already keeps the current value for readback. */
	pr_info_once("CTC_LED first update=%u\n", (unsigned int)brightness);
}
static struct led_classdev backlight = {
	.name = "lcd-backlight",
	.brightness = 128,
	.max_brightness = LED_FULL,
	.brightness_set = panel_set,
};
static void timer_set(struct timed_output_dev *dev, int ms)
{
	unsigned long flags;
	spin_lock_irqsave(&output_lock, flags);
	output_end = jiffies + msecs_to_jiffies(clamp(ms, 0, 15000));
	spin_unlock_irqrestore(&output_lock, flags);
}
static int timer_left(struct timed_output_dev *dev)
{
	unsigned long flags, now, ms;
	spin_lock_irqsave(&output_lock, flags);
	now = jiffies;
	ms = time_after(output_end, now) ? jiffies_to_msecs(output_end - now) : 0;
	spin_unlock_irqrestore(&output_lock, flags);
	return (int)ms;
}
static struct timed_output_dev vibration = {
	.name = "vibrator",
	.enable = timer_set,
	.get_time = timer_left,
};
static int __init virtual_peripherals(void)
{
	int result;
	if (!of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;
	result = led_classdev_register(NULL, &backlight);
	if (result)
		return result;
	output_end = jiffies;
	result = timed_output_dev_register(&vibration);
	if (result) {
		led_classdev_unregister(&backlight);
		return result;
	}
	pr_info("CTC_LED virtual backlight and timer registered\n");
	return 0;
}
late_initcall(virtual_peripherals);

