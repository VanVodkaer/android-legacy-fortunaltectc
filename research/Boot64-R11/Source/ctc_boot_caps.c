// SPDX-License-Identifier: GPL-2.0-only
/*
 * SM-G5309W (CTC, Rev11) boot protocol compatibility, HW1 only.
 * Ask the exported Qualcomm availability function for two control results and
 * the LK 23.1 kernel handoff service. Never invoke any of the queried calls.
 * No caller-supplied command, memory address, payload or action.
 */
#include <linux/module.h>
#include <linux/of.h>
#include <linux/string.h>
#include <soc/qcom/scm.h>
#include <soc/qcom/scm-boot.h>

/* IS_CALL_AVAIL_CMD in drivers/soc/qcom/scm.c in the HW1 release. */
#define QUERY_INFO_COMMAND 1u
/* SCM_SVC_MILESTONE_CMD_ID in lk2nd 23.1 platform/msm_shared/include/scm.h. */
#define LK_ARM64_ENTRY_AVAILABLE 0x0fu
static int info_check = -1;
static int boot_check = -1;
static int handoff_check = -1;
module_param(info_check, int, 0444);
module_param(boot_check, int, 0444);
module_param(handoff_check, int, 0444);

static int __init ctc_boot_caps_init(void)
{
    struct device_node *np;
    u32 id[2] = { 0 }, board[2] = { 0 };
    const char *model = NULL;
    int ok;
    np = of_find_node_by_path("/");
    if (!np)
        return -ENODEV;
    ok = !of_property_read_string(np, "model", &model) &&
         !strcmp(model, "Samsung FORTUNA PROJECT Rev11") &&
         !of_property_read_u32_array(np, "qcom,msm-id", id, 2) &&
         !of_property_read_u32_array(np, "qcom,board-id", board, 2) &&
         id[0] == 206 && id[1] == 0 &&
         board[0] == 0xce08ff01 && board[1] == 11;
    of_node_put(np);
    if (!ok)
        return -ENODEV;

    /* Reset the result parameters. A negative result is never "unsupported". */
    info_check = boot_check = handoff_check = -EAGAIN;
    info_check = scm_is_call_available(SCM_SVC_INFO, QUERY_INFO_COMMAND);
    if (info_check == 1) {
        boot_check = scm_is_call_available(SCM_SVC_BOOT, SCM_BOOT_ADDR);
        if (boot_check == 1)
            handoff_check = scm_is_call_available(SCM_SVC_BOOT, LK_ARM64_ENTRY_AVAILABLE);
    }
    return 0;
}
static void __exit ctc_boot_caps_exit(void) { }
module_init(ctc_boot_caps_init);
module_exit(ctc_boot_caps_exit);
MODULE_LICENSE("GPL v2");
MODULE_DESCRIPTION("CTC Rev11 read-only boot compatibility report for HW1");
