"""Build or check a portable SHA-256 manifest without any device access."""
from bootimage import OUT,require
import hashlib,sys

dest=OUT/"SHA256SUMS.txt"
files=sorted(f for f in OUT.rglob("*") if f.is_file() and f!=dest)
require(all(f.suffix not in (".part",".partial") for f in files),"draft files present")
def compute(f):
    with f.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()
lines="".join(f"{compute(f)}  {f.relative_to(OUT).as_posix()}\n" for f in files)
if sys.argv[1:]==["--write"]:
    dest.write_bytes(lines.encode("utf-8"))
else:
    require(not sys.argv[1:],"syntax: checksums.py [--write]")
require(dest.read_bytes()==lines.encode("utf-8"),"SHA256SUMS does not match")
print("Manifest OK",len(files),"files")
