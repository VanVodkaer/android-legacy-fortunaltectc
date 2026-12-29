# SPDX-License-Identifier: BSD-3-Clause
"""Constrain a disposable, pinned lk2nd 23.1 source tree to one FB1 boot."""
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
FLAGS = ['ENABLE_DISPLAY=0', 'LK2ND_DISPLAY=', 'ENABLE_PON_VIB_SUPPORT=false',
         'LK2ND_PARTITION_SIZE=', 'PANIC_REBOOT_MODE=NO_REBOOT']

def once(body, old, new):
    if body.count(old)!=1:
        raise ValueError("unexpected upstream anchor: "+repr(old[:60]))
    return body.replace(old,new)

def source(root, file, expected):
    path = root/file
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError('upstream mismatch: '+file)
    return path, data.decode()

def install(root):
    linker, layout = source(root,'arch/arm/system-onesegment.ld','8ca02db60609ce6b11887aa5e5c25842eb0e5a801b079e9a24db8265a675fa50')
    layout = once(layout, 'KEEP (*(.fastboot_init))', '*(.fastboot_init)')
    ab, code = source(root,'app/aboot/aboot.c','856014e10205d5108ba414d7ab756af894f9e69498a2ae5816312002a0284a47')
    dt, tree = source(root,'platform/msm_shared/dev_tree.c','848abbf34c328d620bf0e98752054f02a35bbbf805b114b057987f94d710f511')
    mw, mmc = source(root,'platform/msm_shared/mmc_wrapper.c','d7be5a10109b08eb878400237f738dce79cf92a30c0ff3de1eca38e639e55c42')
    ui, display = source(root,'target/msm8916/rules.mk','4b30403f44addf0be40c4fbe44156b0aecc51c61f94db024652bd817d3669c43')
    # Always use the existing 32-bit recovery. Halt on any error, without a
    # fallback to a menu, USB commands, another partition or reboot.
    point = 'int boot_linux_from_mmc(void)\n{'
    code = once(code, point,'#include "ctc_r11.h"\n\n'+point)
    point = '/* Detect multi-slot support */'
    code = once(code, point,'''/* R11a - only an existing, single-slot 15 MiB FB1 is eligible. */
    if (target_is_emmc_boot() && !partition_multislot_is_supported() &&
            page_size == 2048 && mmc_blocksize == 512 &&
            partition_get_index("boot") != INVALID_PTN &&
            partition_get_index("recovery") != INVALID_PTN &&
            partition_get_size(partition_get_index("boot")) == CTC_PRIMARY_CAPACITY &&
            partition_get_size(partition_get_index("recovery")) == CTC_FB_CAPACITY) {
        lk2nd_init();
        if (ctc_board_ok()) {
            boot_into_recovery = 1;
            (void)boot_linux_from_mmc();
        }
    }
    platform_halt();
    return;

    '''+point)
    # Do not enter the unified or normal boot path, even if the header happens
    # to remain in RAM. Only the pinned, read-only recovery input is valid.
    point = 'uhdr = (boot_img_hdr *)EMMC_BOOT_IMG_HEADER_ADDR;'
    i = code.index(point,code.index('int boot_linux_from_mmc(void)\n{'))
    k = code.index('index = partition_get_index(ptn_name);', i)
    code = code[:i] + '''if (!boot_into_recovery || partition_get_index("recovery") == INVALID_PTN)
        return -1;
    (void)uhdr;
    ptn_name = "recovery";
    ''' + code[k:]
    anchor='if (mmc_read(ptn + offset, (uint32_t *) buf, page_size))'
    i = code.index(anchor,i)
    m = code.index('if (memcmp(hdr->magic, BOOT_MAGIC, BOOT_MAGIC_SIZE))',i)
    code = code[:m]+'''if (page_size != 2048 || image_size != CTC_FB_CAPACITY || offset ||
            !ctc_header_ok((const uint8_t *)buf)) return -1;

    '''+code[m:]
    i = code.index('if (mmc_read(ptn + offset, (void *)(image_addr + offset), imagesize_actual - page_size))',m)
    m = code.index('if (partition_multislot_is_supported())',i)
    code = code[:m]+'''/* Check both the complete Android image and its 16-byte trailer. */
    if (imagesize_actual != CTC_FB_LENGTH ||
        mmc_read(ptn+CTC_FB_LENGTH, (uint32_t *)(image_addr+CTC_FB_LENGTH), 512) ||
        !ctc_payload_ok(image_addr, image_addr+CTC_FB_LENGTH))
        return -1;
    ctc_admitted = 1;

    '''+code[m:]
    point = 'update_ker_tags_rdisk_addr(hdr, kptr);'
    i = code.index(point,m)
    code = code[:i]+'''if (!ctc_admitted || !kptr || (IS_ARM64(kptr))) return -1;
    '''+code[i:]
    code = once(code,'unified_boot:\n\n\tboot_linux((void *)hdr->kernel_addr, (void *)hdr->tags_addr,',
                '\tboot_linux((void *)hdr->kernel_addr, (void *)hdr->tags_addr,')
    # Retain all upstream image checks. This test binary is deliberately
    # unable to execute the 64-bit handoff, including on an unexpected input.
    point = 'scm_elexec_call((paddr_t)kernel, tags_phys);'
    code = once(code,point,'platform_halt(); /* no AArch64 entry in R11a */')
    point = 'offset = ret;\n\tif (cmdline)\n\t{\n\t\tint len;\n\t\tchar *oldargs'
    tree = once(tree,point,'''offset = ret;
    {
        extern const char *ctc_boot_abi_label(void);
        const char *label = ctc_boot_abi_label();
        if (!label || fdt_setprop_string(fdt, offset, "ctc,stage-r11", label))
            return -1;
    }
    if (cmdline)
    {
        int len;
        char *oldargs''')
    # eMMC writes and erases are disallowed. Keep the upstream protection
    # functions unchanged. Display and vibration stay with the vendor loader.
    for sig in ['uint32_t mmc_write(uint64_t data_addr, uint32_t data_len, void *in)',
                'uint32_t mmc_erase_card(uint64_t addr, uint64_t len)']:
        point = sig+'\n{'
        mmc = once(mmc, point,point+'\n    return 1; /* read-only stage */')
    display = once(display,'DEFINES += DISPLAY_SPLASH_SCREEN=1','DEFINES += DISPLAY_SPLASH_SCREEN=0')
    for dest, body in [(ab,code),(dt,tree),(mw,mmc),(ui,display),(linker,layout)]:
        dest.write_bytes(body.encode())
    (ab.parent/'ctc_r11.h').write_bytes((HERE/'recovery.h').read_bytes())
