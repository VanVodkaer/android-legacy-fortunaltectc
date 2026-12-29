// SPDX-License-Identifier: BSD-3-Clause
/* Legacy ABI only, as identified by R11a on this AOI1 board. The 32-bit
 * kernel uses INFO.IS_CALL_AVAIL with (service << 10) | command. The four
 * constants are from the kernel's scm.c and scm-boot.h, and lk2nd's scm.h.
 * No call to a target service, no command supplied by the caller. */
#define CTC_INFO_ABI "r11b.legacy."
#define CTC_MC_ADDR_ID 0x11u
#define CTC_ADDR_ID 0x01u
static char ctc_info_status[] = CTC_INFO_ABI "INMNSNAN";

const char *ctc_boot_abi_label(void);
const char *ctc_boot_abi_label(void)
{
    static const uint32_t selfcheck = (SCM_SVC_INFO << 10) | IS_CALL_AVAIL_CMD;
    static const uint32_t multi = (SCM_SVC_BOOT << 10) | CTC_MC_ADDR_ID;
    static const uint32_t single = (SCM_SVC_BOOT << 10) | CTC_ADDR_ID;
    static const uint32_t transition = (SCM_SVC_MILESTONE_32_64_ID << 10) |
                                        SCM_SVC_MILESTONE_CMD_ID;
    char *const states = ctc_info_status + sizeof(CTC_INFO_ABI) - 1;
    uint32_t reply;
    int rc;
    if (!ctc_admitted)
        return NULL;
    ctc_admitted = 0;
    if (is_scm_armv8_support())
        return "r11b.unexpected-abi";

    /* Reinitialise the sentinel before every call. A valid zero is distinct
     * from a transport error or an untouched response buffer. */
#define CTC_CHECK(constant, pos) do {                                           \
    reply = ~0u;                                                                \
    rc = scm_call(SCM_SVC_INFO, IS_CALL_AVAIL_CMD, &(constant),                  \
                  sizeof(constant), &reply, sizeof(reply));                     \
    if (rc || reply > 1) {                                                      \
        states[(pos)] = 'E';                                                    \
        return ctc_info_status;                                                 \
    }                                                                           \
    states[(pos)] = reply ? '1' : '0';                                          \
} while (0)

    CTC_CHECK(selfcheck, 1);
    CTC_CHECK(multi, 3);
    if (!reply) {
        CTC_CHECK(single, 5);
        if (!reply)
            return ctc_info_status;   /* no matching positive control */
    }
    CTC_CHECK(transition, 7);
#undef CTC_CHECK
    return ctc_info_status;
}
