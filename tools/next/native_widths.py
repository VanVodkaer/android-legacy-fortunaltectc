#!/usr/bin/env python3
"""Migrate 3.10.28 Samsung CTC Rev11 driver widths in the private lab tree."""
from pathlib import Path
import os,re,sys
root=Path('tree').resolve(strict=True)
assert root == Path(os.environ['LAB'])/'native64/tree'
changes={}
def change(src,old,new,n=1):
    p=root/src
    s=changes.get(p,p.read_bytes().decode('latin-1'))
    assert s.count(old)==n,(src,old,s.count(old),n)
    changes[p]=s.replace(old,new)
def line(src,num,old,new):
    p=root/src
    rows=changes.get(p,p.read_bytes().decode('latin-1')).split('\n')
    assert old in rows[num-1],(src,num,old,rows[num-1])
    rows[num-1]=rows[num-1].replace(old,new)
    changes[p]='\n'.join(rows)
def regex(src,pattern,new,n):
    p=root/src
    s,c=re.subn(pattern,new,changes.get(p,p.read_bytes().decode('latin-1')))
    assert c==n,(src,pattern,c,n)
    changes[p]=s
cam='drivers/media/platform/msm/camera_v2/'
f=cam+'sensor/eeprom/msm_eeprom.c'
change(f,'uint32_t crc = ~0UL;', 'uint32_t crc = ~0U;',2)
change(f,'uint32_t decomp_size;', 'size_t decomp_size;')
change(f,'uint32_t compressed_size = 0;', 'size_t compressed_size = 0;')
change(f,'compressed size %d,','compressed size %zu,')
change(f,'addr = 0x%p %d %d\\n", __func__, (void*)cdata->cfg.read_data.addr','addr = 0x%x %u %d\\n", __func__, cdata->cfg.read_data.addr',2)
f=cam+'camera/camera.c'
line(f,468,'unsigned int stream_id;', 'unsigned long stream_id;')
line(f,543,'unsigned int opn_idx, idx;', 'unsigned long opn_idx;\n\tunsigned int idx;')
change(f,'stream_id = atomic_read(&pvdev->opened);','stream_id = (unsigned int)atomic_read(&pvdev->opened);')
change(f,'&stream_id, MSM_CAMERA_STREAM_CNT_BITS);','''&stream_id, MSM_CAMERA_STREAM_CNT_BITS);
	if (sp->stream_id >= MSM_CAMERA_STREAM_CNT_BITS) {
		filep->private_data = NULL;
		kfree(sp);
		return -EBUSY;
	}''')
change(f,'opn_idx = atomic_read(&pvdev->opened);','opn_idx = (unsigned int)atomic_read(&pvdev->opened);',2)
change(f,'Open stream_id=%d','Open stream_id=%lu')
change(f,'idx |= (1 << find_first_zero_bit(&opn_idx, MSM_CAMERA_STREAM_CNT_BITS));','idx |= BIT(find_first_zero_bit(&opn_idx, MSM_CAMERA_STREAM_CNT_BITS));')
change(f,'mask = (1 << sp->stream_id);','mask = BIT(sp->stream_id);')
f=cam+'isp/msm_isp_axi_util.c'
line(f,498,'= { 0 };','= { };')
for f in (f,cam+'pproc/vpe/msm_vpe.c'):
    change(f,'snprintf(p_str, 12, "%08x: ", (u32) p);','snprintf(p_str, 12, "%08x: ", (u32)i * 4);')
change(cam+'pproc/vpe/msm_vpe.c','size mismatch cmd=%d, len=%d, expected=%d','size mismatch cmd=%d, len=%d, expected=%zu')
line(cam+'isp/msm_isp_util.c',940,'exp %u','exp %zu')
f=cam+'msm_buf_mgr/msm_generic_buf_mgr.c'
change(f,'invalid bufs =%x,','invalid buffer,')
change(f,'__func__, (unsigned int)bufs, bufs->session_id,','__func__, bufs->session_id,')
f=cam+'msm_vb2/msm_vb2.c'
change(f,'INVALID vb=%x,','INVALID,')
change(f,'__func__, __LINE__, (unsigned int)vb,','__func__, __LINE__,')
f='drivers/video/msm/mdss/mdss_compat_utils.c'
change(f,'unsigned long data;','void __user *data;',7)
regex(f,r'\(compat_caddr_t\) *data,','ptr_to_compat(data),',14)
line(f,1364,'gamut_cfg32->g_tbl','gamut_cfg32->b_tbl')
line(f,1348,'return 0;', 'return -EFAULT;')
f='drivers/video/msm/mdss/mdss_mdp_pp.c'
change(f,'ptr = (void *)((unsigned int) cfg->addr) +\n\t\t((uintptr_t) mdss_res->mdss_base);','ptr = (u8 __iomem *)mdss_res->mdss_base + cfg->addr;')
line('drivers/video/msm/mdss/mdss_fb.c',1245,'alloc 0x%xB','alloc 0x%zxB')
f='drivers/platform/msm/usb_bam.c'
regex(f,r'pr_debug\("%s: ((?:Getting|Putting) hsic (?:host )?device|vote for suspend hsic|Register wakeup on pipe) %x\\n",\s+__func__,\s*\(int\)[^;]+;',r'pr_debug("%s: \1\\n", __func__);',6)
line('drivers/battery/rt5033_charger.c',1277, r'probe..0x%x\n", __func__, (unsigned int)mfd_pdata', r'probe\n", __func__')
f='drivers/input/touchscreen/zinitix/zinitix_bt541_ts.c'
line(f,2962,'open error:%d\\n", fw_path, (s32)fp','open error:%ld\\n", fw_path, PTR_ERR(fp)')
for n in (3051,3078,3098,3174,3193,3214,3234,3254,3277,3315,3362,3401,3448,3487):
    line(f,n,'(%d)','(%zu)')
line(f,4206,'firmware size = %d','firmware size = %zu')
line('drivers/soc/qcom/bam_dmux.c',2788,'snprintf(buf, sizeof(buf),','scnprintf(buf, PAGE_SIZE,')
line('fs/exfat/exfat.c',3444,'((INT32)ep - (INT32)&(es->__buf))','((u8 *)ep - (u8 *)&es->__buf)')
f='fs/ext4/super.c'
line(f,5253,'bh->b_size %u','bh->b_size %zu')
line(f,5272,'sb->s_bdev->bd_part->start_sect','(unsigned long long)sb->s_bdev->bd_part->start_sect')
line(f,5273,'blocknr);','(unsigned long long)blocknr);')
f='fs/sdcardfs/packagelist.c'
for n in (72,205,217):line(f,n,'(unsigned int)','(unsigned int)(unsigned long)')
for n in (91,292):line(f,n,'(void *)appid','(void *)(unsigned long)appid')
f='net/netfilter/xt_qtaguid.c'
for g in ('read_proc_u64','read_proc_bool','qtaguid_ctrl_proc_write'):
    change(f,'static int '+g+'(', 'static ssize_t '+g+'(')
change(f,'(int)PDE_DATA(inode);','(int)(long)PDE_DATA(inode);')
for g in ('quota_proc_read','quota_proc_write'):
    change('net/netfilter/xt_quota2.c','static int '+g+'(', 'static ssize_t '+g+'(')
line('include/net/cfg80211.h',2575,'void *data, int data_len','const void *data, int data_len')
for p,s in changes.items():
    assert p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root)
if sys.argv[1:]==['--apply']:
    for p,s in changes.items():p.write_bytes(s.encode('latin-1'))
print('Width changes validated:',len(changes),'files')

