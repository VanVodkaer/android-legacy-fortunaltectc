"""Build TWRP from a separate copy, retaining Samsung's setuid checks.

Run in the directory containing kernel28r. Only the recovery target has
different preprocessor guards. Android's build and build ID stay untouched.
"""
import shutil
from pathlib import Path

base=Path.cwd()/"kernel28r"
dst=Path.cwd()/"kernel28t"
if base.is_symlink() or dst.is_symlink() or (dst.exists() and
        not (dst/".ctc-twrp-source").is_file()):
    raise RuntimeError("Unexpected source directory")
source=(base/"fs/exec.c").read_text()
changes=[
    ("#if defined CONFIG_SEC_RESTRICT_FORK\n#if defined CONFIG_SEC_RESTRICT_ROOTING_LOG",
     "#if defined(CONFIG_SEC_RESTRICT_FORK) || defined(CONFIG_SEC_RESTRICT_SETUID)\n#if defined CONFIG_SEC_RESTRICT_ROOTING_LOG"),
    ("EXPORT_SYMBOL(sec_check_execpath);\n\nstatic int sec_restrict_fork(void)",
     "EXPORT_SYMBOL(sec_check_execpath);\n#endif\n\n#if defined CONFIG_SEC_RESTRICT_FORK\nstatic int sec_restrict_fork(void)")]
for first,last in changes:
    if source.count(first)!=1: raise RuntimeError("Unexpected Samsung kernel")
    source=source.replace(first,last)
if "sec_check_execpath(current->mm" not in (base/"kernel/sys.c").read_text():
    raise RuntimeError("Unexpected setuid implementation")
if not dst.exists():
    shutil.copytree(base,dst,symlinks=True)
    (dst/".ctc-twrp-source").write_text("SM-G5309W Rev11\n")
else:
    # Refuse to reuse a stale recovery tree after a source change.
    for f in base.rglob("*"):
        rel=f.relative_to(base)
        if rel.as_posix()=="fs/exec.c":continue
        if f.is_symlink():
            if f.readlink()!=(dst/rel).readlink():raise RuntimeError(str(rel))
        elif f.is_file() and f.read_bytes()!=(dst/rel).read_bytes():
            raise RuntimeError(f"Stale TWRP tree at {rel}, use a new build directory")
target=dst/"fs/exec.c"
if target.is_symlink() or target.samefile(base/"fs/exec.c"):
    raise RuntimeError("Recovery source isolation")
if target.read_text()!=source:target.write_text(source)
