# SPDX-License-Identifier: Apache-2.0
"""Pin a local vold source view to the matching, unmodified 19.1 tree."""
import difflib, hashlib, os, sys
from pathlib import Path

ORIGINAL = '5774848ba4468691047575b787878b8916f29390e3716e0b2927c56ac625c1ca'
REL = 'system/vold/Utils.cpp'
HELPER = '''// SM-G5309W 3.10 lacks project IDs. Only accept a missing ioctl on
// internal, non-quota ext4. Directory ownership, mode and ACLs stay mandatory.
static bool LegacyMediaNoProjectId(int fd, const std::string& path, int error) {
    if (error != ENOTTY || !StartsWith(path, "/data/media/") ||
        android::base::GetProperty("vold.has_quota", "") != "0" ||
        android::base::GetProperty("ro.product.device", "") != "fortunaltectc") {
        return false;
    }
    struct statfs volume {};
    return fstatfs(fd, &volume) == 0 && volume.f_type == EXT4_SUPER_MAGIC;
}'''
INHERIT = '''    struct fsxattr probe {};
    if (ioctl(fd, FS_IOC_FSGETXATTR, &probe) == -1) {
        const int error = errno;
        if (LegacyMediaNoProjectId(fd, path, error)) {
            return 0;
        }
        errno = error;
        PLOG(ERROR) << "Cannot query project ID support for " << path;
        return -1;
    }

'''
FAILED = '''        const int error = errno;
        if (LegacyMediaNoProjectId(fd, path, error)) {
            return 0;
        }
        errno = error;
'''

def edit(data):
    if hashlib.sha256(data).hexdigest() != ORIGINAL:
        raise ValueError('vold source mismatch')
    text = data.decode()
    for anchor, value in [
            ('#include <linux/fs.h>','#include <linux/fs.h>\n#include <linux/magic.h>'),
            ('#include <sys/stat.h>','#include <sys/stat.h>\n#include <sys/vfs.h>'),
            ('int SetQuotaInherit(', HELPER+'\n\nint SetQuotaInherit('),
            ('    int ret = ioctl(fd, FS_IOC_GETFLAGS, &flags);\n    if (ret == -1) {\n        PLOG(ERROR) << "Failed to get flags for " << path << " to set project id inheritance.";',
             INHERIT + '    int ret = ioctl(fd, FS_IOC_GETFLAGS, &flags);\n    if (ret == -1) {\n        PLOG(ERROR) << "Failed to get flags for " << path << " to set project id inheritance.";'),
            ('        PLOG(ERROR) << "Failed to get extended attributes for "',
             FAILED+'        PLOG(ERROR) << "Failed to get extended attributes for "')]:
        if text.count(anchor) != 1:
            raise ValueError(anchor)
        text = text.replace(anchor, value, 1)
    return text.encode()

def prepare(source, dest):
    if source.resolve()!=source or dest.resolve()!=dest or dest.is_relative_to(source):
        raise ValueError('use distinct real directories')
    if dest.name!='port1' or not (dest/'frameworks/base').is_dir():
        raise ValueError('not the private 19.1 build overlay')
    for sub in ['system','system/vold']:
        part=dest/sub
        if part.is_symlink() or part.resolve()!=part:
            raise ValueError('overlay path')
        part.mkdir(exist_ok=True)
    plain = (source/REL).read_bytes()
    updated = edit(plain)
    target=dest/REL
    if target.is_symlink():
        raise ValueError('overlay symlink')
    if not target.exists():
        with target.open('xb') as stream:
            stream.write(updated)
    if target.read_bytes()!=updated:
        raise ValueError('unexpected overlay contents')
    print(hashlib.sha256(updated).hexdigest(),REL)
    return ''.join(difflib.unified_diff(plain.decode().splitlines(True),
                 updated.decode().splitlines(True), 'a/'+REL, 'b/'+REL))

if __name__=='__main__':
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
