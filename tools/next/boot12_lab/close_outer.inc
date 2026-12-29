/* SPDX-License-Identifier: GPL-2.0-only */
/* Built only into the isolated one-start kernel. The loop5 root still
 * holds the detached ext4 instance even after the data/cache loops are
 * closed. Request a normal, non-forced read-only transition before the
 * device is powered down. Never look up or mount a user directory. */
#include <linux/loop.h>
#include <linux/major.h>
#include <linux/reboot.h>
#include <linux/fs_struct.h>
#include <linux/file.h>

static int ctc_finish_trial(struct notifier_block *nb, unsigned long event, void *reason)
{
	struct path root;
	struct block_device *dev;
	struct loop_device *lo;
	struct super_block *outer;
	struct file *backing = NULL;
	int rc;

	if (event != SYS_RESTART || !reason || strcmp(reason, "recovery") ||
	    !current->fs)
		return NOTIFY_DONE;

	get_fs_root(current->fs, &root);
	if (!root.mnt->mnt_sb || !(root.mnt->mnt_sb->s_flags & MS_RDONLY))
		goto out_path;
	dev = root.mnt->mnt_sb->s_bdev;
	if (!dev || !dev->bd_disk || dev->bd_disk->major != LOOP_MAJOR ||
	    strcmp(dev->bd_disk->disk_name, "loop5"))
		goto out_path;
	lo = dev->bd_disk->private_data;
	if (!lo || !mutex_trylock(&lo->lo_ctl_mutex))
		goto out_path;
	if (lo->lo_number == 5 && lo->lo_state == Lo_bound &&
	    (lo->lo_flags & LO_FLAGS_READ_ONLY) &&
	    (lo->lo_flags & LO_FLAGS_AUTOCLEAR) &&
	    lo->lo_backing_file && !(lo->lo_backing_file->f_mode & FMODE_WRITE))
		backing = get_file(lo->lo_backing_file);
	mutex_unlock(&lo->lo_ctl_mutex);

	if (!backing)
		goto out_path;
	if (!S_ISREG(file_inode(backing)->i_mode) ||
	    i_size_read(file_inode(backing)) != 1468006400LL)
		goto out_file;
	outer = file_inode(backing)->i_sb;
	if (!down_write_trylock(&outer->s_umount)) {
		pr_warn("CTC_TRIAL outer volume busy, no remount attempted\n");
		goto out_file;
	}
	dev = outer->s_bdev;
	if (outer->s_root && (outer->s_flags & MS_BORN) &&
	    !(outer->s_flags & MS_RDONLY) &&
	    !strcmp(outer->s_type->name, "ext4") &&
	    dev && dev->bd_disk && dev->bd_part &&
	    !strcmp(dev->bd_disk->disk_name, "@DISK@") &&
	    dev->bd_part->partno == 27 &&
	    get_start_sect(dev) == 3895288ULL &&
	    part_nr_sects_read(dev->bd_part) == 11374560ULL) {
		rc = do_remount_sb(outer, outer->s_flags | MS_RDONLY, NULL, 0);
		pr_notice("CTC_TRIAL outer read-only result=%d readonly=%d\n",
			  rc, !!(outer->s_flags & MS_RDONLY));
	}
	up_write(&outer->s_umount);
out_file:
	fput(backing);
out_path:
	path_put(&root);
	return NOTIFY_DONE;
}

static struct notifier_block ctc_finish_notify = {
	.notifier_call = ctc_finish_trial,
	.priority = 192,
};

static int __init ctc_register_finish(void)
{
	return register_reboot_notifier(&ctc_finish_notify);
}
late_initcall(ctc_register_finish);

