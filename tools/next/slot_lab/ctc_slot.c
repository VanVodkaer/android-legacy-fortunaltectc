// SPDX-License-Identifier: GPL-2.0-only
/*
 * Read the board's SIM slot-count strap once, after its DT provider is ready.
 * This describes the board layout, not inserted cards, SIM identities or radio
 * registration. The SM-G5309W rev11 firmware calls this node "simslot".
 */
#include <linux/errno.h>
#include <linux/gpio.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_gpio.h>
#include <linux/platform_device.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>

static int ctc_slot_sample(struct device_node *np)
{
	enum of_gpio_flags flags = 0;
	bool low_is_dual;
	int pin, raw, ret;

	pin = of_get_named_gpio_flags(np, "samsung,sim-slot", 0, &flags);
	if (pin < 0)
		return pin;

	/*
	 * On this pre-gpiod kernel gpio_get_value_cansleep reads a physical
	 * level. Apply polarity once. Never assume a global GPIO chip base.
	 */
	low_is_dual = of_property_read_bool(np, "low-is-dual") ||
		      !!(flags & OF_GPIO_ACTIVE_LOW);
	ret = gpio_request_one(pin, GPIOF_IN, "ctc-slot-config");
	if (ret)
		return ret;
	raw = gpio_get_value_cansleep(pin);
	gpio_free(pin);
	if (raw < 0)
		return raw;
	return (!!raw != low_is_dual) ? 2 : 1;
}

static int ctc_slot_show(struct seq_file *seq, void *unused)
{
	seq_printf(seq, "%u\n", *(const unsigned int *)seq->private);
	return 0;
}

static int ctc_slot_open(struct inode *inode, struct file *file)
{
	return single_open(file, ctc_slot_show, PDE_DATA(inode));
}

static const struct file_operations ctc_slot_fops = {
	.owner = THIS_MODULE,
	.open = ctc_slot_open,
	.read = seq_read,
	.llseek = seq_lseek,
	.release = single_release,
};

static int ctc_slot_probe(struct platform_device *pdev)
{
	static unsigned int profiles[] = { 1, 2 };
	struct proc_dir_entry *entry;
	int count;

	if (!pdev->dev.of_node)
		return -ENODEV;
	count = ctc_slot_sample(pdev->dev.of_node);
	if (count < 0)
		return count;
	entry = proc_create_data("simslot_count", 0444, NULL,
				 &ctc_slot_fops, &profiles[count - 1]);
	if (!entry)
		return -ENOMEM;
	platform_set_drvdata(pdev, entry);
	return 0;
}

static int ctc_slot_remove(struct platform_device *pdev)
{
	proc_remove(platform_get_drvdata(pdev));
	platform_set_drvdata(pdev, NULL);
	return 0;
}

static const struct of_device_id ctc_slot_match[] = {
	{ .compatible = "simslot" },
	{ }
};
MODULE_DEVICE_TABLE(of, ctc_slot_match);

static struct platform_driver ctc_slot_driver = {
	.probe = ctc_slot_probe,
	.remove = ctc_slot_remove,
	.driver = {
		.name = "ctc-slot-config",
		.owner = THIS_MODULE,
		.of_match_table = ctc_slot_match,
	},
};
module_platform_driver(ctc_slot_driver);
MODULE_DESCRIPTION("SM-G5309W board SIM slot count from device tree");
MODULE_LICENSE("GPL v2");
