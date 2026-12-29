// SPDX-License-Identifier: GPL-2.0-only
/*
 * Test-only I2C adapter. Only built with make CTC_IIO_MOCK=y and only
 * registered on QEMU's ARM virt. It owns no physical controller or pins.
 */
#include <linux/i2c.h>
#include <linux/init.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/string.h>

static u8 ctc_regs[2][128] = {
	[0] = { [0x0f] = 0x34 }, /* invalid ID: probe must stop before writing */
	[1] = {
		[0x0f] = 0x41, [0x27] = 0x0f,
		[0x28] = 0x00, [0x29] = 0x40, /* +16384 */
		[0x2a] = 0x00, [0x2b] = 0xe0, /* -8192 */
		[0x2c] = 0x00, [0x2d] = 0x10, /* +4096 */
	},
};

static int ctc_reads[2], ctc_writes[2];
static int ctc_bus_xfer(struct i2c_adapter *a, struct i2c_msg *msg, int n)
{
	unsigned int reg, bank;
	struct i2c_msg *read;

	if (n < 1 || n > 2 || msg->addr < 0x1c || msg->addr > 0x1d ||
	    msg->flags & I2C_M_RD || !msg->len)
		return -EOPNOTSUPP;
	bank = msg->addr - 0x1c;
	reg = msg->buf[0] & 0x7f;
	if (n == 2) {
		read = msg + 1;
		if (msg->len != 1 || !(read->flags & I2C_M_RD) ||
		    read->addr != msg->addr || reg + read->len > 128)
			return -EINVAL;
		if (reg == 0x0f)
			ctc_reads[bank]++;
		memcpy(read->buf, &ctc_regs[bank][reg], read->len);
		return 2;
	}
	if (msg->len <= 1 || reg + msg->len - 1 > 128)
		return -EINVAL;
	ctc_writes[bank]++;
	memcpy(&ctc_regs[bank][reg], msg->buf + 1, msg->len - 1);
	return 1;
}

static u32 ctc_bus_caps(struct i2c_adapter *a)
{
	return I2C_FUNC_I2C;
}

static const struct i2c_algorithm ctc_bus_ops = {
	.xfer = ctc_bus_xfer,
	.functionality = ctc_bus_caps,
};

static struct i2c_adapter ctc_lab_adapter = {
	.owner = THIS_MODULE,
	.name = "CTC-memory-only-IIO-test",
	.algo = &ctc_bus_ops,
};

static int __init ctc_test_i2c_init(void)
{
	struct i2c_board_info info = { I2C_BOARD_INFO("k2hh", 0x1d) };
	struct i2c_client *good, *bad;
	int ret;

	if (!of_machine_is_compatible("linux,dummy-virt"))
		return 0;
	ret = i2c_add_adapter(&ctc_lab_adapter);
	if (ret)
		return ret;
	good = i2c_new_client_device(&ctc_lab_adapter, &info);
	if (IS_ERR(good)) {
		i2c_del_adapter(&ctc_lab_adapter);
		return PTR_ERR(good);
	}
	info.addr = 0x1c;
	bad = i2c_new_client_device(&ctc_lab_adapter, &info);
	if (IS_ERR(bad)) {
		i2c_del_adapter(&ctc_lab_adapter);
		return PTR_ERR(bad);
	}
	if (!good->dev.driver || bad->dev.driver || !ctc_reads[0] ||
	    !ctc_reads[1] || ctc_writes[0] || !ctc_writes[1]) {
		pr_err("CTC_I2C_MOCK bad reads %d writes %d good reads %d writes %d\n",
		       ctc_reads[0], ctc_writes[0], ctc_reads[1], ctc_writes[1]);
		i2c_del_adapter(&ctc_lab_adapter);
		return -EINVAL;
	}
	pr_info("CTC_I2C_MOCK ID=0x41 accepted, ID=0x34 rejected, invalid writes=0\n");
	return 0;
}
late_initcall_sync(ctc_test_i2c_init);

