// SPDX-License-Identifier: GPL-2.0-only
/* Ordinary system memory for the isolated ARM virt development board.
 * No carveout, physical address mapping or device-specific ioctls.
 */
#include <linux/err.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include "ion.h"
#include "ion_priv.h"

#if !defined(CONFIG_ARCH_VIRT) || defined(CONFIG_ARCH_MSM)
#error "This file belongs to the CTC QEMU-only ARM virt kernel."
#endif

static struct ion_platform_heap ctc_heap = {
	.type = ION_HEAP_TYPE_SYSTEM,
	.id = ION_HEAP_TYPE_SYSTEM,
	.name = "system",
};

/* The virtual board has no protected heap. Fail closed for all such requests. */
int ion_heap_allow_secure_allocation(enum ion_heap_type type)
{
	return 0;
}

static int __init ctc_ion_init(void)
{
	struct ion_heap *heap;
	struct ion_device *dev;

	heap = ion_heap_create(&ctc_heap);
	if (IS_ERR_OR_NULL(heap))
		return heap ? PTR_ERR(heap) : -ENOMEM;
	dev = ion_device_create(NULL);
	if (IS_ERR_OR_NULL(dev)) {
		ion_heap_destroy(heap);
		return dev ? PTR_ERR(dev) : -ENOMEM;
	}
	ion_device_add_heap(dev, heap);
	pr_info("CTC_VIRT_ION system heap ready, mask=%u\n", ION_HEAP_SYSTEM_MASK);
	return 0;
}
device_initcall(ctc_ion_init);
