// SPDX-License-Identifier: BSD-3-Clause
// A narrowly scoped compatibility test for lk2nd v23.1 on an AOI1 phone.
// This file is compiled into the bootloader, not loaded into a Linux kernel.
// No app API, USB commands, user input, register writes or mode switch here.
#include "../../lk2nd/device/device.h"
#include <libfdt.h>
#include <platform.h>
#include <platform/debug.h>

#define AVB_COMPILATION
#include "../../platform/msm_shared/avb/libavb/avb_sha.h"
#define avb_memcpy memcpy
#define avb_memset memset
#include "../../platform/msm_shared/avb/libavb/avb_sha256.c"
#undef avb_memcpy
#undef avb_memset

#define CTC_FB_LENGTH 12806144u
#define CTC_FB_CAPACITY (15u * 1024u * 1024u)
#define CTC_PRIMARY_CAPACITY (13u * 1024u * 1024u)

static int ctc_admitted;
static bool ctc_header_ok(const uint8_t *data)
{
    static const uint8_t expected[] = { 
        0x96, 0x87, 0x5a, 0xb1, 0xca, 0xfc, 0x32, 0xa3,
        0x22, 0x44, 0x5e, 0xb3, 0x14, 0xad, 0x3a, 0x5c,
        0x19, 0x97, 0x07, 0x7d, 0x7d, 0x0b, 0x96, 0x7d,
        0x20, 0x23, 0xf3, 0x27, 0xa0, 0xba, 0x84, 0x33
    };
    AvbSHA256Ctx ctx;
    avb_sha256_init(&ctx);
    avb_sha256_update(&ctx, data, 2048);
    return !memcmp(expected, avb_sha256_final(&ctx), sizeof(expected));
}

static bool ctc_payload_ok(const uint8_t *data, const uint8_t *footer)
{
    static const uint8_t expected[] = { 
        0x5d, 0xae, 0x41, 0xee, 0x7e, 0xcd, 0x38, 0x38,
        0xfa, 0xb2, 0x80, 0x21, 0x9d, 0xc2, 0x2c, 0x28,
        0x32, 0xa9, 0x24, 0x55, 0x22, 0x85, 0xde, 0x26,
        0xbb, 0x08, 0x1a, 0x6f, 0x8d, 0x92, 0x07, 0x79
    };
    AvbSHA256Ctx ctx;
    avb_sha256_init(&ctx);
    avb_sha256_update(&ctx, data, CTC_FB_LENGTH);
    avb_sha256_update(&ctx, footer, 16);
    return !memcmp(expected, avb_sha256_final(&ctx), sizeof(expected));
}

static bool ctc_board_ok(void)
{
    const struct lk2nd_device *d = &lk2nd_dev;
    int size;
    const fdt32_t *ids;
    if (!d->dtb || !d->compatible || !d->model || !d->bootloader ||
        !d->panel.name || !d->cmdline ||
        strcmp(d->compatible, "samsung,fortunaltectc") ||
        strcmp(d->model, "Samsung Galaxy Grand Prime (SM-G5309W)") ||
        strcmp(d->bootloader, "G5309WKEU1AOI1") ||
        strcmp(d->panel.name, "qcom,mdss_dsi_hx8389c_qhd_video"))
        return false;
    ids = fdt_getprop(d->dtb, 0, "qcom,board-id", &size);
    if (!ids || size != 8 || fdt32_to_cpu(ids[0]) != 0xce08ff01 ||
            fdt32_to_cpu(ids[1]) != 11)
        return false;
    ids = fdt_getprop(d->dtb, 0, "qcom,msm-id", &size);
    return ids && size == 8 && fdt32_to_cpu(ids[0]) == 206 &&
           fdt32_to_cpu(ids[1]) == 0;
}

/* The Qualcomm boot ABI is detected by lk2nd's normal scm_init(). Use INFO
 * only, never the transition function. The legacy INFO argument encoding
 * is documented in drivers/soc/qcom/scm.c, scm_is_call_available(). */
const char *ctc_boot_abi_label(void);
const char *ctc_boot_abi_label(void)
{
    int result;
    if (!ctc_admitted)
        return NULL;
    ctc_admitted = 0;
    if (is_scm_armv8_support()) {
        result = is_scm_call_available(SCM_SVC_MILESTONE_32_64_ID,
                                       SCM_SVC_MILESTONE_CMD_ID);
        if (result == 1) return "r11a.armv8.available";
        if (!result) return "r11a.armv8.unavailable";
        return "r11a.armv8.unknown";
    } else {
        const uint32_t query = (SCM_SVC_MILESTONE_32_64_ID << 10) |
                               SCM_SVC_MILESTONE_CMD_ID;
        uint32_t answer = ~0u;
        result = scm_call(SCM_SVC_INFO, IS_CALL_AVAIL_CMD, &query,
                          sizeof(query), &answer, sizeof(answer));
        if (result) return "r11a.legacy.unknown";
        if (answer == 1) return "r11a.legacy.available";
        if (!answer) return "r11a.legacy.unavailable";
        return "r11a.legacy.unknown";
    }
}
